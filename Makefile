PYTHON ?= python
.PHONY: up down smoke seed identity checkout replay
up down smoke seed identity checkout replay:
	$(PYTHON) scripts/local.py $@

.PHONY: lint test integration test-report
lint test integration test-report:
	$(PYTHON) scripts/checks.py $@
