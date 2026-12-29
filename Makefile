.PHONY: test demo run docker-build docker-run clean

test:
	PYTHONPATH=src python3 -m unittest discover -s tests -v

demo:
	python3 scripts/demo.py

run:
	PYTHONPATH=src python3 -m prompt_eval_harness

docker-build:
	docker build -t prompt-eval-harness .

docker-run:
	docker run --rm prompt-eval-harness

clean:
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
