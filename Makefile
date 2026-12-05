PYTHON ?= $(shell command -v python3 2>/dev/null || command -v python)

.PHONY: run test benchmark deps

run:
	$(PYTHON) -m compileall -q src
	PYTHONPATH=src $(PYTHON) -m yubi_bond.cli data/sample_bonds.json

deps:
	$(PYTHON) -m pip install -r requirements.lock

test: deps
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests -v

benchmark:
	PYTHONPATH=src $(PYTHON) benchmarks/run_benchmark.py --count 100000
