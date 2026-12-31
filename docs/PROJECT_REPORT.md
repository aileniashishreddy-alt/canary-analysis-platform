# Metric-Gated Progressive Delivery on Kubernetes: An Empirical Comparison of Rolling Updates, Blind Canaries and Automated Canary Analysis

**Student:** _name_  **Programme:** _PG programme_  **Guide:** _professor_  **Date:** _date_

## 1. Abstract
_(Write last: problem, method, 2-3 measured headline numbers from `reports/results.md`, conclusion.)_

## 2. Problem statement and objectives
Releases that pass health probes can still degrade user experience (elevated error rates, latency regressions). Rolling updates expose all users to such releases. Progressive delivery limits exposure; automated analysis can also stop the rollout. Objectives: (1) build a reproducible local progressive-delivery lab; (2) implement three strategies on identical workloads; (3) quantify user impact, decision quality and cost; (4) discuss limits and tuning.

## 3. Research question and hypotheses
RQ: *How much does automated metric-based canary analysis reduce user-facing impact of faulty releases compared with rolling updates and unanalysed canaries, and at what cost in rollout time and false rollbacks?*
- H1: For probe-passing faults (S2-S4) `canary-auto` yields fewer bad requests and lower exposure than both other arms.
- H2: `canary-blind` limits exposure only by time-slicing; it still promotes faulty releases, so its decision quality equals `rolling` for S2-S4.
- H3: For the crash release (S1), all arms protect users (readiness gating); differences are in whether the rollout is reverted or stalled.
- H4: Subtle faults (S3) are detected later than severe ones (S2), and analysis adds rollout time on healthy releases.

## 4. System design
README diagram; Argo Rollouts canary steps; AnalysisTemplate (error ratio < 2 %, p95 < 250 ms, `failureLimit 1`, 10 s interval); Prometheus scraping every 5 s; canary pods isolated by `rollouts_pod_template_hash`. _(Add rendered architecture figure.)_

## 5. Methodology
| Scenario | Release behaviour | Probes see it? |
|---|---|---|
| S0 | healthy | - (control for false rollbacks) |
| S1 | exits on start | yes |
| S2 | 20 % HTTP 500 | no |
| S3 | 5 % HTTP 500 | no |
| S4 | +400 ms latency | no |

Procedure per trial: recreate arm at stable `v1` (10 replicas) → 15 s warm-up under 20 rps constant load → trigger release → wait for verdict → 10 s tail. Trial order randomised (fixed seed recorded). Outputs per trial: outcome, time to verdict, requests, errors, slow requests (> 250 ms), faulty-version exposure and peak 5 s exposure, client p95.
Metrics: correct decision rate (with Wilson 95 % CI), bad requests = errors + slow, exposure, time to verdict.

## 6. Results
Insert/refer to `reports/results.md` and `reports/metrics/bad_requests.svg`. **Only report numbers that appear in your result files.** Discuss each hypothesis, including those not supported.

## 7. Discussion and threats to validity
- Traffic split is by replica ratio, not weighted routing; realised shares vary (reported via measured exposure).
- Synthetic faults with fixed rates; real regressions are messier and may correlate with traffic type.
- One machine hosts cluster, Prometheus and load generator; CPU contention may inflate latencies.
- Small n per cell (3-5): CIs are wide; avoid strong claims, report effect sizes.
- Python demo app; thresholds (2 %, 250 ms) are tuned to this lab, not universal.
- Detection depends on traffic volume: at low request rates analysis windows contain few samples.
- Prometheus scrape interval (5 s) and rate window (30 s) bound detection latency from below.

## 8. Conclusion and future work
_(Fill from results.)_ Ideas: sweep `failureLimit`/thresholds (ROC-style trade-off between detection and false rollbacks); weighted traffic routing with an ingress or mesh; GitOps-driven promotion; SLO burn-rate based analysis; multi-metric business KPIs.

## 9. References
Argo Rollouts docs (canary, analysis, Prometheus provider); Prometheus docs (histograms, `histogram_quantile`); Kubernetes docs (rolling updates, probes); Google SRE Workbook (canarying releases); Wilson (1927) for binomial intervals.
