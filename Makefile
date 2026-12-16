# Test runner for sqlfluff-plugin-semantic.
#
#   make help                 list the targets
#   make test                 every test (database tests skip if the engine is down)
#   make unit                 only the tests that need no database
#   make mysql                only the MySQL tests
#   make postgres             only the PostgreSQL tests
#   make rule RULE=l001       the tests of one rule, for every engine
#
# Tests live in tests/unit (no database), tests/mysql and tests/postgres.
# Rule tests are named test_<rule>_*.py, e.g. tests/mysql/test_l001_tables.py.
#
# After each run, every test is listed with its result, failures first
# (make test SHOW=10 to list only the first 10, SHOW=0 to hide the list).

PYTHON ?= .venv/bin/python
SHOW   ?= all
PYTEST  = $(PYTHON) -m pytest --show-results=$(SHOW)
ARGS   ?= -q
.PHONY: help install test unit mysql postgres rule
help:
	@grep -E '^#   make' Makefile | sed 's/^#   //'
install:
	$(PYTHON) -m pip install -r requirements.txt
test:
	$(PYTEST) $(ARGS) tests
unit:
	$(PYTEST) $(ARGS) tests/unit
mysql:
	$(if $(wildcard tests/mysql),$(PYTEST) $(ARGS) tests/mysql,@echo "No MySQL tests yet (tests/mysql).")
postgres:
	$(if $(wildcard tests/postgres),$(PYTEST) $(ARGS) tests/postgres,@echo "No PostgreSQL tests yet (tests/postgres).")
rule:
ifndef RULE
	$(error Usage: make rule RULE=l001)
endif
	$(if $(wildcard tests/*/test_$(RULE)_*.py),$(PYTEST) $(ARGS) $(wildcard tests/*/test_$(RULE)_*.py),@echo "No tests for rule '$(RULE)' yet.")