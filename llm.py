"""LLM adapter for structured PostgreSQL query generation."""

import json
import logging
import re
from typing import Any

try:
    from groq import Groq
except ImportError:  # The UI can still start and report a clear setup error.
    Groq = None

from config import GROQ_API_KEY, LLM_MODEL
from contracts import SQLGeneration

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """Raised when a structured query cannot be generated."""


SYSTEM_PROMPT = """
You are a careful PostgreSQL Text-to-SQL planner.

Return JSON only, with this exact shape:
{"sql":"SELECT ...", "explanation":"...", "confidence":0.0}

Rules:
1. Generate exactly one PostgreSQL SELECT statement, optionally beginning with WITH.
2. Never generate INSERT, UPDATE, DELETE, MERGE, DROP, ALTER, TRUNCATE, CREATE,
   COPY, transaction control, SELECT INTO, or locking clauses.
3. Use only tables, columns, and relationships present in the supplied schema.
4. Qualify columns when a join makes ambiguity possible.
5. Do not invent data, tables, columns, or relationships.
6. If a previous query failed, fix the specific database error rather than repeating
   the same query. Keep the query focused on the user's question.
""".strip()


def _client():
    if Groq is None:
        raise LLMError("Groq is not installed. Run: pip install -r requirements.txt")
    if not GROQ_API_KEY:
        raise LLMError("GROQ_API_KEY is not configured.")
    return Groq(api_key=GROQ_API_KEY)


def call_llm(prompt: str, system_prompt: str | None = None) -> str:
    """Call Groq with deterministic generation settings."""
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    try:
        response = _client().chat.completions.create(
            model=LLM_MODEL,
            messages=messages,
            temperature=0,
            response_format={"type": "json_object"},
        )
        return response.choices[0].message.content or ""
    except Exception as exc:
        logger.exception("LLM request failed")
        raise LLMError(f"AI service unavailable: {exc}") from exc


def _schema_text(schema: dict[str, Any]) -> str:
    tables = schema.get("tables", {})
    relationships = schema.get("relationships", {})
    lines = ["DATABASE SCHEMA (current PostgreSQL schema):"]
    for table, columns in tables.items():
        rendered_columns = ", ".join(
            f"{column['name']} ({column.get('type', 'unknown')})"
            for column in columns
        )
        lines.append(f"- {table}: {rendered_columns}")
    lines.append("RELATIONSHIPS:")
    for table, targets in relationships.items():
        for target, links in targets.items():
            for link in links if isinstance(links, list) else [links]:
                lines.append(
                    f"- {table}.{link['column']} = "
                    f"{target}.{link['referenced_column']}"
                )
    return "\n".join(lines)


def _json_payload(raw: str) -> dict[str, Any]:
    """Accept strict JSON and common fenced-JSON model responses."""
    text = (raw or "").strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S | re.I)
    if fenced:
        text = fenced.group(1)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise LLMError("The model did not return a JSON object.")
        try:
            payload = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise LLMError(f"The model returned malformed JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise LLMError("The model response must be a JSON object.")
    if "sql" not in payload and "query" in payload:
        payload["sql"] = payload.pop("query")
    return payload


def generate_sql(
    question: str,
    schema: dict[str, Any],
    *,
    failed_query: str | None = None,
    database_error: str | None = None,
) -> SQLGeneration:
    """Generate or repair one structured SQL query using live schema context."""
    repair_context = ""
    if failed_query or database_error:
        repair_context = (
            "\nREPAIR CONTEXT:\n"
            f"Previous failed query:\n{failed_query or '(none)'}\n"
            f"PostgreSQL error:\n{database_error or '(none)'}\n"
            "Return a corrected query and do not repeat the failure."
        )
    prompt = (
        f"{_schema_text(schema)}\n\n"
        f"USER QUESTION:\n{question}\n"
        f"{repair_context}\n"
        "Return only the required JSON object."
    )
    payload = _json_payload(call_llm(prompt, SYSTEM_PROMPT))
    try:
        return SQLGeneration.model_validate(payload)
    except Exception as exc:
        raise LLMError(f"The model response did not match the SQL contract: {exc}") from exc

