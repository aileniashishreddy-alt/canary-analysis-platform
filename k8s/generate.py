#!/usr/bin/env python3
"""Generates k8s/arms/*.yaml and k8s/namespaces.yaml so the three arms stay identical except for the strategy."""
import pathlib, textwrap

OUT = pathlib.Path(__file__).parent
REG = "canary-registry.localhost:5000"
ARMS = {"rolling": 30091, "canary-blind": 30092, "canary-auto": 30093}

POD = f"""\
metadata:
  labels:
    app: canary-app
  annotations:
    prometheus.io/scrape: "true"
    prometheus.io/port: "8080"
spec:
  containers:
    - name: app
      image: {REG}/canary-app:v1
      ports:
        - {{name: http, containerPort: 8080}}
      readinessProbe: {{httpGet: {{path: /readyz, port: http}}, periodSeconds: 2, failureThreshold: 2}}
      livenessProbe: {{httpGet: {{path: /healthz, port: http}}, initialDelaySeconds: 5, periodSeconds: 5}}
      resources: {{requests: {{cpu: 20m, memory: 24Mi}}, limits: {{cpu: 100m, memory: 64Mi}}}}
"""

COMMON = """\
  replicas: 10
  minReadySeconds: 5
  progressDeadlineSeconds: 60
  selector:
    matchLabels: {app: canary-app}
"""

STEPS = """\
        - setWeight: 10
        - pause: {duration: 30s}
        - setWeight: 30
        - pause: {duration: 30s}
        - setWeight: 60
        - pause: {duration: 30s}
"""

ANALYSIS = """\
      analysis:
        startingStep: 1
        templates:
          - templateName: canary-health
        args:
          - name: canary-hash
            valueFrom:
              podTemplateHashValue: Latest
"""


def service(ns, port):
    return f"""apiVersion: v1
kind: Service
metadata: {{name: canary-app, namespace: {ns}, labels: {{app: canary-app}}}}
spec:
  type: NodePort
  selector: {{app: canary-app}}
  ports:
    - {{name: http, port: 80, targetPort: http, nodePort: {port}}}
"""


def template_block():
    return "  template:\n" + textwrap.indent(POD, "    ")


def deployment(ns, port):
    return f"""apiVersion: apps/v1
kind: Deployment
metadata: {{name: canary-app, namespace: {ns}, labels: {{app: canary-app}}}}
spec:
{COMMON}  strategy:
    type: RollingUpdate
    rollingUpdate: {{maxSurge: 2, maxUnavailable: 0}}
{template_block()}---
{service(ns, port)}"""


def rollout(ns, port, auto):
    return f"""apiVersion: argoproj.io/v1alpha1
kind: Rollout
metadata: {{name: canary-app, namespace: {ns}, labels: {{app: canary-app}}}}
spec:
{COMMON}  revisionHistoryLimit: 1
  strategy:
    canary:
      maxSurge: 2
      maxUnavailable: 0
      steps:
{STEPS}{ANALYSIS if auto else ""}{template_block()}---
{service(ns, port)}"""


ANALYSIS_TEMPLATE = """\
---
apiVersion: argoproj.io/v1alpha1
kind: AnalysisTemplate
metadata: {name: canary-health, namespace: canary-auto}
spec:
  args:
    - name: canary-hash
    - {name: error-threshold, value: "0.02"}      # abort if canary 5xx ratio >= 2%
    - {name: latency-threshold, value: "0.25"}    # abort if canary p95 latency >= 250 ms
  metrics:
    - name: error-ratio
      interval: 10s
      initialDelay: 15s
      failureLimit: 1                              # 2nd failed measurement aborts the rollout
      consecutiveErrorLimit: 6
      successCondition: isNaN(result[0]) || result[0] < {{args.error-threshold}}
      provider:
        prometheus:
          address: http://prometheus.monitoring.svc:9090
          query: |
            (sum(rate(app_requests_total{namespace="canary-auto",rollouts_pod_template_hash="{{args.canary-hash}}",code=~"5.."}[30s])) or vector(0))
            /
            sum(rate(app_requests_total{namespace="canary-auto",rollouts_pod_template_hash="{{args.canary-hash}}"}[30s]))
    - name: latency-p95
      interval: 10s
      initialDelay: 15s
      failureLimit: 1
      consecutiveErrorLimit: 6
      successCondition: isNaN(result[0]) || result[0] < {{args.latency-threshold}}
      provider:
        prometheus:
          address: http://prometheus.monitoring.svc:9090
          query: |
            histogram_quantile(0.95, sum by (le) (rate(app_request_duration_seconds_bucket{namespace="canary-auto",rollouts_pod_template_hash="{{args.canary-hash}}"}[30s])))
"""

(OUT / "arms").mkdir(exist_ok=True)
(OUT / "arms/rolling.yaml").write_text(deployment("rolling", ARMS["rolling"]))
(OUT / "arms/canary-blind.yaml").write_text(rollout("canary-blind", ARMS["canary-blind"], False))
(OUT / "arms/canary-auto.yaml").write_text(rollout("canary-auto", ARMS["canary-auto"], True) + ANALYSIS_TEMPLATE)
(OUT / "namespaces.yaml").write_text("".join(
    f"apiVersion: v1\nkind: Namespace\nmetadata: {{name: {n}}}\n---\n" for n in ARMS).rstrip("-\n") + "\n")
print("generated", sorted(p.name for p in OUT.rglob("*.yaml")))
