"""Fail-closed, non-extracting Docker-save artifact and literal-credential gate."""
import argparse
import gzip
import io
import json
import posixpath
import re
import subprocess
import tarfile
import tempfile
from contextlib import contextmanager, nullcontext
from pathlib import PurePosixPath


class GateError(Exception):
    """Archive is unsafe or cannot be fully inspected."""


# Path components, rather than arbitrary substrings, identify bundled artifacts.
ARTIFACT = re.compile(r"(?:^|[._-])(secrets?|passwords?|tokens?|xray|patients?|datasets?|data)(?=$|[._-])", re.I)
CODE_SUFFIXES = {".py", ".pyi", ".pyc", ".so", ".h", ".hpp", ".c", ".cpp", ".xsl"}
LITERAL = re.compile(
    rb'''(?ix)(?<![a-z0-9_])["']?\b(?P<key>(?:[a-z0-9]+[_-])*(?:secret|password|passwd|token|api_key|private_key))["']?
    \s*(?P<separator>:(?!\s*=)|=(?!\s*=))\s*
    (?:["'](?P<quoted>[^"'\r\n]{8,512})["']|(?P<bare>[a-z0-9+/_=-]{8,512}))'''
)

CANONICAL_CREDENTIAL_KEYS = {b"secret", b"password", b"passwd", b"token", b"api_key", b"private_key"}
BARE_REFERENCE_SUFFIX = re.compile(rb"[a-z0-9_]|\s*[.(]", re.I)
ARGUMENT_END = re.compile(rb"\s*[,)]")


class StrictTarInfo(tarfile.TarInfo):
    """Do not let TarFile.next silently swallow damaged late headers."""

    @classmethod
    def fromtarfile(cls, tar):
        try:
            return super().fromtarfile(tar)
        except tarfile.EOFHeaderError:
            # The first zero header was consumed. Require its partner, then
            # drain through EOF (including the gzip trailer) without extraction.
            if tar.fileobj.read(512) != b"\0" * 512:
                raise tarfile.ReadError("missing second zero block") from None
            size = 0
            while chunk := tar.fileobj.read(65536):
                size += len(chunk)
                if chunk.strip(b"\0"):
                    raise tarfile.ReadError("nonzero tar padding")
            if size % 512:
                raise tarfile.ReadError("partial tar padding block")
            raise
        except (tarfile.InvalidHeaderError, tarfile.TruncatedHeaderError,
                tarfile.EmptyHeaderError) as error:
            raise tarfile.ReadError("invalid or missing tar header") from error


@contextmanager
def strict_tar(stream, *, streaming=False):
    # Explicit gzip decoding verifies CRC/length when the strict reader drains
    # EOF; tarfile's streaming autodetection does not validate gzip trailers.
    with io.BufferedReader(stream) as buffered:
        decoder = (gzip.GzipFile(fileobj=buffered)
                   if buffered.peek(2)[:2] == b"\x1f\x8b" else nullcontext(buffered))
        with decoder as decoded:
            with tarfile.open(fileobj=decoded, mode="r|" if streaming else "r:",
                              tarinfo=StrictTarInfo) as tar:
                yield tar


def check_payload(payload):
    for match in LITERAL.finditer(payload):
        value = match.group("quoted") or match.group("bare")
        key = match.group("key").lower()
        # A numbered variant of a compound key is a common code reference.
        if (match.group("bare") and match.group("separator") == b"="
                and b"_" in key and key not in CANONICAL_CREDENTIAL_KEYS
                and value.lower().startswith(key) and value[len(key):].isdigit()
                and ARGUMENT_END.match(payload, match.end())):
            continue
        bare_literal = (
            match.group("separator") == b"="
            and value.isalnum()
            and not BARE_REFERENCE_SUFFIX.match(payload, match.end())
        )
        # Require evidence of a literal value, not a type, keyword or identifier.
        if (any(48 <= char <= 57 for char in value)
                and any(65 <= char <= 90 or 97 <= char <= 122 for char in value)
                and (match.group("quoted") or b"-" in value or b"_" in value
                     or bare_literal)):
            raise GateError("prohibited: literal credential (redacted)")
    if re.search(rb"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----", payload):
        raise GateError("prohibited: private key (redacted)")


def check_stream(stream, size):
    if not isinstance(size, int) or size < 0:
        raise GateError("malformed/read: invalid payload size")
    remaining = size
    overlap = b""
    while remaining:
        chunk = stream.read(min(65536, remaining))
        if not chunk:
            raise GateError("malformed/read: truncated payload")
        if len(chunk) > remaining:
            raise GateError("malformed/read: oversized payload")
        remaining -= len(chunk)
        check_payload(overlap + chunk)
        overlap = (overlap + chunk)[-2048:]


