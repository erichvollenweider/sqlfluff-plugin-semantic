"""Unit tests for the MySQL type rules (no database required)."""
import pytest

from sqlfluff_plugin_semantic.type_system import (
    BOOLEAN_LITERAL,
    NUMERIC_LITERAL,
    TEMPORAL_LITERAL,
    UNKNOWN,
    OperandType,
    mysql_accepts_numeric_aggregate,
    mysql_assignment_error,
    mysql_comparison_error,
    mysql_is_numeric_string,
    mysql_is_temporal_string,
)


def col(sql_type):
    return OperandType.from_column(sql_type)


def lit(raw):
    return OperandType.string_literal(raw)


@pytest.mark.parametrize("value", ["3", "-1.5", "+2", ".5", "1e3", " 42 "])
def test_numeric_strings(value):
    assert mysql_is_numeric_string(value)


@pytest.mark.parametrize("value", ["texto", "3a", "", "1.2.3"])
def test_non_numeric_strings(value):
    assert not mysql_is_numeric_string(value)


@pytest.mark.parametrize(
    "value",
    ["2024-01-31", "2024-01-31 10:20", "2024-01-31T10:20:30.123", "10:20", "838:59:59",
     "20240131", "20240131102030"],
)
def test_temporal_strings(value):
    assert mysql_is_temporal_string(value)


@pytest.mark.parametrize("value", ["hola", "mañana", "2024/01/31", "2024"])
def test_non_temporal_strings(value):
    assert not mysql_is_temporal_string(value)


@pytest.mark.parametrize(
    "left, right",
    [
        # Same family.
        (col("INT"), col("BIGINT")),
        (col("VARCHAR"), col("TEXT")),
        (col("INT"), NUMERIC_LITERAL),
        (col("DATE"), TEMPORAL_LITERAL),
        # Numbers and booleans are the same thing in MySQL.
        (col("TINYINT"), BOOLEAN_LITERAL),
        # String literals the engine can convert.
        (col("INT"), lit("'3'")),
        (lit("'3'"), col("INT")),
        (col("DECIMAL"), lit("'-1.5'")),
        (col("DATETIME"), lit("'2024-01-01'")),
        (col("TIMESTAMP"), lit("'2024-01-01 10:20:30'")),
        (col("TIME"), lit("'10:20'")),
        # Numbers as compact dates (fecha > 20240131).
        (col("DATE"), NUMERIC_LITERAL),
        # Unknown means compatible.
        (col("JSON"), col("VARCHAR")),
        (UNKNOWN, col("INT")),
    ],
)
def test_compatible_comparison(left, right):
    assert mysql_comparison_error(left, right) is None


@pytest.mark.parametrize(
    "left, right",
    [
        (col("INT"), lit("'texto'")),
        (lit("'texto'"), col("INT")),
        (col("INT"), col("VARCHAR")),
        (col("VARCHAR"), NUMERIC_LITERAL),
        (col("DATE"), lit("'hola'")),
        (col("DATE"), col("INT")),
    ],
)
def test_incompatible_comparison(left, right):
    assert mysql_comparison_error(left, right) is not None


def test_comparison_error_messages():
    assert mysql_comparison_error(col("INT"), col("VARCHAR")) == "INT vs VARCHAR"
    assert mysql_comparison_error(lit("'texto'"), col("INT")) == (
        "string literal 'texto' is not a valid number for INT"
    )
    assert mysql_comparison_error(col("DATE"), lit("'hola'")) == (
        "string literal 'hola' is not a valid date/time for DATE"
    )


@pytest.mark.parametrize(
    "target, value",
    [
        (col("INT"), NUMERIC_LITERAL),
        (col("INT"), lit("'25'")),
        (col("TINYINT"), BOOLEAN_LITERAL),
        # Anything can be stored in a string column.
        (col("VARCHAR"), NUMERIC_LITERAL),
        (col("VARCHAR"), col("INT")),
        (col("VARCHAR"), col("DATETIME")),
        (col("DATE"), lit("'2024-01-31'")),
        # The engine converts compact dates and strings holding dates.
        (col("DATE"), NUMERIC_LITERAL),
        (col("DATE"), col("VARCHAR")),
        (col("JSON"), NUMERIC_LITERAL),
    ],
)
def test_valid_assignment(target, value):
    assert mysql_assignment_error(target, value) is None


@pytest.mark.parametrize(
    "target, value",
    [
        (col("INT"), lit("'veinte'")),
        (col("INT"), col("VARCHAR")),
        (col("DATE"), lit("'mañana'")),
        (col("DATE"), col("INT")),
        (col("INT"), TEMPORAL_LITERAL),
    ],
)
def test_invalid_assignment(target, value):
    assert mysql_assignment_error(target, value) is not None


def test_assignment_error_message():
    assert mysql_assignment_error(col("INT"), col("VARCHAR")) == "VARCHAR into INT"


@pytest.mark.parametrize(
    "sql_type, accepted",
    [
        ("INT", True),
        ("DECIMAL(10,2)", True),
        ("TINYINT", True),
        ("BOOLEAN", True),
        ("JSON", True),
        (None, True),
        ("VARCHAR", False),
        ("DATE", False),
    ],
)
def test_numeric_aggregate_argument(sql_type, accepted):
    assert mysql_accepts_numeric_aggregate(sql_type) is accepted
