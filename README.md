# Metric-Gated Progressive Delivery: Does Automated Canary Analysis Protect Users Better Than Rolling Updates?

Local (₹0) study on k3d + Argo Rollouts + Prometheus. Three delivery strategies ("arms") ship the *same* releases to the *same* app,
while a client-side load generator measures what users actually experience.

| Arm | Mechanism | Port |
|---|---|---|
| `rolling` | Kubernetes Deployment, readiness probes, `maxSurge 2 / maxUnavailable 0` | 8091 |
| `canary-blind` | Argo Rollouts canary 10→30→60→100 % with timed pauses, **no analysis** | 8092 |
| `canary-auto` | Same canary + **Prometheus-gated AnalysisTemplate** (5xx ratio < 2 %, p95 < 250 ms) → automatic abort/rollback | 8093 |

Five candidate releases (built from one codebase, one image tag each): `S0` healthy, `S1` crashes on start, `S2` 20 % errors,
`S3` 5 % errors, `S4` +400 ms latency. S2-S4 **pass readiness/liveness probes**, which is exactly where plain rolling updates fail.
`canary-blind` isolates the value of *analysis* from the value of *gradual exposure*.

**Research question:** How much does automated, metric-based canary analysis reduce user-facing impact of faulty releases compared with rolling updates and unanalysed canaries, and what does it cost in rollout time and false rollbacks?

**Measured per trial:** decision correctness (promote good / don't promote bad), bad requests (errors + slow), exposure and peak exposure to the faulty version, time to verdict. Trial order is randomised; Wilson 95 % CIs are reported.

```
load generator (20 rps) ─► arm Service ─► stable pods + canary pods (replica-ratio split, 10 replicas)
                                              │ /metrics (5 s scrape)
Argo Rollouts ◄── AnalysisRun queries ◄── Prometheus (canary pods selected by rollouts_pod_template_hash)
```

## Quick start (see docs/RUNBOOK.md)
```bash
k3d cluster delete sentinel 2>/dev/null   # only if you still have the other project's cluster
scripts/00-prereqs.sh && make cluster images rollouts prometheus arms
make experiments        # 3 trials per cell ≈ 2.5-3.5 h; use --trials 5 for tighter CIs
make report             # reports/results.md + reports/metrics/bad_requests.svg
```

## Status
Implemented and run end to end on a local k3d cluster (Argo Rollouts v1.11.0, Prometheus v2.55.1). Raw trial data is in `reports/experiments/`; the generated analysis is in `reports/results.md`. Some cells have only 3 trials and two cells were extended after the first run (see the report). Results come from a single laptop and synthetic faults.
