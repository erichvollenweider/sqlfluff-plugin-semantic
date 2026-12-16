"""SQL type families and compatibility rules for semantic type checking.

Many concrete types behave the same way when they are compared, so each one
is mapped to a *family* (NUMERIC, STRING, TEMPORAL or BOOLEAN). The
compatibility rules only compare families, never concrete types.

This module knows nothing about SQLFluff or the database: it only reasons
about type names (as returned by the validators' ``get_column_type``) and
literal values.

Design principle: **unknown means compatible**. Any type we cannot classify
(``JSON``, ``BLOB``, spatial types, expressions we cannot infer...) maps to no
family and never produces an error, to avoid false positives.
"""

import re
from dataclasses import dataclass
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

# Aggregate functions that strictly require a numeric argument.
NUMERIC_AGGREGATE_FUNCTIONS = frozenset({
    "SUM", "AVG", "STDDEV", "STDDEV_POP", "STDDEV_SAMP", "STD",
    "VARIANCE", "VAR_POP", "VAR_SAMP",
})

# Types the shared families classify after MySQL's semantics, but which have
# their own operators in PostgreSQL: never reported, as unknown types.
_POSTGRES_UNCLASSIFIED_TYPES = frozenset({"BIT", "INTERVAL", "MONEY"})
_POSTGRES_NUMBER_RE = re.compile(
    r"^\s*[+-]?((\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?|nan|inf|infinity)\s*$", re.IGNORECASE
)
# Any unique prefix of true / false / yes / no / on / off is a valid boolean.
_POSTGRES_BOOLEAN_RE = re.compile(
    r"^\s*(t|tr|tru|true|f|fa|fal|fals|false|y|ye|yes|n|no|on|of|off|1|0)\s*$", re.IGNORECASE
)
_POSTGRES_SPECIAL_TEMPORALS = frozenset({
    "now", "today", "tomorrow", "yesterday", "epoch", "infinity", "-infinity", "allballs",
})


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


@dataclass(frozen=True)
class OperandType:
    """The inferred type of one side of a comparison or assignment.

    Attributes:
        family: Semantic family, or None if unknown.
        label: Human-readable type for error messages (e.g. 'INT', 'string literal').
        literal: Unquoted content of a string literal, None otherwise.
    """

    family: Optional[str]
    label: str
    literal: Optional[str] = None

    @classmethod
    def from_column(cls, sql_type: Optional[str]) -> "OperandType":
        return cls(family=type_family(sql_type), label=sql_type or "unknown")

    @classmethod
    def string_literal(cls, raw: str) -> "OperandType":
        # Other forms (E'...', $$...$$, B'...') may need decoding: left unknown.
        if len(raw) < 2 or raw[0] != raw[-1] or raw[0] not in "'\"":
            return UNKNOWN
        # Strip the surrounding quotes: 'abc' / "abc".
        return cls(family=STRING, label="string literal", literal=raw[1:-1])

    @property
    def is_string_literal(self) -> bool:
        return self.literal is not None


UNKNOWN = OperandType(family=None, label="unknown")
NUMERIC_LITERAL = OperandType(family=NUMERIC, label="numeric literal")
BOOLEAN_LITERAL = OperandType(family=BOOLEAN, label="boolean literal")
TEMPORAL_LITERAL = OperandType(family=TEMPORAL, label="temporal literal")


def postgres_accepts_numeric_aggregate(sql_type: Optional[str]) -> bool:
    """True if SUM, AVG, ... can receive a column of this type in PostgreSQL.

    Unknown types can; booleans cannot, since they are not numbers.
    """
    return sql_type in _POSTGRES_UNCLASSIFIED_TYPES or type_family(sql_type) in (None, NUMERIC)


def postgres_comparison_error(left: OperandType, right: OperandType) -> Optional[str]:
    """Explain why ``left <op> right`` is a type mismatch in PostgreSQL, or None if valid.

    PostgreSQL only converts untyped string literals implicitly, so comparing
    values of different families (``boolean = integer``, ``date > integer``)
    is an error.
    """
    if left.label in _POSTGRES_UNCLASSIFIED_TYPES or right.label in _POSTGRES_UNCLASSIFIED_TYPES:
        return None
    if left.family is None or right.family is None or left.family == right.family:
        return None

    # Normalize so that a string literal (if any) is on the right.
    if left.is_string_literal and not right.is_string_literal:
        left, right = right, left

    if right.is_string_literal:
        return _postgres_string_literal_error(left, right)

    return f"{left.label} vs {right.label}"


def postgres_assignment_error(target: OperandType, value: OperandType) -> Optional[str]:
    """Explain why storing ``value`` into a PostgreSQL column of type ``target`` fails.

    Used for ``INSERT ... VALUES`` / ``INSERT ... SELECT`` and ``UPDATE ... SET``.

    Any value can be stored in a string column (assignment cast), but the
    other families need an explicit cast.
    """
    if target.label in _POSTGRES_UNCLASSIFIED_TYPES or value.label in _POSTGRES_UNCLASSIFIED_TYPES:
        return None
    if target.family is None or value.family is None or target.family == value.family:
        return None
    if target.family == STRING:
        return None
    if value.is_string_literal:
        return _postgres_string_literal_error(target, value)
    return f"{value.label} into {target.label}"


def postgres_variable_assignment_error(target: OperandType, value: OperandType) -> Optional[str]:
    """Explain why assigning ``value`` to a PL/pgSQL variable certainly fails.

    PL/pgSQL converts values through their text form (``b BOOLEAN := 1`` is
    valid), so only a string literal can be known to be invalid.
    """
    if target.label in _POSTGRES_UNCLASSIFIED_TYPES or target.family in (None, STRING):
        return None
    if value.is_string_literal:
        return _postgres_string_literal_error(target, value)
    return None


def _postgres_string_literal_error(target: OperandType, literal: OperandType) -> Optional[str]:
    """Check a string literal against a NUMERIC / BOOLEAN / TEMPORAL target."""
    value = literal.literal
    if target.family == NUMERIC and not _POSTGRES_NUMBER_RE.match(value):
        return f"string literal '{value}' is not a valid number for {target.label}"
    if target.family == BOOLEAN and not _POSTGRES_BOOLEAN_RE.match(value):
        return f"string literal '{value}' is not a valid boolean for {target.label}"
    if target.family == TEMPORAL:
        # PostgreSQL accepts too many input formats ('January 8 1999',
        # '1/8/1999', ...) to enumerate: any text with a digit is accepted.
        stripped = value.strip()
        if stripped.lower() not in _POSTGRES_SPECIAL_TEMPORALS and not any(
            char.isdigit() for char in stripped
        ):
            return f"string literal '{value}' is not a valid date/time for {target.label}"
    return None

