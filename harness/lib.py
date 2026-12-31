"""Helpers: kubectl wrappers, client-side load generator, per-trial metric computation."""
import json
import statistics as st
import subprocess
import threading
import time
import urllib.error
import urllib.request

IMAGE = "canary-registry.localhost:5000/canary-app"
STABLE_TAG = "v1"
REPLICAS = 10
SLOW_S = 0.25          # a request slower than this counts as "bad" (matches the analysis latency threshold)

ARMS = {
    "rolling":      {"ns": "rolling",      "url": "http://localhost:8091", "kind": "deployment"},
    "canary-blind": {"ns": "canary-blind", "url": "http://localhost:8092", "kind": "rollout"},
    "canary-auto":  {"ns": "canary-auto",  "url": "http://localhost:8093", "kind": "rollout"},
}
SCENARIOS = {
    "S0": {"tag": "v2-good",  "bad": False, "desc": "Healthy release (false-rollback control)"},
    "S1": {"tag": "v2-crash", "bad": True,  "desc": "Crashes on start (probes can see it)"},
    "S2": {"tag": "v2-err20", "bad": True,  "desc": "20% HTTP 500, probes pass"},
    "S3": {"tag": "v2-err5",  "bad": True,  "desc": "5% HTTP 500, probes pass (subtle)"},
    "S4": {"tag": "v2-slow",  "bad": True,  "desc": "+400 ms latency, probes pass"},
}


def sh(cmd, timeout=60):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def kubectl(*args, ns=None, timeout=60):
    return sh(["kubectl"] + (["-n", ns] if ns else []) + list(args), timeout=timeout)


def kjson(*args, ns=None):
    r = kubectl(*args, "-o", "json", ns=ns)
    if r.returncode:
        raise RuntimeError(r.stderr.strip())
    return json.loads(r.stdout)


def workload(arm):
    c = ARMS[arm]
    return kjson("get", c["kind"], "canary-app", ns=c["ns"])


def trigger(arm, tag):
    c = ARMS[arm]
    if c["kind"] == "deployment":
        return kubectl("set", "image", "deploy/canary-app", f"app={IMAGE}:{tag}", ns=c["ns"])
    patch = json.dumps([{"op": "replace", "path": "/spec/template/spec/containers/0/image", "value": f"{IMAGE}:{tag}"}])
    return kubectl("patch", "rollout", "canary-app", "--type=json", "-p", patch, ns=c["ns"])


def current_hash(arm):
    return workload(arm).get("status", {}).get("currentPodHash")


def is_stable_healthy(arm):
    w = workload(arm)
    img = w["spec"]["template"]["spec"]["containers"][0]["image"].rsplit(":", 1)[-1]
    s = w.get("status", {})
    if img != STABLE_TAG:
        return False
    if ARMS[arm]["kind"] == "deployment":
        return s.get("readyReplicas") == REPLICAS and s.get("updatedReplicas") == REPLICAS and s.get("replicas") == REPLICAS
    return s.get("phase") == "Healthy" and s.get("availableReplicas") == REPLICAS


def terminal_outcome(arm, initial_hash=None):
    """promoted | aborted (rolled back by analysis) | stalled (progress deadline, not promoted) | None (still running)"""
    w = workload(arm)
    s = w.get("status", {})
    if ARMS[arm]["kind"] == "deployment":
        conds = {c["type"]: c for c in s.get("conditions", [])}
        if s.get("observedGeneration", 0) < w["metadata"]["generation"]:
            return None
        if conds.get("Progressing", {}).get("reason") == "ProgressDeadlineExceeded":
            return "stalled"
        if s.get("updatedReplicas") == REPLICAS and s.get("readyReplicas") == REPLICAS and s.get("replicas") == REPLICAS:
            return "promoted"
        return None
    if s.get("currentPodHash") in (None, initial_hash):          # controller has not picked up the change yet
        return None
    phase = s.get("phase")
    if phase == "Healthy" and s.get("stableRS") == s.get("currentPodHash"):
        return "promoted"
    if phase == "Degraded":
        return "aborted" if s.get("abort") else "stalled"
    return None


def wait_until(cond, timeout, interval=1.0):
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        try:
            if cond():
                return time.perf_counter() - t0
        except Exception:
            pass
        time.sleep(interval)
    return None


class LoadGen:
    """Constant-rate client load. samples: (timestamp, status|0, latency_s, version|None)."""

    def __init__(self, url, rps=20, workers=10):
        self.url, self.period, self.workers = url, workers / rps, workers
        self.samples, self._stop, self._threads = [], threading.Event(), []

    def _worker(self):
        while not self._stop.is_set():
            t = time.time()
            status, ver = 0, None
            try:
                with urllib.request.urlopen(self.url, timeout=3) as r:
                    status, ver = r.status, r.headers.get("X-App-Version")
            except urllib.error.HTTPError as e:
                status, ver = e.code, e.headers.get("X-App-Version")
            except Exception:
                pass
            self.samples.append((t, status, time.time() - t, ver))
            time.sleep(max(0.0, self.period - (time.time() - t)))

    def start(self):
        self._threads = [threading.Thread(target=self._worker, daemon=True) for _ in range(self.workers)]
        for i, th in enumerate(self._threads):
            th.start(); time.sleep(self.period / self.workers)

    def stop(self):
        self._stop.set()
        for th in self._threads:
            th.join(timeout=5)


def summarize(samples, t0, t1, bad_tag=None, window=5.0):
    s = [x for x in samples if t0 <= x[0] <= t1]
    total = len(s)
    errors = sum(1 for x in s if x[1] != 200)
    slow = sum(1 for x in s if x[1] == 200 and x[2] > SLOW_S)
    bad_served = sum(1 for x in s if bad_tag and x[3] == bad_tag)
    peak = 0.0
    if bad_tag:
        t = t0
        while t < t1:
            w = [x for x in s if t <= x[0] < t + window]
            if len(w) >= 5:
                peak = max(peak, 100.0 * sum(1 for x in w if x[3] == bad_tag) / len(w))
            t += window
    lat = sorted(x[2] for x in s if x[1] == 200)
    return {"requests": total, "errors": errors, "slow": slow, "bad_requests": errors + slow,
            "bad_version_served": bad_served,
            "exposure_pct": round(100.0 * bad_served / total, 2) if total else None,
            "peak_exposure_pct": round(peak, 1),
            "p95_ms": round(1000 * lat[int(0.95 * (len(lat) - 1))], 1) if lat else None}
