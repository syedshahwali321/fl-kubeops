# FL-KubeOps FL Clients

Federated learning client implementation using Flower SecAgg+.

## Responsibilities
- Local model training on private edge node data
- Secure model update transmission to aggregation server
- Simulated industrial IoT anomaly detection benchmark

## Tech Stack
Python · Flower SecAgg+ · PyTorch

## Container image

The client image installs the CPU-only lock configuration and verifies PyTorch `2.15.0+cpu`. Run it with a non-root user, a read-only root filesystem, and all Linux capabilities dropped.

## Status
Active development — Spring 2026
