"""Unit tests for the PostgreSQL type rules (no database required)."""

import pytest

from sqlfluff_plugin_semantic.type_system import (
    BOOLEAN,
    BOOLEAN_LITERAL,
    NUMERIC,
    NUMERIC_LITERAL,
    STRING,
    TEMPORAL,
    TEMPORAL_LITERAL,
    UNKNOWN,
    OperandType,
    postgres_accepts_numeric_aggregate,
    postgres_assignment_error,
    postgres_comparison_error,
    postgres_variable_assignment_error,
    type_family,
)


def col(sql_type):
    return OperandType.from_column(sql_type)


def lit(raw):
    return OperandType.string_literal(raw)


@pytest.mark.parametrize(
    "sql_type, family",
    [
        # Names as information_schema.columns.data_type reports them.
        ("INTEGER", NUMERIC),
        ("numeric(10,2)", NUMERIC),
        ("DOUBLE PRECISION", NUMERIC),
        ("CHARACTER VARYING", STRING),
        ("character varying(20)", STRING),
        ("TIMESTAMP WITHOUT TIME ZONE", TEMPORAL),
        ("BOOLEAN", BOOLEAN),
        ("JSON", None),
        # Enums and other user types.
        ("USER-DEFINED", None),
    ],
)
def test_type_family(sql_type, family):
    assert type_family(sql_type) == family


@pytest.mark.parametrize("raw", ["E'3'", "$$3$$", "B'101'"])
def test_non_plain_string_literals_are_unknown(raw):
    # They may need decoding (escapes, bit strings): never reported.
    assert lit(raw) is UNKNOWN


@pytest.mark.parametrize(
    "left, right",
    [
        # Same family.
        (col("INTEGER"), col("BIGINT")),
        (col("CHARACTER VARYING"), col("TEXT")),
        (col("INTEGER"), NUMERIC_LITERAL),
        (col("BOOLEAN"), BOOLEAN_LITERAL),
        (col("DATE"), TEMPORAL_LITERAL),
        # Untyped string literals are converted to the other side's type.
        (col("INTEGER"), lit("'3'")),
        (lit("'3'"), col("INTEGER")),
        (col("NUMERIC"), lit("'-1.5'")),
        (col("REAL"), lit("'NaN'")),
        (col("BOOLEAN"), lit("'true'")),
        (col("BOOLEAN"), lit("'off'")),
        (col("BOOLEAN"), lit("'1'")),
        (col("DATE"), lit("'2024-01-01'")),
        (col("DATE"), lit("'January 8 1999'")),
        (col("DATE"), lit("'today'")),
        (col("TIMESTAMP WITHOUT TIME ZONE"), lit("'2024-01-01 10:20:30'")),
        (col("TIME WITHOUT TIME ZONE"), lit("'10:20'")),
        # Types with their own operators are never reported.
        (col("INTERVAL"), lit("'1 day'")),
        (col("MONEY"), lit("'$12'")),
        (col("BIT"), lit("'101'")),
        # Unknown means compatible.
        (col("JSON"), col("CHARACTER VARYING")),
        (col("INTEGER"), lit("E'3'")),
        (col("INTEGER"), lit("$$3$$")),
    ],
)
def test_compatible_comparison(left, right):
    assert postgres_comparison_error(left, right) is None


@pytest.mark.parametrize(
    "left, right",
    [
        (col("INTEGER"), lit("'texto'")),
        (lit("'texto'"), col("INTEGER")),
        (col("BOOLEAN"), lit("'quizas'")),
        (col("DATE"), lit("'hola'")),
        (col("INTEGER"), col("CHARACTER VARYING")),
        (col("CHARACTER VARYING"), NUMERIC_LITERAL),
        (col("DATE"), col("INTEGER")),
        # Unlike MySQL, numbers are neither booleans nor compact dates.
        (col("BOOLEAN"), NUMERIC_LITERAL),
        (col("INTEGER"), BOOLEAN_LITERAL),
        (col("DATE"), NUMERIC_LITERAL),
    ],
)
def test_incompatible_comparison(left, right):
    assert postgres_comparison_error(left, right) is not None


def test_comparison_error_messages():
    assert postgres_comparison_error(col("BOOLEAN"), NUMERIC_LITERAL) == (
        "BOOLEAN vs numeric literal"
    )
    assert postgres_comparison_error(col("BOOLEAN"), lit("'quizas'")) == (
        "string literal 'quizas' is not a valid boolean for BOOLEAN"
    )
    assert postgres_comparison_error(col("DATE"), lit("'hola'")) == (
        "string literal 'hola' is not a valid date/time for DATE"
    )


@pytest.mark.parametrize(
    "target, value",
    [
        (col("INTEGER"), NUMERIC_LITERAL),
        (col("INTEGER"), lit("'25'")),
        (col("BOOLEAN"), lit("'yes'")),
        (col("DATE"), lit("'2024-01-31'")),
        # Any value can be stored in a string column (assignment cast).
        (col("CHARACTER VARYING"), NUMERIC_LITERAL),
        (col("TEXT"), col("INTEGER")),
        (col("TEXT"), col("DATE")),
        (col("INTERVAL"), lit("'1 day'")),
        (col("JSON"), NUMERIC_LITERAL),
    ],
)
def test_valid_assignment(target, value):
    assert postgres_assignment_error(target, value) is None


@pytest.mark.parametrize(
    "target, value",
    [
        (col("INTEGER"), lit("'veinte'")),
        (col("BOOLEAN"), lit("'quizas'")),
        (col("DATE"), lit("'mañana'")),
        # The other families need an explicit cast.
        (col("INTEGER"), col("TEXT")),
        (col("BOOLEAN"), NUMERIC_LITERAL),
        (col("DATE"), NUMERIC_LITERAL),
        (col("DATE"), col("TEXT")),
    ],
)
def test_invalid_assignment(target, value):
    assert postgres_assignment_error(target, value) is not None


@pytest.mark.parametrize(
    "target, value",
    [
        # PL/pgSQL converts through the text form: b BOOLEAN := 1 is valid.
        (col("BOOLEAN"), NUMERIC_LITERAL),
        (col("INTEGER"), col("TEXT")),
        (col("DATE"), NUMERIC_LITERAL),
        (col("INTEGER"), lit("'25'")),
        (col("TEXT"), lit("'cualquier cosa'")),
        (col("INTERVAL"), lit("'hola'")),
    ],
)
def test_valid_variable_assignment(target, value):
    assert postgres_variable_assignment_error(target, value) is None


@pytest.mark.parametrize(
    "target, value",
    [
        (col("INTEGER"), lit("'veinte'")),
        (col("BOOLEAN"), lit("'quizas'")),
        (col("DATE"), lit("'mañana'")),
    ],
)
def test_invalid_variable_assignment(target, value):
    # Only a string literal can be known to fail.
    assert postgres_variable_assignment_error(target, value) is not None


@pytest.mark.parametrize(
    "sql_type, accepted",
    [
        ("INTEGER", True),
        ("NUMERIC", True),
        ("INTERVAL", True),
        ("MONEY", True),
        ("JSON", True),
        (None, True),
        # Unlike MySQL, booleans are not numbers.
        ("BOOLEAN", False),
        ("TEXT", False),
        ("DATE", False),
    ],
)
def test_numeric_aggregate_argument(sql_type, accepted):
    assert postgres_accepts_numeric_aggregate(sql_type) is accepted
