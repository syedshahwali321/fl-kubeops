"""Fail-closed, non-extracting Docker-save artifact and literal-credential gate."""
import argparse
import gzip
import hashlib
import io
import json
import posixpath
import re
import subprocess
import tarfile
import tempfile
import zlib
from contextlib import contextmanager, nullcontext
from pathlib import PurePosixPath


class GateError(Exception):
    """Archive is unsafe or cannot be fully inspected."""


# Path components, rather than arbitrary substrings, identify bundled artifacts.
ARTIFACT = re.compile(r"(?:^|[._-])(secrets?|passwords?|tokens?|xray|patients?|datasets?|data)(?=$|[._-])", re.I)
# Uncompressed Debian layer SHA-256 from the verified linux/amd64 Python base
# manifest pinned in clients/Dockerfile (1475c4f5b6bcb7d35e57661d6f5d7429ec4041275633c15f2b49350ac898276d).
DEBIAN_BASE_DIFF_ID = "606229031e76a82c486df00d2565c45a89bb848a4df0fb315d9c4c47b3682530"
# Uncompressed DiffIDs for the remaining verified linux/amd64 Python base
# layers from the manifest pinned in clients/Dockerfile.
PYTHON_BASE_DIFF_IDS = (
    "sha256:606229031e76a82c486df00d2565c45a89bb848a4df0fb315d9c4c47b3682530",
    "sha256:72848163ac6321aa287995de02fb1e92c4e0ebe0e614914a12032aee5cd7788c",
    "sha256:1883e6af60b2a609c53a242bb4a3f8e9ebe1712093e5f204824b6b7b2c506fba",
    "sha256:084d83421e337facb6bb8c3089fbf43b92b89646a7ce31a2ee98f3193c89b739",
)
DEBIAN_BASE_PAM_PATHS = {
    "etc/pam.d/common-password",
    "usr/share/pam/common-password",
    "usr/share/pam/common-password.md5sums",
    "var/lib/pam/password",
    "var/cache/debconf/passwords.dat",
}
# Exact Debian libgnutls30 3.7.9-2+deb12u7 binary; public upstream
# self-test fixtures verified in provenance t_fcaa5f67 (approval t_8c8f629b).
DEBIAN_GNUTLS_SHA256 = "779b25d20249988bea2c1aa6bbeb218f5ae7ea8a9d30ce4f54ea37372965cc4b"
CODE_SUFFIXES = {
    ".py", ".pyi", ".pyc", ".so", ".h", ".hpp", ".c", ".cpp", ".xsl",
    ".pm", ".pl", ".css",
}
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
def decoded_stream(stream):
    # Explicit gzip decoding verifies CRC/length when the strict reader drains
    # EOF; tarfile's streaming autodetection does not validate gzip trailers.
    with io.BufferedReader(stream) as buffered:
        decoder = (gzip.GzipFile(fileobj=buffered)
                   if buffered.peek(2)[:2] == b"\x1f\x8b" else nullcontext(buffered))
        with decoder as decoded:
            yield decoded


@contextmanager
def strict_tar(stream, *, streaming=False):
    with decoded_stream(stream) as decoded:
        with tarfile.open(fileobj=decoded, mode="r|" if streaming else "r:",
                          tarinfo=StrictTarInfo) as tar:
            yield tar


def verified_debian_layer(outer, layer_member):
    digest = hashlib.sha256()
    try:
        stream = outer.extractfile(layer_member)
        if stream is None:
            return False
        with decoded_stream(stream) as decoded:
            while chunk := decoded.read(65536):
                digest.update(chunk)
    except (OSError, EOFError, ValueError, tarfile.TarError, zlib.error):
        # A failed provenance probe grants no exception: reject the filename
        # as before. The primary archive traversal remains strict.
        return False
    return digest.hexdigest() == DEBIAN_BASE_DIFF_ID


def check_payload(payload, *, skip_private_key=False):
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
    if not skip_private_key and re.search(rb"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----", payload):
        raise GateError("prohibited: private key (redacted)")


