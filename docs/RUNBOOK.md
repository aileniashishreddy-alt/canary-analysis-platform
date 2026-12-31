# Runbook

## Setup (macOS M1, 8 GB)
1. Use OrbStack or Colima (`colima start --cpu 4 --memory 4`). `brew install k3d kubectl python3`. Optional: `brew install argoproj/tap/kubectl-argo-rollouts` for the live dashboard (great for the viva).
2. If the self-healing project's cluster exists: `k3d cluster delete sentinel` (this project uses ports 8091-8093 and 5001, so they can technically coexist but RAM is tight).
3. `make cluster images rollouts prometheus arms`.
4. Smoke checks:
   - `curl -i localhost:8091` (also 8092, 8093) → 200 with `X-App-Version: v1`.
   - `kubectl -n monitoring port-forward svc/prometheus 9090:9090` → Status ▸ Targets shows 30 pod targets UP; query `sum by (namespace)(rate(app_requests_total[30s]))`.
   - Query used by the analysis returns a value (substitute a real hash from `kubectl -n canary-auto get pods --show-labels`): `app_requests_total{rollouts_pod_template_hash="<hash>"}`.
5. **Dry run before the full study:** in one terminal generate load (`while true; do curl -s localhost:8093 >/dev/null; sleep 0.05; done`), in another patch the image to `v2-err20`:
   `kubectl -n canary-auto patch rollout canary-app --type=json -p '[{"op":"replace","path":"/spec/template/spec/containers/0/image","value":"canary-registry.localhost:5000/canary-app:v2-err20"}]'`
   then `kubectl -n canary-auto get rollout,analysisrun`. Expect an AnalysisRun to fail and the rollout to become `Degraded` (aborted). Fix any query/label issue **before** running experiments.

## Running the study
`python3 harness/run_experiments.py --trials 3` (add `--arms`, `--scenarios`, `--seed`). Each trial: delete+recreate the arm at `v1`, 15 s warm-up, trigger release, wait for verdict (promoted/aborted/stalled, timeout 300 s), 10 s tail. Close other apps and keep the laptop on power and awake (`caffeinate -i`). Results are appended to `reports/experiments/<run>.jsonl`; rerun `make report` any time.

## Design notes (viva)
- **Why replica-based splitting?** No ingress/mesh needed (saves RAM). Weight resolution is the pod ratio (10 replicas → 10 % steps) and kube-proxy balances randomly, so realised traffic share is approximate; the harness therefore reports *measured* exposure from response headers, not nominal weights.
- **Why client-side measurement?** Prometheus is what the controller sees; the load generator is what users see. Using an independent observer avoids circular evaluation.
- **Why S2-S4 pass probes:** it demonstrates that liveness/readiness check *process health*, not *release quality*. Only metrics-based analysis sees it.
- **Why `failureLimit: 1`:** one failed measurement is tolerated (noise at low canary traffic), the second aborts. It trades a few seconds of detection time for fewer false rollbacks. A good extension study is to vary `failureLimit` and thresholds.
- **S3 (5 % errors)** is deliberately hard: at 10 % weight the canary receives ~2 rps, so a 30 s window contains ~60 requests and may show 0 errors by chance. Expect detection at the 30 % step; report that honestly.
- **`stalled`** = progress deadline exceeded (e.g., S1 crash loop) without an analysis abort. For the user this is still safe (old pods serve), but the rollout is stuck rather than reverted. Mention in discussion.
- Argo Rollouts version: `ROLLOUTS_VERSION=v1.x.y scripts/30-rollouts.sh` to pin once you know a good version.

## Troubleshooting
- `ImagePullBackOff`: run `make images`; manifests pull `canary-registry.localhost:5000/...`.
- AnalysisRun `Error` (not `Failed`): query returned no data → check labels (`rollouts_pod_template_hash`, `namespace`) in Prometheus; confirm pods are annotated and scraped.
- Rollout never leaves step 0: canary pods not Ready (`kubectl describe pod`).
- Harness `reset failed`: `kubectl -n <arm> get all`; delete stuck resources and rerun.
- Timeouts everywhere: laptop is memory-starved; reduce to `--arms canary-auto,rolling` first or stop other apps.
