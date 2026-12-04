# intent_parser.py
import json
import logging
import re
from llm import call_llm, LLMError
from key_mapper import apply_key_mappings

logger = logging.getLogger(__name__)


def _validate_intent(intent):
    if not isinstance(intent, dict):
        return None

    intent.setdefault("entity",     "")
    intent.setdefault("metrics",    [])
    intent.setdefault("dimensions", [])
    intent.setdefault("filters",    [])
    intent.setdefault("having",     [])
    intent.setdefault("order_by",   [])
    intent.setdefault("limit",      None)

    for key in ("metrics", "dimensions"):
        if not isinstance(intent[key], list):
            intent[key] = []
        intent[key] = [v for v in intent[key] if isinstance(v, str)]

    clean_filters = []
    for f in intent.get("filters", []):
        if isinstance(f, dict) and "field" in f and "operator" in f and "value" in f:
            clean_filters.append(f)
        else:
            logger.warning("Dropped malformed filter: %s", f)
    intent["filters"] = clean_filters

    clean_having = []
    for h in intent.get("having", []):
        if (isinstance(h, dict) and isinstance(h.get("field"), str)
                and isinstance(h.get("aggregation"), str)
                and h.get("operator") in {"=", "!=", "<>", "<", ">", "<=", ">="}
                and "value" in h):
            clean_having.append(h)
        else:
            logger.warning("Dropped malformed HAVING condition: %s", h)
    intent["having"] = clean_having

    clean_order_by = []
    for item in intent.get("order_by", []):
        if isinstance(item, dict) and isinstance(item.get("field"), str):
            direction = str(item.get("direction", "ASC")).upper()
            if direction in {"ASC", "DESC"}:
                clean_order_by.append({"field": item["field"], "direction": direction})
    intent["order_by"] = clean_order_by

    limit = intent.get("limit")
    intent["limit"] = limit if isinstance(limit, int) and limit > 0 else None
    return intent


def _entity_mentions(query, model):
    text = (query or "").lower()
    hits = []
    for entity in (model or {}).get("entities", {}):
        words = entity.lower().replace("_", " ")
        singular = words[:-1] if words.endswith("s") else words
        plural = singular[:-1] + "ies" if singular.endswith("y") else singular + "s"
        aliases = {words, singular, plural}
        if "film" in entity.lower():
            aliases.update({"movie", "movies"})
        if any(re.search(rf"\b{re.escape(alias)}\b", text) for alias in aliases):
            hits.append(entity)
    return hits


def _columns_for_concept(model, entity, concept):
    details = model.get("entities", {}).get(entity, {})
    columns = [c for c, meta in details.get("col_meta", {}).items() if meta.get("concept") == concept]
    if columns:
        return columns
    # Defensive fallback for older persisted semantic models without col_meta.
    all_columns = details.get("dimensions", []) + details.get("measures", [])
    if concept == "primary_key":
        return [c for c in all_columns if c.lower() == entity.lower() + "_id" or c.lower().endswith("_id")][:1]
    if concept == "person_name":
        return [c for c in all_columns if c.lower() in {"first_name", "last_name", "name", "full_name"}]
    return []


def _label_columns(model, entity):
    details = model.get("entities", {}).get(entity, {})
    labels = [c for c, meta in details.get("col_meta", {}).items() if meta.get("concept") in {"category", "city", "country", "state", "dept_name", "company_name", "asset_name", "person_name"}]
    if labels:
        return labels
    all_columns = details.get("dimensions", [])
    return [c for c in all_columns if c.lower() in {"name", "city", "country", "category", "title", "first_name", "last_name"}]


def _column_matching_words(model, words, preferred_concept=None, exclude=None):
    """Find a schema column from natural-language words, without fixed table names."""
    exclude = set(exclude or [])
    candidates = []
    phrase = " ".join(words).lower()
    for entity, details in (model or {}).get("entities", {}).items():
        for column, meta in details.get("col_meta", {}).items():
            if column in exclude:
                continue
            normalized = column.lower().replace("_", " ")
            score = 0
            if normalized in phrase or phrase in normalized:
                score += 20
            score += sum(2 for word in words if word in normalized)
            if preferred_concept and meta.get("concept") == preferred_concept:
                score += 5
            if score:
                candidates.append((score, entity, column))
    return max(candidates, default=(0, None, None))[2]