def check_path(name, *, directory=False):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or "\\" in name or "\x00" in name:
        raise GateError("malformed/read: invalid archive path")
    if any(part.lower().startswith(".env") for part in path.parts):
        raise GateError("prohibited: environment artifact")
    # Code exceptions apply to artifact type, never an entire installation tree.
    dependency = bool(re.match(r"^(?:opt/venv/lib|usr/local/lib|usr/lib)/python3(?:[.]\d+)?/", str(path)))
    code = dependency and (directory or path.suffix in CODE_SUFFIXES)
    for part in path.parts:
        for match in ARTIFACT.finditer(part):
            stem = match.group(1).lower()
            if code and stem in {"data", "dataset", "datasets", "token", "tokens", "secrets"}:
                continue
            raise GateError("prohibited: artifact path")


def check_link(name, target, *, symbolic):
    if "\x00" in target or "\\" in target or not target:
        raise GateError("malformed/read: invalid link")
    base = posixpath.dirname(name) if symbolic else ""
    resolved = posixpath.normpath(posixpath.join("/", base, target)).lstrip("/")
    check_path(resolved)


def read_member(tar, name):
    if not isinstance(name, str):
        raise GateError("invalid archive reference")
    member = tar.getmember(name)
    if not member.isfile():
        raise GateError("archive reference is not a regular file")
    stream = tar.extractfile(member)
    if stream is None:
        raise GateError("unreadable archive member")
    payload = stream.read()
    if len(payload) != member.size:
        raise GateError("truncated archive member")
    return payload


def scan_archive(path):
    try:
        with open(path, "rb") as source, strict_tar(source) as outer:
            names = [member.name for member in outer]
            if len(names) != len(set(names)):
                raise GateError("duplicate archive members")
            manifest = json.loads(read_member(outer, "manifest.json"))
            if not isinstance(manifest, list) or not manifest:
                raise GateError("invalid Docker-save manifest")
            for entry in manifest:
                config = json.loads(read_member(outer, entry["Config"]))
                if not isinstance(config, dict) or not config:
                    raise GateError("invalid image config")
                if "config" in config and not isinstance(config["config"], dict):
                    raise GateError("invalid runtime config")
                if "history" in config and (
                    not isinstance(config["history"], list)
                    or any(not isinstance(item, dict) for item in config["history"])
                ):
                    raise GateError("invalid image history")
                check_payload(json.dumps(config).encode())
                layers = entry["Layers"]
                if not isinstance(layers, list) or not layers:
                    raise GateError("missing image layers")
                for layer in layers:
                    layer_member = outer.getmember(layer)
                    if not layer_member.isfile():
                        raise GateError("malformed/read: non-file layer")
                    layer_stream = outer.extractfile(layer_member)
                    if layer_stream is None:
                        raise GateError("malformed/read: unreadable layer")
                    with strict_tar(layer_stream, streaming=True) as tar:
                        # Scan every layer independently: whiteouts cannot erase evidence.
                        seen = set()
                        for member in tar:
                            if member.name in seen:
                                raise GateError("malformed/read: duplicate layer member")
                            seen.add(member.name)
                            check_path(member.name, directory=member.isdir())
                            if member.issym() or member.islnk():
                                check_link(member.name, member.linkname, symbolic=member.issym())
                            if member.isfile():
                                stream = tar.extractfile(member)
                                if stream is None:
                                    raise GateError("unreadable layer payload")
                                with stream:
                                    check_stream(stream, member.size)
    except GateError:
        raise
    except (OSError, EOFError, ValueError, KeyError, TypeError, AttributeError, tarfile.TarError) as error:
        raise GateError("malformed or unreadable image archive") from error


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    args = parser.parse_args(argv)
    try:
        with tempfile.TemporaryDirectory(prefix="image-gate-") as directory:
            with tempfile.NamedTemporaryFile(dir=directory) as archive:
                subprocess.run(["docker", "save", args.image], stdout=archive,
                               stderr=subprocess.DEVNULL, check=True)
                archive.flush()
                scan_archive(archive.name)
    except GateError as error:
        category = "prohibited" if str(error).startswith("prohibited:") else "malformed/read"
        print(f"image gate: rejected ({category})")
        return 1
    except (OSError, subprocess.CalledProcessError):
        print("image gate: rejected (producer)")
        return 1
    print("image gate: passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
