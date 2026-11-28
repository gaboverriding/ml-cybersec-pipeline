export PYTHONPATH := src
PY ?= python

.PHONY: install test lint security train gate drift-demo serve docker pipeline
install:
	$(PY) -m pip install -r requirements-dev.txt
lint:
	ruff check src tests
security:
	bandit -r src -q
	pip-audit -r requirements.txt
test:
	pytest --cov=src --cov-report=term-missing
train:
	$(PY) -m mlsec.train
gate:
	$(PY) -m mlsec.gate
drift-demo:           # simula un cambio en el trafico (incidente de drift)
	$(PY) -m mlsec.drift --simulate 0.6
serve:
	uvicorn mlsec.serve:app --reload --port 8000
docker:
	docker build -t ml-cybersec-pipeline:local .
pipeline: lint test train gate   # lo mismo que hace el CI, en local