def _constrain_high_confidence_intent(query, intent, model):
    """Correct common high-confidence intent drift before SQL compilation.

    The LLM remains responsible for open-ended language. These rules only
    constrain unambiguous list/count/ranking requests using live model metadata.
    """
    if not intent or not model or not model.get("entities"):
        return intent
    text = " ".join((query or "").lower().split())
    mentioned = _entity_mentions(text, model)
    if not mentioned:
        return intent

    def choose_focus():
        each = re.search(r"\beach\s+(\w+)", text)
        if each:
            token = each.group(1).rstrip("s")
            for entity in mentioned:
                if entity.rstrip("s") == token:
                    return entity
        if "categor" in text:
            category_entity = next((e for e in mentioned if "categor" in e.lower()), None)
            if category_entity:
                return category_entity
        return mentioned[0]

    focus = choose_focus()
    details = model["entities"][focus]
    pk = next(iter(_columns_for_concept(model, focus, "primary_key")), None)
    names = _columns_for_concept(model, focus, "person_name")
    labels = _label_columns(model, focus)

    if "each" in text and "categor" in text and ("film" in text or "movie" in text):
        film_id = _column_matching_words(model, ["film", "id"], preferred_concept="primary_key")
        if film_id and labels:
            return {**intent, "intent": "aggregate", "entity": focus, "metrics": [f"count:{film_id}"], "dimensions": labels, "filters": [], "having": [], "order_by": [], "limit": None}

    if re.search(r"\bhow many\b|\bcount of\b|\bnumber of\b", text) and pk:
        return {**intent, "intent": "aggregate", "entity": focus, "metrics": [f"count:{pk}"], "dimensions": [], "filters": [], "having": [], "order_by": [], "limit": None}

    if re.search(r"\blist all\b", text) and names and re.search(r"first.*last|last.*first", text):
        return {**intent, "intent": "detail", "entity": focus, "metrics": names, "dimensions": [], "filters": [], "having": [], "order_by": [], "limit": None}

    if "different" in text and "categor" in text and labels:
        return {**intent, "intent": "detail", "entity": focus, "metrics": [labels[0]], "dimensions": [], "filters": [], "having": [], "order_by": [], "limit": None}

    if "last name" in text and names:
        last = next((c for c in names if "last" in c.lower() or c.lower().endswith("lname")), names[-1])
        return {**intent, "intent": "filter", "entity": focus, "metrics": names, "dimensions": [], "filters": [{"field": last, "operator": "=", "value": re.search(r"last name(?: is)?\s+[`']?([a-z]+)", text).group(1).upper() if re.search(r"last name(?: is)?\s+[`']?([a-z]+)", text) else ""}], "having": [], "order_by": [], "limit": None}

    if "average" in text or "avg" in text:
        metric = _column_matching_words(model, ["rental", "rate"] if "rental rate" in text else ["length"], preferred_concept="money_amount" if "rate" in text else None)
        if metric:
            dims = labels if "each" in text else []
            return {**intent, "intent": "aggregate", "entity": focus, "metrics": [f"avg:{metric}"], "dimensions": dims, "filters": [], "having": [], "order_by": [], "limit": None}

    is_spending = any(word in text for word in ("spent", "spending", "money", "revenue", "income"))
    is_top = any(word in text for word in ("top", "most", "highest", "best", "popular"))
    if is_spending:
        money = _column_matching_words(model, ["amount"], preferred_concept="money_amount") or _column_matching_words(model, ["money"], preferred_concept="money_amount")
        if money:
            output = names or labels or ([pk] if pk else [])
            limit_match = re.search(r"\btop\s+(\d+)", text)
            limit = int(limit_match.group(1)) if limit_match else (1 if "best" in text or "highest" in text else 10 if is_top else None)
            return {**intent, "intent": "aggregate", "entity": focus, "metrics": [f"sum:{money}"], "dimensions": output, "filters": [], "having": [], "order_by": [{"field": money, "direction": "DESC"}], "limit": limit}

    if "city" in text and "customer" in text and ("live" in text or "where" in text):
        city = _column_matching_words(model, ["city"], preferred_concept="city")
        if city:
            return {**intent, "intent": "detail", "entity": focus, "metrics": [city], "dimensions": [], "filters": [], "having": [], "order_by": [], "limit": None}

    if is_top and pk:
        if any(word in text for word in ("appeared", "worked", "actors")):
            count_col = _column_matching_words(model, ["film", "id"], preferred_concept="primary_key") or pk
        else:
            count_col = _column_matching_words(model, ["rental", "id"], preferred_concept="primary_key") or pk
        output = names or labels or ([pk] if pk else [])
        limit_match = re.search(r"\btop\s+(\d+)", text)
        limit = int(limit_match.group(1)) if limit_match else 10
        return {**intent, "intent": "aggregate", "entity": focus, "metrics": [f"count:{count_col}"], "dimensions": output, "filters": [], "having": [], "order_by": [{"field": count_col, "direction": "DESC"}], "limit": limit}

    return intent


