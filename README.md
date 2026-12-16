# sqlfluff-plugin-semantic

SQLFluff plugin for the static semantic analysis of SQL embedded in triggers, stored
procedures and views. Unlike SQLFluff's syntactic rules, it connects to a live database
and validates the code against the real metadata (tables, columns, types, routines).

Every engine (MySQL and PostgreSQL) lives in `main`. The shared modules receive the
differences of each engine through optional parameters or engine-specific functions, and
each engine's validator lives in `src/db_validators/`.

```
sqlfluff-plugin-semantic/
├── src/                             # Package code, imported as sqlfluff_plugin_semantic
|   ├── db_validators/
|   |   ├── __init__.py              # get_validator(): shared connection + cache per dialect
|   |   └── base_validator.py        # Abstract contract (BaseDBValidator, StoredObject)
|   ├── __init__.py                  # SQLFluff plugin hook (get_rules)
|   └── type_system.py               # Type families and compatibility rules
├── tests/
|   └── unit/                        # Tests that need no database
├── scripts/
|   ├── generate_tree.py             # Renders the SQLFluff AST of test.sql with Graphviz
|   └── test.sql
├── .env.example                     # Template for local credentials (copy to .env)
├── Makefile                         # Test runner (make help)
├── pyproject.toml
└── requirements.txt
```

The code lives directly in `src/`, but `pyproject.toml` maps it to the package name
`sqlfluff_plugin_semantic` (`[tool.setuptools.package-dir]`), so imports use
`sqlfluff_plugin_semantic...`. A new subpackage of `src/` must also be added to
`[tool.setuptools] packages`.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # then fill in your local credentials
```

`.env` is looked up from the directory where `sqlfluff` is executed (and its parents).

## Inspecting the AST

`scripts/generate_tree.py` parses `scripts/test.sql` with the MySQL dialect and writes
`scripts/ast_output.png`, to
see the real node hierarchy before writing a rule (requires `pip install graphviz` and the
Graphviz binaries).

## Implementing a new engine

Subclass `BaseDBValidator` and implement only `connect`, `disconnect`, `is_connected`,
`_fetch_table_columns(table) -> {column: DATA_TYPE}` and the stored object hooks
`_fetch_views`, `_fetch_routines`, `_fetch_triggers` (each returns a list of
`StoredObject(kind, name, definition)` with the full `CREATE ...` statement). Caching,
`table_exists`, `get_column_type`, `get_table_columns` and `get_stored_objects` are
inherited. Then register the factory in `src/db_validators/__init__.py` (`_FACTORIES`) and the
engine's rules in `get_rules()` (`src/__init__.py`).
