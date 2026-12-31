#!/usr/bin/env bash
set -euo pipefail; cd "$(dirname "$0")/.."
kubectl apply -f k8s/namespaces.yaml
for a in rolling canary-blind canary-auto; do kubectl apply -f k8s/arms/$a.yaml; done
sleep 20
for p in 8091 8092 8093; do printf "%s: " $p; curl -s -m 3 localhost:$p; echo; done