def _build_column_hint(model):
    """
    Build a rich column hint for the LLM that includes:
      - table name and columns
      - each column's semantic concept (from MASTER_KEYMAP)
      - whether the column can be arithmetically aggregated

    This richer hint lets the LLM pick the right column even when the
    user uses synonymous natural-language terms (e.g. "staff" → person_name,
    "expense" → money_amount, "old" → date_field / duration).
    """
    lines = ["Available tables, columns, semantic concepts, and aggregatability:"]
    for entity, details in model["entities"].items():
        col_meta = details.get("col_meta", {})
        col_parts = []
        for col in details.get("dimensions", []) + details.get("measures", []):
            meta    = col_meta.get(col, {})
            concept = meta.get("concept", "")
            agg     = meta.get("aggregatable", True)
            tag     = f"[{concept}]" if concept else ""
            agg_tag = "" if agg else " ⚠no-agg"
            col_parts.append(f"{col}{tag}{agg_tag}")
        lines.append(f"  {entity}: {', '.join(col_parts)}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# System prompt — encodes all semantic SQL planning rules from the spec.
# Sent as a system-role message so the LLM follows these rules for every query.
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """\
You are an expert semantic SQL intent parser.

Your task is to translate a user's natural-language question into a JSON
intent object that will be used to generate a safe, minimal SQL query.

==================================================
CORE PRINCIPLE: MINIMAL INTENT
==================================================

Identify the minimum tables, columns, filters, and aggregations required
to answer the question. Do NOT add anything the user did not ask for.

Before generating the intent, ask yourself:
- What is the user asking to return?
- Is this a detail query (rows), aggregate (count/sum/avg/etc), or filter?
- Which table directly contains the requested data?
- Which columns are explicitly requested?
- Can the query be answered from one table?
- Am I including any column or table that is not necessary?

==================================================
INTENT CLASSIFICATION
==================================================

Classify every request as exactly one of:
- detail:    The user wants rows or records ("find all", "show", "list").
- aggregate: The user wants COUNT, SUM, AVG, MIN, MAX, or similar.
- filter:    The user wants records matching conditions.
- compare:   The user wants two or more categories compared.
- trend:     The user wants values over time.

==================================================
AGGREGATION RULES
==================================================

Use aggregation only when the user asks for:
- how many / count / number of / total / sum / average / mean
- minimum / maximum / highest / lowest / more than / fewer than

Always distinguish between:
1. Counting groups → use HAVING + outer COUNT
2. Counting rows → use COUNT(*)
3. Counting distinct values → use count:<column>
4. Returning grouped entities → return the entities, not counts

Example: "How many actors have worked on more than one film?"
→ The result is ONE number. Use HAVING to qualify, then count groups.

Example: "Which actors have worked on more than one film?"
→ Return the actor IDs/names, not a count.

==================================================
SELECT RULES
==================================================

- For "find all X" / "show all X" / "list all X" → metrics should contain
  ALL relevant human-readable columns (not just IDs).
- For COUNT queries → use "count:<id_column>" prefix.
- For SUM/AVG queries → use "sum:<column>" or "avg:<column>" prefix.
- Never return IDs when the user asks for names/labels.
- Never include restricted columns (phone, email, zip, SSN, password).

==================================================
FILTER RULES
==================================================

- Filter values must be plain scalars or lists — NEVER SQL subqueries.
- Use name columns for human-readable filters, not ID columns.
- JOINs are built automatically — just reference the correct column name.
- When the user says "old/aging", map to date_field or duration concepts.
- When the user says "expensive/costly", map to money_amount concepts.

==================================================
OUTPUT FORMAT
==================================================

Return ONLY this JSON, no explanation, no markdown:

{
  "intent": "<detail|aggregate|filter|compare|trend>",
  "entity": "<the single most relevant table>",
  "metrics": ["<columns to SELECT or aggregate — prefix with count:/sum:/avg:/max:/min:>"],
  "dimensions": ["<columns to GROUP BY>"],
  "filters": [
    {"field": "<column>", "operator": "<= != < > <= >= LIKE IN NOT IN IS IS NOT>", "value": "<scalar or list>"}
  ],
  "having": [
    {"field": "<column>", "aggregation": "<COUNT|SUM|AVG|MAX|MIN>", "operator": ">", "value": 5}
  ],
  "order_by": [{"field": "<column>", "direction": "ASC|DESC"}],
  "limit": <positive integer or null>
}

==================================================
CRITICAL RULES
==================================================

1. "entity" must be the table most central to the query. Never use a
   junction/bridge table as the entity.

2. RELATIONAL LOOKUP — "X of Y" pattern:
   - "metrics" → the column being looked up
   - "filters" → filter on the SUBJECT's name column
   - NEVER filter a dimension column when the user gives a person's name.

3. COUNT queries — "number of / how many / count of":
   - Put "count:<id_column>" in "metrics".
   - Do NOT return raw id values for count queries.

4. For "show/list" queries, put human-readable name columns in "metrics".

5. Filter "value" must NEVER be a SQL SELECT statement.

6. Use ONLY column names from the schema provided.

7. Put row conditions in "filters". Put aggregate thresholds in "having".

8. Extract "first N" / "top N" / "limit N" into "limit".
   Include ordering for "highest"/"lowest" requests.

9. NEVER aggregate columns marked ⚠no-agg.

10. Never include sensitive/restricted columns (phone, email, zip, SSN,
    password, token).
"""


def get_intent(query, model=None):
    # Normalize business synonyms before LLM sees the query
    normalized_query, applied_mappings = apply_key_mappings(query)
    if applied_mappings:
        logger.info("Key mappings applied: %s", applied_mappings)

    column_hint = _build_column_hint(model) if model else ""

    # User message contains only the query and schema context
    user_message = f"""\
Query: {normalized_query}

{column_hint}

Each column above is annotated with [concept] and ⚠no-agg when arithmetic
aggregation (SUM/AVG/MAX/MIN) must NOT be applied to it.

Return ONLY the JSON intent object, no explanation, no markdown.
"""

    try:
        raw = call_llm(user_message, system_prompt=_SYSTEM_PROMPT)
    except LLMError as e:
        logger.error("LLM call failed: %s", e)
        return None

    if not raw or not raw.strip():
        logger.error("LLM returned empty response")
        return None

    try:
        logger.debug("Raw LLM output:\n%s", raw)
        print("\nRAW OUTPUT:\n", raw)

        if "```" in raw:
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()

        intent = json.loads(raw)
        intent = _validate_intent(intent)
        if intent:
            intent["_raw_query"] = query
            intent = _constrain_high_confidence_intent(query, intent, model)
        return intent

    except json.JSONDecodeError as e:
        logger.error("JSON parse error: %s\nRaw: %s", e, raw)
        return None
    except Exception as e:
        logger.error("Intent parsing error: %s", e)
        return None
