"""Read-only SQL validation used before every database execution."""

import re


class SQLValidationError(ValueError):
    """Raised when generated SQL is not a single safe read-only statement."""


_BLOCKED_KEYWORDS = re.compile(
    r"\b(?:INSERT|UPDATE|DELETE|UPSERT|MERGE|DROP|ALTER|TRUNCATE|CREATE|"
    r"GRANT|REVOKE|COMMENT|VACUUM|ANALYZE|CALL|DO|COPY|SET|RESET|"
    r"BEGIN|COMMIT|ROLLBACK|SAVEPOINT|RELEASE)\b",
    re.IGNORECASE,
)
_LOCKING_CLAUSE = re.compile(
    r"\bFOR\s+(?:UPDATE|NO\s+KEY\s+UPDATE|SHARE|KEY\s+SHARE)\b",
    re.IGNORECASE,
)


def _mask_literals_and_comments(sql: str) -> str:
    """Replace strings/comments with spaces so keyword checks ignore their text."""
    result = list(sql)
    i = 0
    quote = None
    while i < len(sql):
        char = sql[i]
        if quote:
            result[i] = " "
            if char == quote:
                # SQL escapes a quote by doubling it.
                if i + 1 < len(sql) and sql[i + 1] == quote:
                    result[i + 1] = " "
                    i += 1
                else:
                    quote = None
            i += 1
            continue
        if char in {"'", '"', "`"}:
            quote = char
            result[i] = " "
            i += 1
            continue
        if char == "-" and i + 1 < len(sql) and sql[i + 1] == "-":
            result[i] = result[i + 1] = " "
            i += 2
            while i < len(sql) and sql[i] not in "\r\n":
                result[i] = " "
                i += 1
            continue
        if char == "/" and i + 1 < len(sql) and sql[i + 1] == "*":
            result[i] = result[i + 1] = " "
            i += 2
            while i + 1 < len(sql) and not (sql[i] == "*" and sql[i + 1] == "/"):
                result[i] = " "
                i += 1
            if i + 1 < len(sql):
                result[i] = result[i + 1] = " "
                i += 2
            continue
        i += 1
    return "".join(result)


def validate_read_only(sql: str) -> str:
    """Validate and return SQL suitable for execution.

    The optional sqlglot check gives stronger PostgreSQL parsing when installed;
    the lexical checks remain in place as a defense-in-depth fallback.
    """
    if not isinstance(sql, str) or not sql.strip():
        raise SQLValidationError("The model returned an empty SQL statement.")

    masked = _mask_literals_and_comments(sql)
    semicolons = [index for index, char in enumerate(masked) if char == ";"]
    if len(semicolons) > 1 or (semicolons and masked[semicolons[0] + 1 :].strip()):
        raise SQLValidationError("Only one SQL statement is allowed.")

    if _BLOCKED_KEYWORDS.search(masked):
        raise SQLValidationError("Only read-only SELECT queries are allowed.")
    if _LOCKING_CLAUSE.search(masked) or re.search(r"\bSELECT\s+INTO\b", masked, re.I):
        raise SQLValidationError("Locking clauses and SELECT INTO are not allowed.")

    first = re.match(r"\s*([A-Z]+)", masked, re.IGNORECASE)
    if not first or first.group(1).upper() not in {"SELECT", "WITH"}:
        raise SQLValidationError("The query must be a SELECT or a read-only WITH query.")
    if first.group(1).upper() == "WITH" and not re.search(r"\bSELECT\b", masked, re.I):
        raise SQLValidationError("A WITH query must contain a SELECT statement.")

    # Prefer the parser when present.  It catches malformed SQL before the DB
    # driver sees it while still allowing PostgreSQL-specific syntax.
    try:
        import sqlglot
        from sqlglot import expressions as exp

        statements = sqlglot.parse(sql, read="postgres")
        if len(statements) != 1 or not isinstance(statements[0], exp.Select):
            raise SQLValidationError("Only one read-only SELECT statement is allowed.")
    except ImportError:
        pass
    except SQLValidationError:
        raise
    except Exception as exc:
        raise SQLValidationError(f"Invalid PostgreSQL SQL: {exc}") from exc

    return sql.strip().rstrip(";").strip()

