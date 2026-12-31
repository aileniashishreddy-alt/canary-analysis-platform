"""Tests with SYNTHETIC data only (nothing is written to reports/)."""
import os, sys, threading, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "application", "src"))
import analyze, lib, app


class T(unittest.TestCase):
    def test_wilson(self):
        lo, hi = analyze.wilson(5, 5); self.assertAlmostEqual(lo, 0.566, places=2); self.assertAlmostEqual(hi, 1.0, places=2)
        lo, hi = analyze.wilson(0, 5); self.assertAlmostEqual(lo, 0.0, places=2); self.assertAlmostEqual(hi, 0.434, places=2)

    def test_summarize_samples(self):
        s = [(1.0, 200, 0.01, "v1"), (2.0, 500, 0.01, "bad"), (3.0, 200, 0.5, "bad"), (4.0, 200, 0.01, "v1"), (5.0, 0, 3.0, None)]
        m = lib.summarize(s, 0, 10, bad_tag="bad")
        self.assertEqual((m["requests"], m["errors"], m["slow"], m["bad_requests"], m["bad_version_served"]), (5, 2, 1, 3, 2))

    def test_loadgen_against_live_app(self):
        app.ERROR_RATE, app.LATENCY_MS, app.VERSION = 1.0, 0, "live"
        srv = app.create_server(0); threading.Thread(target=srv.serve_forever, daemon=True).start()
        lg = lib.LoadGen(f"http://127.0.0.1:{srv.server_address[1]}", rps=40, workers=4); lg.start()
        import time; t0 = time.time(); time.sleep(1.5); lg.stop(); srv.shutdown()
        m = lib.summarize(lg.samples, t0, time.time(), bad_tag="live")
        self.assertGreater(m["requests"], 30); self.assertEqual(m["errors"], m["requests"]); self.assertEqual(m["exposure_pct"], 100.0)

    def test_analysis_decisions(self):
        def row(sc, arm, out, bad, br):
            return {"scenario": sc, "arm": arm, "outcome": out, "scenario_bad": bad, "bad_requests": br, "errors": br, "slow": 0,
                    "exposure_pct": 10.0, "peak_exposure_pct": 30.0, "time_to_verdict_s": 50.0, "requests": 1000}
        rows = [row("S2", "rolling", "promoted", True, 200), row("S2", "canary-auto", "aborted", True, 20),
                row("S0", "canary-auto", "aborted", False, 0), row("S0", "canary-auto", "promoted", False, 0)]
        s = analyze.summarize(rows)
        self.assertEqual(s[("S2", "rolling")]["correct"], 0); self.assertEqual(s[("S2", "canary-auto")]["correct"], 1)
        self.assertEqual(s[("S0", "canary-auto")]["correct"], 1)   # one false rollback
        self.assertIn("False rollbacks on the healthy release (canary-auto): 1/2", analyze.markdown(s))


if __name__ == "__main__":
    unittest.main()
