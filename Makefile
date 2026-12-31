.PHONY: test cluster images rollouts prometheus arms experiments report teardown manifests
test:        ; (cd application && python3 -m unittest discover -s tests) && python3 harness/tests/test_harness.py
manifests:   ; python3 k8s/generate.py
cluster:     ; scripts/10-cluster.sh
images:      ; scripts/20-build-images.sh
rollouts:    ; scripts/30-rollouts.sh
prometheus:  ; scripts/40-prometheus.sh
arms:        ; scripts/50-deploy-arms.sh
experiments: ; python3 harness/run_experiments.py --trials 3
report:      ; python3 harness/analyze.py
teardown:    ; scripts/99-teardown.sh
