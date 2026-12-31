#!/usr/bin/env bash
miss=0; for t in docker k3d kubectl python3; do command -v $t >/dev/null || { echo "MISSING: $t"; miss=1; }; done
docker info >/dev/null 2>&1 || { echo "Docker daemon not reachable (start OrbStack/Colima)"; miss=1; }
[ $miss = 0 ] && echo "all prerequisites present" || exit 1
