#!/usr/bin/env python3
"""Runs every (scenario x arm x trial) in RANDOMISED order and appends one JSON line per trial.
  python3 harness/run_experiments.py --trials 3
  python3 harness/run_experiments.py --arms canary-auto --scenarios S2,S3 --trials 5
"""
import argparse, json, pathlib, random, sys, time
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from lib import (ARMS, SCENARIOS, LoadGen, STABLE_TAG, current_hash, is_stable_healthy, kubectl,  # noqa: E402
                 sh, summarize, terminal_outcome, trigger, wait_until)

ROOT = pathlib.Path(__file__).resolve().parent.parent


def reset(arm):
    f = ROOT / "k8s" / "arms" / f"{arm}.yaml"
    kubectl("delete", "-f", str(f), "--ignore-not-found", "--wait=true", timeout=180)
    time.sleep(2)
    kubectl("apply", "-f", str(f))
    return wait_until(lambda: is_stable_healthy(arm), 240, 2) is not None


def run_trial(arm, sc_id, timeout):
    cfg, sc = ARMS[arm], SCENARIOS[sc_id]
    if not reset(arm):
        return {"error": "reset failed"}
    lg = LoadGen(cfg["url"]); lg.start(); time.sleep(15)            # warm-up (also primes Prometheus series)
    init_hash = current_hash(arm) if cfg["kind"] == "rollout" else None
    t0 = time.time(); trigger(arm, sc["tag"])
    outcome, t_term = None, None
    while time.time() - t0 < timeout:
        try:
            outcome = terminal_outcome(arm, init_hash)
        except Exception:
            outcome = None
        if outcome:
            t_term = time.time(); break
        time.sleep(1)
    time.sleep(10)                                                    # tail: does impact persist after the verdict?
    lg.stop(); t_end = time.time()
    m = summarize(lg.samples, t0, t_end, bad_tag=sc["tag"] if sc["bad"] else None)
    return {"outcome": outcome or "timeout", "time_to_verdict_s": round(t_term - t0, 1) if t_term else None, **m}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--scenarios", default=",".join(SCENARIOS))
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    ctx = sh(["kubectl", "config", "current-context"]).stdout.strip()
    if ctx != "k3d-canary":
        sys.exit(f"refusing to run against context '{ctx}' (expected k3d-canary)")
    plan = [(s, arm, i) for s in a.scenarios.split(",") for arm in a.arms.split(",") for i in range(1, a.trials + 1)]
    random.Random(a.seed).shuffle(plan)                              # randomised order limits time/thermal bias
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = ROOT / "reports" / "experiments" / f"{run_id}.jsonl"; out.parent.mkdir(parents=True, exist_ok=True)
    print(f"run {run_id}: {len(plan)} trials -> {out}")
    for n, (s, arm, i) in enumerate(plan, 1):
        r = run_trial(arm, s, a.timeout)
        row = {"run_id": run_id, "scenario": s, "tag": SCENARIOS[s]["tag"], "scenario_bad": SCENARIOS[s]["bad"],
               "arm": arm, "trial": i, "order": n, "ts": datetime.now(timezone.utc).isoformat(), **r}
        with out.open("a") as f:
            f.write(json.dumps(row) + "\n")
        print(f"[{n}/{len(plan)}] {s} {arm:13s} #{i}: {r.get('outcome')} verdict={r.get('time_to_verdict_s')}s "
              f"bad_requests={r.get('bad_requests')} peak_exposure={r.get('peak_exposure_pct')}%", flush=True)
    print("done -> python3 harness/analyze.py")


if __name__ == "__main__":
    main()
