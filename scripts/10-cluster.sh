#!/usr/bin/env bash
set -euo pipefail; cd "$(dirname "$0")/.."
k3d cluster create --config k3d/cluster.yaml
kubectl wait --for=condition=Ready nodes --all --timeout=180s
