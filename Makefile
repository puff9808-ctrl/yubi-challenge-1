.PHONY: run test benchmark

run:
	python -m compileall -q src
	python -c "import runpy, sys; sys.path.insert(0, 'src'); sys.argv = ['yubi-bond', 'data/sample_bonds.json']; runpy.run_module('yubi_bond.cli', run_name='__main__')"

test:
	python -m unittest discover -s tests -v

benchmark:
	python benchmarks/run_benchmark.py --count 100000
