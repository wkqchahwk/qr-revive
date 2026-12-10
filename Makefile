.PHONY: install dev test lint format bench ecc ablation plots summary figures demo clean

install:
	python -m pip install -e .

dev:
	python -m pip install -e ".[dev]"

test:
	python -m pytest -q

lint:
	ruff check .
	ruff format --check .

format:
	ruff check --fix .
	ruff format .

bench:
	python -m benchmarks.run --per-payload 1 --max-seconds 8 \
		--levels "2.4:0.25,2.4:0.4,2.4:0.55,2.0:0.25,2.0:0.4,2.0:0.55,1.7:0.25,1.7:0.4,1.7:0.55,1.5:0.25,1.5:0.4,1.5:0.55"

ecc:
	python -m benchmarks.ecc_sweep --levels "2.0:0.5,1.7:0.5"

ablation:
	python -m benchmarks.ablation --levels "2.4:0.4,2.0:0.5,1.7:0.5"

plots:
	python scripts/plot_benchmarks.py

summary:
	python scripts/summarize_benchmarks.py

figures:
	python scripts/figure_pipeline.py

demo:
	python scripts/demo.py

clean:
	rm -rf build dist benchmarks/out .pytest_cache .ruff_cache
