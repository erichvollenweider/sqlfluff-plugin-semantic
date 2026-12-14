"""Unit tests for the type system (no database required)."""
import pytest

from sqlfluff_plugin_semantic.type_system import (
    BOOLEAN,
    NUMERIC,
    STRING,
    TEMPORAL,
    type_family,
)

@pytest.mark.parametrize(
    "sql_type, family",
    [
        # Names as each engine reports them.
        ("INT", NUMERIC),
        ("INTEGER", NUMERIC),
        ("VARCHAR", STRING),
        ("CHARACTER VARYING", STRING),
        ("DATETIME", TEMPORAL),
        ("TIMESTAMP WITHOUT TIME ZONE", TEMPORAL),
        ("BOOLEAN", BOOLEAN),
        # MySQL YEAR is compared as a number.
        ("YEAR", NUMERIC),
    ],
)
def test_known_types(sql_type, family):
    assert type_family(sql_type) == family

@pytest.mark.parametrize(
    "sql_type, family",
    [
        # Case does not matter.
        ("int", NUMERIC),
        ("character varying", STRING),
        # Length / precision is dropped.
        ("VARCHAR(50)", STRING),
        ("DECIMAL(10,2)", NUMERIC),
        # Numeric modifiers are dropped.
        ("int unsigned", NUMERIC),
        ("DECIMAL(10,2) UNSIGNED ZEROFILL", NUMERIC),
        # Extra spaces are collapsed.
        ("timestamp   with  time zone", TEMPORAL),
    ],
)
def test_normalization(sql_type, family):
    assert type_family(sql_type) == family

@pytest.mark.parametrize("sql_type", ["JSON", "BLOB", "GEOMETRY", "", None])
def test_unknown_types_have_no_family(sql_type):
    # Unknown means compatible: later checks never report these types.
    assert type_family(sql_type) is None
