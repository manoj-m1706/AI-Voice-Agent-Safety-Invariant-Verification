PYTHON ?= python

.PHONY: run test benchmark serve

run:
	@if command -v uv >/dev/null 2>&1; then \
		uv run --frozen python scripts/run_demo.py; \
	else \
		$(PYTHON) scripts/run_demo.py; \
	fi

test:
	@if command -v uv >/dev/null 2>&1; then \
		uv run --frozen pytest tests/unit tests/integration tests/adversarial tests/performance; \
	else \
		$(PYTHON) -m pytest tests/unit tests/integration tests/adversarial tests/performance; \
	fi

benchmark:
	$(PYTHON) -u scripts/benchmark.py

serve:
	DATABASE_BACKEND=sqlite SQLITE_PATH=./data/voiceguard.db PYTHONPATH=src $(PYTHON) -m uvicorn voiceguard.main:app --host 127.0.0.1 --port 8000