def check_stream(stream, size, *, skip_private_key=False):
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
        if skip_private_key:
            check_payload(overlap + chunk, skip_private_key=True)
        else:
            check_payload(overlap + chunk)
        overlap = (overlap + chunk)[-2048:]


def check_path(name, *, directory=False, skip_artifact=False, verified_base=False):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or "\\" in name or "\x00" in name:
        raise GateError("malformed/read: invalid archive path")
    if any(part.lower().startswith(".env") for part in path.parts):
        raise GateError("prohibited: environment artifact")
    if skip_artifact:
        return
    # Code exceptions apply to artifact type, never an entire installation tree.
    dependency = bool(re.match(r"^(?:opt/venv/lib|usr/local/lib|usr/lib)/python3(?:[.]\d+)?/", str(path)))
    numpy_test_data = bool(
        re.match(r"^opt/venv/lib/python3[.]\d+/site-packages/numpy/", str(path))
        and "/tests/" in str(path)
    )
    code = (
        (dependency and (directory or path.suffix in CODE_SUFFIXES))
        or (verified_base and path.suffix in CODE_SUFFIXES)
        or numpy_test_data
    )
    for part in path.parts:
        for match in ARTIFACT.finditer(part):
            stem = match.group(1).lower()
            if (
                code
                and (
                    verified_base
                    or stem in {"data", "dataset", "datasets", "token", "tokens", "secrets"}
                )
            ):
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
                diff_ids = []
                if isinstance(config.get("rootfs"), dict):
                    diff_ids = config["rootfs"].get("diff_ids", [])
                python_base_verified = (
                    isinstance(diff_ids, list)
                    and tuple(diff_ids[:len(PYTHON_BASE_DIFF_IDS)]) == PYTHON_BASE_DIFF_IDS
                )
                layers = entry["Layers"]
                if not isinstance(layers, list) or not layers:
                    raise GateError("missing image layers")
                for layer_index, layer in enumerate(layers):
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
                            debian_candidate = (
                                layer_index == 0
                                and member.name in DEBIAN_BASE_PAM_PATHS
                                and member.type in (tarfile.REGTYPE, tarfile.AREGTYPE)
                            )
                            debian_verified = (
                                debian_candidate
                                and verified_debian_layer(outer, layer_member)
                                and (
                                    member.name != "var/cache/debconf/passwords.dat"
                                    or member.size == 0
                                )
                            )
                            check_path(member.name, directory=member.isdir(),
                                       skip_artifact=debian_verified,
                                       verified_base=(python_base_verified and layer_index < len(PYTHON_BASE_DIFF_IDS)))
                            if member.issym() or member.islnk():
                                check_link(member.name, member.linkname, symbolic=member.issym())
                            if member.isfile():
                                stream = tar.extractfile(member)
                                if stream is None:
                                    raise GateError("unreadable layer payload")
                                with stream:
                                    gnutls_candidate = (
                                        layer_index == 0
                                        and member.name == "usr/lib/x86_64-linux-gnu/libgnutls.so.30.34.3"
                                        and member.type in (tarfile.REGTYPE, tarfile.AREGTYPE)
                                    )
                                    if gnutls_candidate and verified_debian_layer(outer, layer_member):
                                        # Read only the current member: name lookup is unsafe on a
                                        # streaming tar. Verified layer bytes bound this allocation.
                                        payload = stream.read(member.size)
                                        if len(payload) != member.size:
                                            raise GateError("malformed/read: truncated payload")
                                        if hashlib.sha256(payload).hexdigest() == DEBIAN_GNUTLS_SHA256:
                                            check_stream(io.BytesIO(payload), member.size, skip_private_key=True)
                                        else:
                                            check_stream(io.BytesIO(payload), member.size)
                                    else:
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
        print(f"image gate: rejected ({error})")
        return 1
    except (OSError, subprocess.CalledProcessError):
        print("image gate: rejected (producer)")
        return 1
    print("image gate: passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
