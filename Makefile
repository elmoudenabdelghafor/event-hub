PYTHON ?= python
.PHONY: up down smoke
up down smoke:
	$(PYTHON) scripts/local.py $@

.PHONY: lint test integration test-report
lint test integration test-report:
	$(PYTHON) scripts/checks.py $@
