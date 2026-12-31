#!/usr/bin/env bash
# ROLLOUTS_VERSION=v1.x.y to pin (recommended once you know the version works for you); default = latest release
set -euo pipefail
V="${ROLLOUTS_VERSION:-latest}"
if [ "$V" = latest ]; then URL="https://github.com/argoproj/argo-rollouts/releases/latest/download/install.yaml"
else URL="https://github.com/argoproj/argo-rollouts/releases/download/${V}/install.yaml"; fi
kubectl create namespace argo-rollouts --dry-run=client -o yaml | kubectl apply -f -
kubectl apply --server-side --force-conflicts -n argo-rollouts -f "$URL"
kubectl -n argo-rollouts rollout status deploy/argo-rollouts --timeout=180s
echo "optional dashboard: brew install argoproj/tap/kubectl-argo-rollouts && kubectl argo rollouts dashboard"
