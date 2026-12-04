"""Presentation and clarification helpers for the semantic SQL contract."""

import re

_VAGUE_REQUESTS = {
    "data", "information", "details", "everything", "show me", "help",
    "query", "report", "analytics", "dashboard",
}


def clarification_questions(query, model):
    """Return targeted questions when a request lacks enough semantic detail."""
    text = " ".join((query or "").strip().lower().split())
    entities = list((model or {}).get("entities", {}))
    if not text or len(text.split()) <= 1 or text in _VAGUE_REQUESTS:
        entity_hint = ", ".join(entities[:5]) or "the relevant business entity"
        return [
            f"Which entity should I query (for example: {entity_hint})?",
            "What fields or metric should I return?",
            "Should I return detail rows, a count, or an aggregate such as sum or average?",
        ]

    schema_words = set(entities)
    for details in (model or {}).get("entities", {}).values():
        schema_words.update(details.get("dimensions", []))
        schema_words.update(details.get("measures", []))
    def mentions_schema_word(word):
        pattern = rf"\b{re.escape(word.lower())}(?:s|es)?\b"
        return bool(re.search(pattern, text))

    if not any(mentions_schema_word(word) for word in schema_words):
        return [
            "Which entity or business subject should this query use?",
            "Which fields or metric should I return?",
        ]
    return []


def assumptions_for(intent, model):
    assumptions = []
    if not intent.get("entity"):
        assumptions.append("The central entity was inferred from the requested fields.")
    if intent.get("limit"):
        assumptions.append(f"The request's limit of {intent['limit']} rows was applied.")
    if not intent.get("order_by") and intent.get("limit"):
        assumptions.append("No ranking was requested, so the schema's natural row order is retained.")
    return assumptions or ["None"]


def explain_query(intent, sql, model):
    entities = [
        name for name in (model or {}).get("entities", {})
        if re.search(rf"\b{re.escape(name)}\b", sql, re.IGNORECASE)
    ]
    parts = []
    if entities:
        parts.append("Used " + ", ".join(entities) + ".")
    if intent.get("filters"):
        parts.append(f"Applied {len(intent['filters'])} row filter(s) with bound parameters.")
    if intent.get("dimensions"):
        parts.append("Grouped by the requested dimensions.")
    if any(":" in str(metric) for metric in intent.get("metrics", [])) or intent.get("having"):
        parts.append("Applied the requested aggregation and aggregate conditions.")
    if intent.get("order_by"):
        parts.append("Sorted using the requested order.")
    return " ".join(parts) or "Returned only schema-approved fields from the relevant entity."


def render_response(intent, sql, model):
    return {
        "intent_text": f"Answer the {intent.get('intent', 'query')} request using {intent.get('entity') or 'the relevant entity'}.",
        "assumptions": assumptions_for(intent, model),
        "sql": sql,
        "explanation": explain_query(intent, sql, model),
    }
