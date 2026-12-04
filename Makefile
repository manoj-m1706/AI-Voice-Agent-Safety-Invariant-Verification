PYTHON ?= python

.PHONY: run test benchmark serve

run:
	$(PYTHON) scripts/run_demo.py

test:
	$(PYTHON) -m pytest tests/unit tests/integration tests/adversarial tests/performance

benchmark:
	$(PYTHON) -u scripts/benchmark.py

serve:
	DATABASE_BACKEND=sqlite SQLITE_PATH=./data/voiceguard.db PYTHONPATH=src $(PYTHON) -m uvicorn voiceguard.main:app --host 127.0.0.1 --port 8000
