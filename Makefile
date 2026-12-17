PYTHON ?= python
.PHONY: up down smoke seed identity
up down smoke seed identity:
	$(PYTHON) scripts/local.py $@

.PHONY: lint test integration test-report
lint test integration test-report:
	$(PYTHON) scripts/checks.py $@
