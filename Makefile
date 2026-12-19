PYTHON ?= python
.PHONY: up down smoke seed identity checkout replay
up down smoke seed identity checkout replay:
	$(PYTHON) scripts/local.py $@

.PHONY: demo load outage
demo:
	$(PYTHON) scripts/demo.py
load:
	$(PYTHON) scripts/load.py
outage:
	$(PYTHON) scripts/outage.py

.PHONY: lint test integration test-report
lint test integration test-report:
	$(PYTHON) scripts/checks.py $@
