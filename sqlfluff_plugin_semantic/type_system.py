"""SQL type families for semantic type checking.

Many concrete types behave the same way when they are compared, so each one
is mapped to a *family* (NUMERIC, STRING, TEMPORAL or BOOLEAN). Later checks
only compare families, never concrete types.

Design principle: **unknown means compatible**. Any type we cannot classify
(``JSON``, ``BLOB``, spatial types...) maps to no family, and a later check
will never report an error for it, to avoid false positives.
"""

import re
from typing import Optional

# Semantic families.
NUMERIC = "NUMERIC"
STRING = "STRING"
TEMPORAL = "TEMPORAL"
BOOLEAN = "BOOLEAN"

NUMERIC_TYPES = frozenset({
    "INT", "INTEGER", "TINYINT", "SMALLINT", "MEDIUMINT", "BIGINT",
    "DECIMAL", "DEC", "NUMERIC", "FIXED", "FLOAT", "DOUBLE", "DOUBLE PRECISION", "REAL",
    "SERIAL", "BIGSERIAL", "SMALLSERIAL", "MONEY",
    # PostgreSQL aliases.
    "INT2", "INT4", "INT8", "FLOAT4", "FLOAT8",
    # MySQL YEAR behaves as a small integer (``WHERE anio = 2024`` is valid).
    "YEAR",
})

STRING_TYPES = frozenset({
    "CHAR", "VARCHAR", "TINYTEXT", "TEXT", "MEDIUMTEXT", "LONGTEXT",
    "ENUM", "SET",
    # PostgreSQL names as reported by information_schema.columns.data_type.
    "CHARACTER VARYING", "CHARACTER", "BPCHAR", "CITEXT", "NAME",
})

TEMPORAL_TYPES = frozenset({
    "DATE", "DATETIME", "TIMESTAMP", "TIME",
    # PostgreSQL names as reported by information_schema.columns.data_type.
    "TIMESTAMP WITHOUT TIME ZONE", "TIMESTAMP WITH TIME ZONE",
    "TIME WITHOUT TIME ZONE", "TIME WITH TIME ZONE",
    "TIMESTAMPTZ", "TIMETZ", "INTERVAL",
})

BOOLEAN_TYPES = frozenset({"BOOL", "BOOLEAN", "BIT"})


def type_family(sql_type: Optional[str]) -> Optional[str]:
    """Map a SQL data type (e.g. 'VARCHAR', 'int unsigned') to its family.

    The name is normalized first: it is upper-cased, and the length /
    precision and the numeric modifiers are dropped, so
    ``'decimal(10,2) unsigned'`` is looked up as ``'DECIMAL'``.

    Returns:
        One of NUMERIC / STRING / TEMPORAL / BOOLEAN, or None if unknown.
    """
    if not sql_type:
        return None
    # Drop length/precision and modifiers: 'DECIMAL(10,2) UNSIGNED' -> 'DECIMAL'.
    normalized = re.sub(r"\(.*?\)", "", sql_type.upper())
    normalized = re.sub(r"\b(UNSIGNED|SIGNED|ZEROFILL)\b", "", normalized)
    normalized = " ".join(normalized.split())
    for family, types in (
        (NUMERIC, NUMERIC_TYPES),
        (STRING, STRING_TYPES),
        (TEMPORAL, TEMPORAL_TYPES),
        (BOOLEAN, BOOLEAN_TYPES),
    ):
        if normalized in types:
            return family
    return None
