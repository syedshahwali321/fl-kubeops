"""Synthetic Docker-save regression fixtures; no real data or credentials."""
import gzip
import io
import json
import subprocess
import tarfile
import tempfile
import unittest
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
