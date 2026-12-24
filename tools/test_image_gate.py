"""Synthetic Docker-save regression fixtures; no real data or credentials."""
import gzip
import hashlib
import io
import json
import subprocess
import tarfile
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import image_gate


def archive(entries):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as tar:
        for name, payload in entries.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(payload)
            tar.addfile(entry, io.BytesIO(payload))
    return output.getvalue()


def image(layers=None, config=None):
    layers = layers or [archive({"app/main.py": b"print('synthetic')"})]
    paths = [f"blobs/sha256/layer{i}" for i in range(len(layers))]
    return archive({
        "manifest.json": json.dumps([{"Config": "blobs/sha256/config", "Layers": paths}]).encode(),
        "blobs/sha256/config": json.dumps(config or {"config": {}, "history": []}).encode(),
        **dict(zip(paths, layers, strict=True)),
    })


class ImageGateTests(unittest.TestCase):
    def scan(self, payload):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "image.tar"
            path.write_bytes(payload)
            image_gate.scan_archive(path)

    def test_torch_identifiers_allowed(self):
        self.scan(image([archive({
            "opt/venv/lib/python3.12/site-packages/torch/utils/data/dataset.py":
                b"class Dataset: pass\nsecret = object()\ntoken = tokenizer.token\n",
            "opt/venv/lib/python3.12/site-packages/torch/utils/data/__pycache__/dataset.cpython-312.pyc": b"Dataset",
        })]))

    def test_compound_artifacts_rejected(self):
        for root in ("app/", "opt/venv/lib/python3.12/site-packages/example/"):
            for name in ("patient-record.csv", "client-token.txt", "training_dataset.parquet"):
                with self.subTest(path=root + name), self.assertRaises(image_gate.GateError):
                    self.scan(image([archive({root + name: b"synthetic"})]))

    def test_layer_tails_fail_closed(self):
        member = archive({"app/main.py": b"pass"})[:1024]
        tails = (b"invalid" * 74, b"short", b"", b"\0" * 512,
                 b"\0" * 512 + b"invalid" * 74,
                 b"\0" * 1024 + b"hidden", b"\0" * 1025)
        for tail in tails:
            for compressed in (False, True):
                layer = member + tail
                if compressed:
                    layer = gzip.compress(layer)
                with self.subTest(tail=len(tail), compressed=compressed):
                    with self.assertRaises(image_gate.GateError):
                        self.scan(image([layer]))

    def test_valid_layer_termination(self):
        member = archive({"app/main.py": b"pass"})[:1024]
        for padding in (1024, 1536, 9216):
            for compress in (lambda data: data, gzip.compress):
                self.scan(image([compress(member + b"\0" * padding)]))

    def test_gzip_integrity_and_outer_tails(self):
        compressed = gzip.compress(archive({"app/main.py": b"pass"}))
        for layer in (compressed[:-1], compressed[:-8],
                      compressed[:-8] + bytes([compressed[-8] ^ 1]) + compressed[-7:]):
            with self.subTest(layer=layer[-8:]), self.assertRaises(image_gate.GateError):
                self.scan(image([layer]))
        outer = image()
        with tarfile.open(fileobj=io.BytesIO(outer)) as tar:
            end = max(item.offset_data + ((item.size + 511) // 512) * 512 for item in tar)
        for tail in (b"broken", b"", b"\0" * 512, b"\0" * 1024 + b"hidden"):
            with self.subTest(outer_tail=len(tail)), self.assertRaises(image_gate.GateError):
                self.scan(outer[:end] + tail)

    def test_artifacts_rejected_even_in_dependencies(self):
        for name in ("app/.env", "app/.envrc", "app/secrets/key", "app/password.txt",
                     "app/token.json", "app/xray/a", "app/patient.csv", "app/dataset.py",
                     "app/data/a", "opt/venv/lib/python3.12/site-packages/torch/data/patient.csv"):
            with self.subTest(name=name), self.assertRaises(image_gate.GateError):
                self.scan(image([archive({name: b"synthetic"})]))

    def test_numpy_packaged_test_data_is_a_narrow_dependency_exception(self):
        self.scan(image([archive({
            "opt/venv/lib/python3.12/site-packages/numpy/_core/tests/data/fixture.csv": b"synthetic",
            "opt/venv/lib/python3.12/site-packages/numpy/f2py/tests/src/data_stmts.f90": b"synthetic",
        })]))
        for name in (
            "opt/venv/lib/python3.12/site-packages/numpy/data/patient.csv",
            "opt/venv/lib/python3.12/site-packages/numpy/_core/data/fixture.csv",
            "opt/venv/lib/python3.12/site-packages/other/tests/data/fixture.csv",
        ):
            with self.subTest(name=name), self.assertRaises(image_gate.GateError):
                self.scan(image([archive({name: b"synthetic"})]))

    def test_literal_credentials_in_payload_and_config(self):
        literal = b'api_token = "synthetic-placeholder-123"'
        for payload in (image([archive({"app/main.py": literal})]),
                        image(config={"config": {"Env": ["PASSWORD=synthetic-placeholder-123"]}}),
                        image(config={"history": [{"created_by": "RUN TOKEN=synthetic-placeholder-123"}]})):
            with self.assertRaises(image_gate.GateError) as error:
                self.scan(payload)
            self.assertNotIn("synthetic-placeholder-123", str(error.exception))

    def test_lower_layer_not_hidden_by_whiteout(self):
        with self.assertRaises(image_gate.GateError):
            self.scan(image([archive({"app/.env": b"synthetic"}),
                             archive({"app/.wh..env": b""})]))

    def test_compressed_layer_payload_scanned(self):
        self.scan(image([gzip.compress(archive({"app/main.py": b"pass"}))]))
        with self.assertRaises(image_gate.GateError):
            self.scan(image([gzip.compress(archive({"app/main.py": b'TOKEN="synthetic-placeholder-123"'}))]))

    def test_malformed_archives_fail_closed(self):
        for payload in (b"broken", archive({}), archive({"manifest.json": b"{}"}),
                        archive({"manifest.json": b"[{}]"}), image([b"broken"]),
                        archive({"manifest.json": b'[{"Config":"missing","Layers":["missing"]}]'})):
            with self.subTest(payload=payload[:20]), self.assertRaises(image_gate.GateError):
                self.scan(payload)

    def test_failed_producer_never_scanned(self):
        with patch.object(image_gate.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "docker")) as run:
            with patch.object(image_gate, "scan_archive") as scan:
                self.assertEqual(image_gate.main(["synthetic:image"]), 1)
                scan.assert_not_called()
        self.assertTrue(run.call_args.kwargs["check"])
        self.assertEqual(run.call_args.args[0], ["docker", "save", "synthetic:image"])

    def test_entry_point_scans_private_archive(self):
        def producer(command, *, stdout, check, **kwargs):
            self.assertTrue(check)
            self.assertEqual(Path(stdout.name).stat().st_mode & 0o777, 0o600)
            stdout.write(image())
        with patch.object(image_gate.subprocess, "run", side_effect=producer):
            self.assertEqual(image_gate.main(["synthetic:image"]), 0)
        with patch.object(image_gate.subprocess, "run"):
            self.assertEqual(image_gate.main(["synthetic:image"]), 1)

    def test_missing_layer_and_malformed_config(self):
        for config in (b"not-json", b"[]", b"{}", b'{"config":[]}',
                       b'{"history":[3]}'):
            with self.subTest(config=config), self.assertRaises(image_gate.GateError):
                self.scan(archive({
                    "manifest.json": b'[{"Config":"config","Layers":["layer"]}]',
                    "config": config, "layer": archive({"app/main.py": b"pass"}),
                }))
        with self.assertRaises(image_gate.GateError):
            self.scan(archive({
                "manifest.json": b'[{"Config":"config","Layers":["absent"]}]',
                "config": b'{"config":{}}',
            }))

    def test_payload_read_errors_fail_closed(self):
        with patch.object(image_gate.tarfile.TarFile, "extractfile", side_effect=OSError):
            with self.assertRaises(image_gate.GateError):
                self.scan(image())

    def test_main_reports_redacted_rejection_reason(self):
        output = io.StringIO()
        with patch.object(
            image_gate,
            "scan_archive",
            side_effect=image_gate.GateError("prohibited: literal credential (redacted)"),
        ), patch.object(image_gate.subprocess, "run"), redirect_stdout(output):
            self.assertEqual(image_gate.main(["image"]), 1)
        self.assertEqual(
            output.getvalue(),
            "image gate: rejected (prohibited: literal credential (redacted))\n",
        )

    def test_torch_data_directories_are_narrow_exceptions(self):
        image_gate.check_path(
            "opt/venv/lib/python3.12/site-packages/torch/utils/data", directory=True
        )
        image_gate.check_path(
            "opt/venv/lib/python3.12/site-packages/torch/utils/data/_utils", directory=True
        )
        with self.assertRaises(image_gate.GateError):
            image_gate.check_path(
                "opt/venv/lib/python3.12/site-packages/torch/utils/data/patient", directory=True
            )

    def test_verified_python_base_code_is_narrowly_allowed(self):
        image_gate.check_path(
            "usr/local/include/python3.12/internal/pycore_token.h",
            verified_base=True,
        )
        image_gate.check_path(
            "usr/share/perl5/Debconf/Element/Dialog/Password.pm",
            verified_base=True,
        )
        with self.assertRaises(image_gate.GateError):
            image_gate.check_path(
                "usr/local/include/python3.12/internal/patient.csv",
                verified_base=True,
            )

    def test_ordinary_inventory_paths(self):
        for name in (
            'usr/local/lib/python3.12/token.py',
            'opt/venv/lib/python3.12/site-packages/setuptools/command/install_data.py',
            'opt/venv/lib/python3.12/site-packages/sympy/utilities/mathml/data/simple_mmlctop.xsl',
            'opt/venv/lib/python3.12/site-packages/torch/distributed/checkpoint/stateful.py',
            'opt/venv/lib/python3.12/site-packages/fsspec/spec.py',
        ):
            image_gate.check_path(name)
        image_gate.check_payload(b'token: str = "NAME"\ntoken = "name"\npassword = None\n')

    def test_base_config_keywords_are_allowed(self):
        self.scan(image(config={"config": {"Env": ["TOKENIZERS_PARALLELISM=false", "PASSWORD=none"]}}))

    def test_image_root_links(self):
        for target in ('/usr/lib/libc.so.6', '../lib/libc.so.6'):
            image_gate.check_link('usr/bin/libc', target, symbolic=True)
        with self.assertRaises(image_gate.GateError):
            image_gate.check_link('app/link', '../app/.env', symbolic=True)

    def test_chunk_boundaries_and_truncation(self):
        payload = b' ' * (65536 - 5) + b'API_TOKEN="synthetic-placeholder-123"'
        with self.assertRaises(image_gate.GateError):
            image_gate.check_stream(io.BytesIO(payload), len(payload))
        with self.assertRaises(image_gate.GateError):
            image_gate.check_stream(io.BytesIO(b'abc'), 10)

    def test_unquoted_alphanumeric_credentials_in_layer_file(self):
        for key in ("PASSWORD", "TOKEN", "API_KEY"):
            with self.subTest(key=key):
                payload = f"{key}=SyntheticExample123\n".encode()
                with self.assertRaises(image_gate.GateError) as error:
                    self.scan(image([archive({"app/main.py": payload})]))
                self.assertEqual(
                    str(error.exception), "prohibited: literal credential (redacted)"
                )

    def test_unquoted_alphanumeric_credentials_in_config_env(self):
        for key in ("PASSWORD", "TOKEN", "API_KEY"):
            with self.subTest(key=key):
                config = {"config": {"Env": [f"{key}=SyntheticExample123"]}}
                with self.assertRaises(image_gate.GateError) as error:
                    self.scan(image(config=config))
                self.assertEqual(
                    str(error.exception), "prohibited: literal credential (redacted)"
                )

    def test_unquoted_alphanumeric_credentials_in_history_created_by(self):
        for key in ("PASSWORD", "TOKEN", "API_KEY"):
            with self.subTest(key=key):
                config = {"history": [{"created_by": f"RUN {key}=SyntheticExample123"}]}
                with self.assertRaises(image_gate.GateError) as error:
                    self.scan(image(config=config))
                self.assertEqual(
                    str(error.exception), "prohibited: literal credential (redacted)"
                )

    def test_ordinary_identifiers_and_dependency_comparisons_in_layer(self):
        controls = (
            b"token = tokenizer.token\n",
            b"result = apply(dep_token=dep_token0)\n",
            b"result = apply(\n    dep_token=dep_token0\n)\n",
            b"if TOKEN == 'SyntheticExample123': pass\n",
            b"PASSWORD: ExampleType123\n",
            b"password = None\n",
            b"api_key = os.environ.get('API_KEY')\n",
            b"TOKENIZERS_PARALLELISM=false\n",
            b"PASSWORD_LENGTH=16\n",
            b"API_KEY_NAME=example\n",
            b"tokenizers==0.20.0\n",
            b"secretstorage>=3.3.3\n",
            b"token==1.2.3\n",
            b"password>=1.2.3\n",
            b"api_key<=1.2.3\n",
        )
        for payload in controls:
            with self.subTest(payload=payload):
                self.scan(image([archive({"app/main.py": payload})]))

    def test_ordinary_metadata_and_dependency_comparisons(self):
        controls = (
            "TOKENIZERS_PARALLELISM=false",
            "PASSWORD=none",
            "PASSWORD_LENGTH=16",
            "API_KEY_NAME=example",
            "tokenizers==0.20.0",
            "secretstorage>=3.3.3",
            "token==1.2.3",
            "password>=1.2.3",
            "api_key<=1.2.3",
        )
        for value in controls:
            for config in (
                {"config": {"Env": [value]}},
                {"config": {"Labels": {"org.example.description": value}}},
                {"history": [{"created_by": f"RUN echo {value}"}]},
            ):
                with self.subTest(value=value, config=config):
                    self.scan(image(config=config))

    def test_verified_debian_pam_file_raw_and_gzip(self):
        layer = archive({
            "etc/pam.d/common-password": b"# synthetic PAM configuration\n",
            "usr/share/pam/common-password": b"# synthetic PAM configuration\n",
            "usr/share/pam/common-password.md5sums": b"synthetic md5sum\n",
            "var/lib/pam/password": b"Module: unix\n",
            "var/cache/debconf/passwords.dat": b"",
            "usr/share/example.txt": b"synthetic filler\n" * 10000,
        })
        digest = hashlib.sha256(layer).hexdigest()
        with patch.object(image_gate, "DEBIAN_BASE_DIFF_ID", digest, create=True):
            for compress in (lambda value: value, gzip.compress):
                with self.subTest(compress=compress):
                    self.scan(image([compress(layer)]))

    def test_debian_exception_requires_first_layer_bytes_not_config(self):
        layer = archive({"etc/pam.d/common-password": b"# synthetic PAM configuration\n"})
        digest = hashlib.sha256(layer).hexdigest()
        forged = {"rootfs": {"type": "layers", "diff_ids": ["sha256:" + digest]}}
        with patch.object(image_gate, "DEBIAN_BASE_DIFF_ID", digest, create=True):
            for layers in ([archive({"app/main.py": b"pass"}), layer],
                           [archive({"etc/pam.d/common-password": b"# changed synthetic\n"})]):
                with self.subTest(layers=len(layers)), self.assertRaises(image_gate.GateError):
                    self.scan(image(layers, config=forged))

    def test_unverified_pam_filename_still_rejected_with_damaged_gzip_trailer(self):
        layer = archive({
            "etc/pam.d/common-password": b"# synthetic\n",
            "app/filler": b"synthetic filler\n" * 10000,
        })
        compressed = gzip.compress(layer)
        bad_trailer = compressed[:-8] + bytes([compressed[-8] ^ 1]) + compressed[-7:]
        with patch.object(image_gate, "DEBIAN_BASE_DIFF_ID", hashlib.sha256(layer).hexdigest()):
            with self.assertRaisesRegex(image_gate.GateError, "^prohibited: artifact path$"):
                self.scan(image([bad_trailer]))

    def test_debian_exception_requires_exact_name_and_regular_type(self):
        for name, kind in (("etc/pam.d/common-password.bak", tarfile.REGTYPE),
                           ("./etc/pam.d/common-password", tarfile.REGTYPE),
                           ("etc/pam.d/common-password", tarfile.DIRTYPE),
                           ("etc/pam.d/common-password", tarfile.SYMTYPE),
                           ("etc/pam.d/common-password", tarfile.LNKTYPE)):
            output = io.BytesIO()
            with tarfile.open(fileobj=output, mode="w") as tar:
                member = tarfile.TarInfo(name)
                member.type = kind
                member.linkname = "app/main.py"
                tar.addfile(member)
            layer = output.getvalue()
            with self.subTest(name=name, kind=kind), patch.object(
                image_gate, "DEBIAN_BASE_DIFF_ID", hashlib.sha256(layer).hexdigest(), create=True
            ), self.assertRaises(image_gate.GateError):
                self.scan(image([layer]))

    def test_verified_debian_layer_still_checks_payload_and_other_artifacts(self):
        for entries, message in (
            ({"etc/pam.d/common-password": b"TOKEN=SyntheticExample123\n"},
             "prohibited: literal credential (redacted)"),
            ({"etc/pam.d/common-password": b"# synthetic\n", "app/patient.csv": b"synthetic"},
             "prohibited: artifact path"),
        ):
            layer = archive(entries)
            with patch.object(image_gate, "DEBIAN_BASE_DIFF_ID", hashlib.sha256(layer).hexdigest(), create=True):
                with self.assertRaises(image_gate.GateError) as error:
                    self.scan(image([layer]))
                self.assertEqual(str(error.exception), message)
                self.assertNotIn("SyntheticExample123", str(error.exception))

    def test_gnutls_verified_fixture_markers(self):
        name = "usr/lib/x86_64-linux-gnu/libgnutls.so.30.34.3"
        marker = b"-----BEGIN " + b"PRIVATE KEY-----"
        payload = b"inert upstream self-test text\0" + marker + b"\0inert text"
        for kind in (tarfile.REGTYPE, tarfile.AREGTYPE):
            output = io.BytesIO()
            with tarfile.open(fileobj=output, mode="w") as tar:
                member = tarfile.TarInfo(name)
                member.type, member.size = kind, len(payload)
                tar.addfile(member, io.BytesIO(payload))
            layer = output.getvalue()
            with patch.object(image_gate, "DEBIAN_BASE_DIFF_ID", hashlib.sha256(layer).hexdigest()), patch.object(
                image_gate, "DEBIAN_GNUTLS_SHA256", hashlib.sha256(payload).hexdigest(), create=True
            ):
                for compress in (lambda data: data, gzip.compress):
                    with self.subTest(kind=kind, compressed=compress is gzip.compress):
                        self.scan(image([compress(layer)]))

    def test_gnutls_exception_boundaries(self):
        name = "usr/lib/x86_64-linux-gnu/libgnutls.so.30.34.3"
        marker = b"-----BEGIN " + b"PRIVATE KEY-----"
        payload = b"inert text\0" + marker + b"\0inert text"
        original = archive({name: payload})
        forged = {"rootfs": {"diff_ids": ["sha256:" + hashlib.sha256(original).hexdigest()]}}
        cases = [
            ("modified member", archive({name: payload + b"changed"}), True, False),
            ("wrong path", archive({name + ".bak": payload}), True, False),
            ("unverified layer", archive({name: payload, "app/main.py": b"pass"}), False, False),
            ("later layer", original, True, True),
            ("elsewhere", archive({name: payload, "app/main.py": marker}), True, False),
            ("literal", archive({name: payload + b"\nTOKEN=SyntheticExample123\n"}), True, False),
        ]
        output = io.BytesIO()
        with tarfile.open(fileobj=output, mode="w") as tar:
            member = tarfile.TarInfo(name)
            member.type, member.size = tarfile.CONTTYPE, len(payload)
            tar.addfile(member, io.BytesIO(payload))
        cases.append(("nonordinary type", output.getvalue(), True, False))
        for label, layer, repin_layer, later in cases:
            file_digest = hashlib.sha256(
                payload + b"\nTOKEN=SyntheticExample123\n" if label == "literal" else payload
            ).hexdigest()
            with self.subTest(case=label), patch.object(
                image_gate, "DEBIAN_BASE_DIFF_ID", hashlib.sha256(layer if repin_layer else original).hexdigest()
            ), patch.object(image_gate, "DEBIAN_GNUTLS_SHA256", file_digest, create=True):
                layers = [archive({"app/main.py": b"pass"}), layer] if later else [layer]
                with self.assertRaises(image_gate.GateError):
                    self.scan(image(layers, config=forged))

    def test_gnutls_verified_candidate_keeps_strict_tar_and_link_checks(self):
        name = "usr/lib/x86_64-linux-gnu/libgnutls.so.30.34.3"
        payload = b"inert text\0" + b"-----BEGIN " + b"PRIVATE KEY-----"
        output = io.BytesIO()
        with tarfile.open(fileobj=output, mode="w") as tar:
            member = tarfile.TarInfo(name)
            member.size = len(payload)
            tar.addfile(member, io.BytesIO(payload))
            link = tarfile.TarInfo("app/reference")
            link.type, link.linkname = tarfile.SYMTYPE, "/app/patient.csv"
            tar.addfile(link)
        malformed = archive({name: payload})[:-1]
        for layer in (output.getvalue(), malformed):
            for compress in (lambda data: data, gzip.compress):
                with self.subTest(length=len(layer), compressed=compress is gzip.compress), patch.object(
                    image_gate, "DEBIAN_BASE_DIFF_ID", hashlib.sha256(layer).hexdigest()
                ), patch.object(image_gate, "DEBIAN_GNUTLS_SHA256", hashlib.sha256(payload).hexdigest()):
                    with self.assertRaises(image_gate.GateError):
                        self.scan(image([compress(layer)]))
