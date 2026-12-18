PYTHON ?= python
.PHONY: up down smoke seed identity checkout
up down smoke seed identity checkout:
	$(PYTHON) scripts/local.py $@

.PHONY: lint test integration test-report
lint test integration test-report:
	$(PYTHON) scripts/checks.py $@
