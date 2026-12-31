#!/usr/bin/env bash
# One image tag per "release". v1 = current stable; v2-* = candidate releases (good + 4 faulty).
set -euo pipefail; cd "$(dirname "$0")/../application"
REG="${REG:-localhost:5001}"     # push path from host; cluster pulls canary-registry.localhost:5000
build() { tag="$1"; shift; docker build -q -t "$REG/canary-app:$tag" --build-arg APP_VERSION="$tag" "$@" . && docker push -q "$REG/canary-app:$tag"; echo "pushed $tag"; }
build v1
build v2-good
build v2-crash --build-arg APP_MODE=crash
build v2-err20 --build-arg ERROR_RATE=0.20
build v2-err5  --build-arg ERROR_RATE=0.05
build v2-slow  --build-arg LATENCY_MS=400
