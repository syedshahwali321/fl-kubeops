# FL-KubeOps FL Clients

The client currently provides only a CPU readiness self-check and unit tests.
Local training, update transmission and round orchestration are not implemented.
Flower SecAgg+ is the chosen secure aggregation design, with no client integration.

## Container image

The client image uses the CPU-only lock configuration; the verified runtime reports PyTorch `2.15.0+cpu`.

## Runtime self-check

Run `python -m fl_client` from the client environment. A supported Python 3.12
runtime with CPU-only `torch==2.15.0+cpu` prints the versions and `selfcheck: ok`.
Unsupported Python or torch versions, missing torch, and CUDA-enabled builds are
reported on stderr with a nonzero exit status.
