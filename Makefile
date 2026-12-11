# Only targets that really work are defined here. Add a target only when it works.
.PHONY: docs docs-check test-tools hooks lint cluster-up cluster-down smoke

RUFF = ruff

docs:
	python3 tools/docs.py --write

docs-check:
	python3 tools/docs.py --check

test-tools:
	python3 -m unittest discover -s tools -p "test_*.py" -v

hooks:
	git config core.hooksPath .githooks
	@echo "pre-commit hook enabled (runs tools/docs.py --write on every commit)"

lint:
	$(RUFF) check .

cluster-up:
	deploy/k3s/cluster-up.sh

cluster-down:
	deploy/k3s/cluster-down.sh

smoke:
	deploy/k3s/smoke.sh
