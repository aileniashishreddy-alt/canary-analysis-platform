#!/usr/bin/env bash
set -euo pipefail; cd "$(dirname "$0")/.."
kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f monitoring/prometheus.yaml
kubectl -n monitoring rollout status deploy/prometheus --timeout=180s
echo "UI: kubectl -n monitoring port-forward svc/prometheus 9090:9090"
