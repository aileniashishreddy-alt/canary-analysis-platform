import os, sys, threading, time, unittest, urllib.request, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import app


def get(port, path="/"):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
            return r.status, r.read().decode(), r.headers.get("X-App-Version")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(), e.headers.get("X-App-Version")


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = app.create_server(0); cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        app.ERROR_RATE, app.LATENCY_MS, app.VERSION = 0.0, 0.0, "t1"

    def test_healthy_and_version_header(self):
        code, _, ver = get(self.port)
        self.assertEqual((code, ver), (200, "t1"))

    def test_probes_pass_even_when_faulty(self):
        app.ERROR_RATE = 1.0
        self.assertEqual(get(self.port, "/healthz")[0], 200)
        self.assertEqual(get(self.port, "/readyz")[0], 200)
        self.assertEqual(get(self.port)[0], 500)

    def test_error_rate_statistical(self):
        app.ERROR_RATE = 0.5
        codes = [get(self.port)[0] for _ in range(200)]
        self.assertTrue(60 < codes.count(500) < 140)

    def test_latency(self):
        app.LATENCY_MS = 120
        t = time.perf_counter(); get(self.port)
        self.assertGreaterEqual(time.perf_counter() - t, 0.12)

    def test_metrics_histogram_and_codes(self):
        app.ERROR_RATE = 1.0; get(self.port)
        _, body, _ = get(self.port, "/metrics")
        self.assertIn('app_requests_total{code="500"}', body)
        self.assertIn('app_request_duration_seconds_bucket{le="+Inf"}', body)
        self.assertIn("app_request_duration_seconds_count", body)


if __name__ == "__main__":
    unittest.main()
