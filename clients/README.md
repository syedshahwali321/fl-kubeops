# FL-KubeOps FL Clients

Federated learning client implementation using Flower SecAgg+.

## Responsibilities
- Local model training on private edge node data
- Secure model update transmission to aggregation server
- Simulated industrial IoT anomaly detection benchmark

## Tech Stack
Python · Flower SecAgg+ · PyTorch

## Container image

The client image uses the CPU-only lock configuration; the verified runtime reports PyTorch `2.15.0+cpu`.

## Status
Active development — Spring 2026

## Runtime self-check

Run `python -m fl_client` from the client environment. A supported Python 3.12
runtime with CPU-only `torch==2.15.0+cpu` prints the versions and `selfcheck: ok`.
Unsupported Python or torch versions, missing torch, and CUDA-enabled builds are
reported on stderr with a nonzero exit status.
