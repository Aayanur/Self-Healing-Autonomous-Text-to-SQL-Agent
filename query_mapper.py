# query_mapper.py

import re
import logging
from yaml_generator import NON_AGGREGATABLE_CONCEPTS, MASTER_KEYMAP
import learner as _learner

logger = logging.getLogger(__name__)

AGGREGATE_FUNCTIONS = {
    "count":   "COUNT",
    "total":   "SUM",
    "sum":     "SUM",
    "average": "AVG",
    "avg":     "AVG",
    "max":     "MAX",
    "maximum": "MAX",
    "min":     "MIN",
    "minimum": "MIN",
}

# Prefixes the LLM puts on metrics  e.g. "sum:salary"  "count:emp_id"  "AVG:salary"
_AGG_PREFIX_RE = re.compile(
    r"^(sum|count|avg|average|max|min|total):",
    re.IGNORECASE,
)

_SUBQUERY_RE = re.compile(
    r"^\s*SELECT\s+.+\s+FROM\s+\w+",
    re.IGNORECASE | re.DOTALL,
)

# Never expose or use these attributes, even when an LLM includes them in an
# otherwise valid intent.  Name matching is deliberately conservative so this
# guard also protects schemas that were not produced by yaml_generator.
_RESTRICTED_COLUMN_RE = re.compile(
    r"(?:^|_)(?:phone|phone_number|mobile|telephone|cell|contact_no|"
    r"zip|zipcode|zip_code|postal|postal_code|pincode|pin_code|ssn|"
    r"password|passwd|pwd|token|secret|api_key|email|email_id)(?:$|_)",
    re.IGNORECASE,
)
_RESTRICTED_CONCEPTS = {"phone", "zip_code", "email"}
_LIMIT_RE = re.compile(r"\b(?:first|top|limit)\s+(\d+)\b", re.IGNORECASE)

def _is_subquery(value):
    return isinstance(value, str) and bool(_SUBQUERY_RE.match(value.strip()))


# ---------------------------------------------------------------------------
# Custom exception for semantic violations
# ---------------------------------------------------------------------------

class SemanticQueryError(Exception):
    """Raised when a query is semantically invalid (e.g. summing phone numbers)."""
    pass


def _is_restricted_column(column, model):
    """Return true when a column is forbidden in SELECT, WHERE, or ORDER BY."""
    bare_col = column.rsplit(".", 1)[-1]
    return bool(_RESTRICTED_COLUMN_RE.search(bare_col)) or (
        _get_concept(bare_col, model) in _RESTRICTED_CONCEPTS
    )


def _drop_restricted_columns(columns, model, clause):
    allowed = []
    for column in columns:
        if _is_restricted_column(column, model):
            logger.warning("Dropped restricted column '%s' from %s", column, clause)
        else:
            allowed.append(column)
    return allowed


def _parse_limit(raw_query):
    match = _LIMIT_RE.search(raw_query or "")
    return int(match.group(1)) if match and int(match.group(1)) > 0 else None


# ---------------------------------------------------------------------------
# KEY FIX: strip agg prefix BEFORE normalize_column
# "sum:salary" → ("salary", "SUM")   so concept resolver sees "salary" not "sum"
# ---------------------------------------------------------------------------

def _strip_agg_prefix(raw: str):
    m = _AGG_PREFIX_RE.match(raw.strip())
    if m:
        kw  = m.group(1).lower()
        col = raw[m.end():].strip()
        fn  = AGGREGATE_FUNCTIONS.get(kw, "COUNT")
        return col, fn
    return raw.strip(), None


# ---------------------------------------------------------------------------
# Column helpers
# ---------------------------------------------------------------------------

def find_table_for_column(column, model, base=None):
    if base:
        base_cols = model["entities"].get(base, {}).get("dimensions", []) + model["entities"].get(base, {}).get("measures", [])
        if column in base_cols:
            return base

    candidates = []
    for entity, details in model["entities"].items():
        cols = details.get("dimensions", []) + details.get("measures", [])
        if column in cols:
            candidates.append(entity)
    if not candidates:
        return None
    if base and len(candidates) > 1:
        # Prefer the closest schema node to the requested entity. This avoids
        # binding rental_id to payment when the query is about films/rentals.
        adjacency = _build_adjacency(model)
        distances = {}
        for candidate in candidates:
            path = _shortest_path(base, candidate, adjacency)
            distances[candidate] = len(path) if path or candidate == base else 10**6
        return min(candidates, key=lambda entity: distances[entity])
    return candidates[0]


def qualify_column(column, model, base=None):
    if "." in column: return column
    table = find_table_for_column(column, model, base)
    return f"{table}.{column}" if table else column


def _get_col_meta(column, model):
    for entity, details in model["entities"].items():
        meta = details.get("col_meta", {})
        if column in meta:
            return meta[column]
    return {}


def _name_similarity(a: str, b: str) -> int:
    """Score how similar two column names are. Used to pick best concept match."""
    if a == b:
        return 100
    if a in b or b in a:
        return 50
    return sum(1 for c in a if c in b)


def normalize_column(column, model, learned=None):
    """
    Resolve a column name (with prefix already stripped) to an actual column
    in the model.

    Order:
      0. Learned user corrections
      1. Exact case-insensitive match
      2. Concept match — picks the column with the HIGHEST name similarity
         so 'salary' beats 'budget' even though both are money_amount
      3. Partial / substring match
    """
    col_lower = column.lower()

    # 0. Learned corrections
    if learned:
        correction = _learner.get_column_correction(col_lower, learned)
        if correction:
            for entity, details in model["entities"].items():
                if correction in details.get("dimensions", []) + details.get("measures", []):
                    logger.debug("Learned correction: '%s' → '%s'", column, correction)
                    return correction

    # 1. Exact match
    for entity, details in model["entities"].items():
        for col in details.get("dimensions", []) + details.get("measures", []):
            if col_lower == col.lower():
                return col

    # 2. Concept match — pick highest name-similarity winner
    requested_concept = None
    for concept, fragments in MASTER_KEYMAP.items():
        for frag in fragments:
            fl = frag.lower()
            if col_lower == fl or col_lower.endswith(fl) or fl in col_lower:
                requested_concept = concept
                break
        if requested_concept:
            break

    if requested_concept:
        matches = []
        for entity, details in model["entities"].items():
            for col, meta in details.get("col_meta", {}).items():
                if meta.get("concept") == requested_concept:
                    matches.append((entity, col))

        if matches:
            best_entity, best_col = max(
                matches,
                key=lambda ec: _name_similarity(col_lower, ec[1].lower()),
            )
            logger.debug(
                "Resolved '%s' → '%s.%s' via concept '%s'",
                column, best_entity, best_col, requested_concept,
            )
            return best_col

    # 3. Partial / substring
    candidates = []
    for entity, details in model["entities"].items():
        for col in details.get("dimensions", []) + details.get("measures", []):
            if col_lower in col.lower() or col.lower() in col_lower:
                candidates.append(col)

    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        logger.warning("Ambiguous '%s' → %s — using '%s'", column, candidates, candidates[0])
        return candidates[0]

    logger.warning("Column '%s' not found, using as-is", column)
    return column


def is_numeric_column(column, model):
    for entity, details in model["entities"].items():
        if column in details.get("measures", []):
            return True
    return False


def _get_concept(bare_col, model):
    """Return the semantic concept for a column, or None."""
    meta = _get_col_meta(bare_col, model)
    return meta.get("concept")


# ---------------------------------------------------------------------------
# FIX 1: Semantic multi-column validation
# Detect mixed-concept metrics that make no business sense together
# ---------------------------------------------------------------------------

# Concept groups that can meaningfully be combined arithmetically
_ARITHMETIC_SAFE_GROUPS = {
    frozenset(["money_amount"]),
    frozenset(["money_amount", "money_min"]),
    frozenset(["money_amount", "money_max"]),
    frozenset(["money_amount", "money_min", "money_max"]),
    frozenset(["quantity"]),
    frozenset(["rating"]),
    frozenset(["duration"]),
}

def _validate_multi_metric_semantics(stripped_metrics, explicit_fns, model):
    """
    FIX 1: Guard against nonsensical cross-concept arithmetic.
    Raises SemanticQueryError with a human-friendly explanation.
    """
    arithmetic_fns = {"SUM", "AVG", "MAX", "MIN"}

    concepts_present = []
    arithmetic_culprits = []
    arithmetic_concepts = set()

    for col, fn in zip(stripped_metrics, explicit_fns):
        bare = normalize_column(col, model)
        concept = _get_concept(bare, model)
        concepts_present.append((bare, concept, fn))
        
        if fn in arithmetic_fns:
            if concept in NON_AGGREGATABLE_CONCEPTS:
                arithmetic_culprits.append((bare, concept))
            if concept is not None:
                arithmetic_concepts.add(concept)

    if arithmetic_culprits:
        culprit_str = ", ".join(f"'{col}' ({concept})" for col, concept in arithmetic_culprits)
        raise SemanticQueryError(
            f"❌ Semantic error: Cannot perform arithmetic on {culprit_str}.\n"
            f"   These columns are identifiers or categorical values — adding/summing them has no real-world meaning.\n"
            f"   💡 Did you mean: SELECT {', '.join(c[0] for c in concepts_present)}?"
        )

    if len(arithmetic_concepts) > 1:
        is_safe = any(arithmetic_concepts <= safe for safe in _ARITHMETIC_SAFE_GROUPS)
        if not is_safe:
            concept_str = ", ".join(f"'{c}'" for c in sorted(arithmetic_concepts))
            col_str = ", ".join(f"'{b}'" for b, _, f in concepts_present if f in arithmetic_fns)
            raise SemanticQueryError(
                f"❌ Semantic error: Combining {concept_str} concepts arithmetically "
                f"({col_str}) has no meaningful business interpretation.\n"
                f"   💡 Try asking for each column separately, or use COUNT."
            )


# ---------------------------------------------------------------------------
# JOIN builder — shortest-path BFS
# ---------------------------------------------------------------------------

def _build_adjacency(model):
    adjacency = {}
    for entity, details in model["entities"].items():
        adjacency.setdefault(entity, {})
        for rel_key, rel in details.get("relationships", {}).items():
            # Multi-FK keys use "table__column" format and store actual table
            # name in rel["table"]. Single-FK keys are the table name directly.
            related = rel.get("table", rel_key) if isinstance(rel, dict) else rel_key
            adjacency[entity][related] = rel
            adjacency.setdefault(related, {})
            if entity not in adjacency[related]:
                if isinstance(rel, dict):
                    adjacency[related][entity] = {
                        "column":            rel["referenced_column"],
                        "referenced_column": rel["column"],
                    }
                else:
                    adjacency[related][entity] = rel
    return adjacency


def _shortest_path(src, dst, adjacency):
    if src == dst:
        return []
    visited = {src}
    queue   = [src]
    parent  = {src: None}

    while queue:
        current = queue.pop(0)
        for neighbor, rel in adjacency.get(current, {}).items():
            if neighbor in visited:
                continue
            visited.add(neighbor)
            parent[neighbor] = (current, rel)
            if neighbor == dst:
                path = []
                node = dst
                while parent[node] is not None:
                    prev, r = parent[node]
                    path.append((prev, node, r))
                    node = prev
                path.reverse()
                return path
            queue.append(neighbor)
    return []


def build_joins(base_entity, required_entities, model):
    adjacency = _build_adjacency(model)
    joins     = []
    joined    = {base_entity}
    remaining = set(required_entities) - joined

    while remaining:
        best_path   = None
        best_target = None

        for target in list(remaining):
            for src in list(joined):
                path = _shortest_path(src, target, adjacency)
                if path is not None and (best_path is None or len(path) < len(best_path)):
                    best_path   = path
                    best_target = target

        if best_path is None or best_target is None:
            logger.warning("No join path for: %s", remaining)
            break

        for (from_node, to_node, rel) in best_path:
            if to_node not in joined:
                on = _make_on_clause(from_node, to_node, rel)
                joins.append(f"JOIN {to_node} ON {on}")
                joined.add(to_node)

        remaining.discard(best_target)

    return joins


def _make_on_clause(owner_table, ref_table, rel):
    if isinstance(rel, dict):
        return f"{owner_table}.{rel['column']} = {ref_table}.{rel['referenced_column']}"
    return f"{owner_table}.{rel} = {ref_table}.{rel}"


# ---------------------------------------------------------------------------
# FIX 2: Aggregation — hard block non-aggregatable with clear error, no silent
#         fallback to COUNT when the WHOLE query is semantically wrong
# ---------------------------------------------------------------------------

def _infer_default_agg(bare_col, model, learned=None):
    if learned:
        override = _learner.get_agg_override(bare_col, learned)
        if override is True:
            return "SUM"
        if override is False:
            return None

    meta    = _get_col_meta(bare_col, model)
    concept = meta.get("concept")

    if concept in NON_AGGREGATABLE_CONCEPTS:
        return None
    if not is_numeric_column(bare_col, model):
        return None
    if concept and any(concept.startswith(p) for p in ("money", "quantity", "rating", "duration")):
        return "SUM"
    return "COUNT"


# Concepts where the user *explicitly* asked to aggregate (SUM/AVG/MAX/MIN)
# but the concept makes it meaningless — raise rather than silently COUNT
_RAISE_ON_EXPLICIT_AGG = {
    "phone",
    "zip_code",
    "email",
    "primary_key",
    "foreign_key",
    "person_gender",
    "person_dob",
    "status",
    "category",
    "city",
    "country",
    "state",
    "address",
    "date_field",
    "datetime",
    "year_field",
    "month_field",
}

# Concepts where aggregation is debatable but we warn and COUNT instead
_WARN_AND_COUNT = {
    "person_age",   # AVG(age) is sometimes valid; SUM is not
}


def apply_aggregation(stripped_metrics, explicit_fns, qualified_metrics, model, learned=None):
    """
    stripped_metrics  — column names with prefix already removed
    explicit_fns      — fn strings decoded from prefix (or None)
    qualified_metrics — table.column strings

    FIX 2: Differentiate between:
      a) Hard nonsense (phone, zip, email, dates) → raise SemanticQueryError
      b) Debatable (age)                          → warn + COUNT
      c) Learner override                         → honour it
    """
    aggregated = []

    for raw_col, explicit_fn, sql_col in zip(stripped_metrics, explicit_fns, qualified_metrics):
        bare_col   = sql_col.split(".")[-1] if "." in sql_col else sql_col
        meta       = _get_col_meta(bare_col, model)
        concept    = meta.get("concept")
        chosen_agg = explicit_fn

        # Also check for keyword in the bare column name itself (fallback)
        if not chosen_agg:
            for keyword, fn in AGGREGATE_FUNCTIONS.items():
                if re.search(rf"\b{re.escape(keyword)}\b", raw_col.lower()):
                    chosen_agg = fn
                    break

        if chosen_agg:
            if chosen_agg in {"SUM", "AVG", "MAX", "MIN"} and concept in NON_AGGREGATABLE_CONCEPTS:
                # Check if learner explicitly overrides the block
                if learned and _learner.get_agg_override(bare_col, learned) is True:
                    pass  # user said it's fine
                elif concept in _RAISE_ON_EXPLICIT_AGG:
                    # FIX 2a: Hard block — raise with explanation
                    raise SemanticQueryError(
                        f"❌ Semantic error: {chosen_agg}({bare_col}) is meaningless.\n"
                        f"   '{bare_col}' has concept '{concept}' — arithmetic aggregation "
                        f"on this type of column produces no useful result.\n"
                        f"   💡 Use COUNT({bare_col}) to count distinct values, or "
                        f"remove it from your query."
                    )
                else:
                    # FIX 2b: Debatable — warn and fall back to COUNT
                    logger.warning(
                        "Blocked %s(%s) — concept '%s' is non-aggregatable → COUNT",
                        chosen_agg, sql_col, concept,
                    )
                    print(
                        f"⚠️  Warning: {chosen_agg}({bare_col}) is not meaningful "
                        f"(concept: '{concept}'). Using COUNT instead."
                    )
                    chosen_agg = "COUNT"
        else:
            chosen_agg = _infer_default_agg(bare_col, model, learned)

        aggregated.append(f"{chosen_agg}({sql_col})" if chosen_agg else sql_col)

    return aggregated


# ---------------------------------------------------------------------------
# FIX 3: Phone / non-aggregatable column table resolution
# Always prefer the base entity's own table for a concept column
# rather than letting the JOIN resolver drift to a remote table
# ---------------------------------------------------------------------------

def _prefer_base_entity_column(bare_col, concept, base_entity, model):
    """
    FIX 3: When a column with a given concept exists in BOTH the base entity
    and a related table, always prefer the base entity's version.

    This prevents "sum of employee phone numbers" from resolving to
    clients.phone instead of employees.phone.
    """
    base_details = model["entities"].get(base_entity, {})
    all_base_cols = (
        base_details.get("dimensions", []) + base_details.get("measures", [])
    )

    # Check if the bare_col (or a col with same concept) lives in base entity
    for col in all_base_cols:
        if col == bare_col:
            return col  # exact match in base — use it
        col_concept = _get_concept(col, model)
        if col_concept == concept and bare_col.lower() in col.lower():
            return col  # same concept, similar name in base — prefer it

    return bare_col  # no better match found, leave as-is


# ---------------------------------------------------------------------------
# Base-entity selection
# ---------------------------------------------------------------------------
_JUNCTION_TABLE_PATTERNS = re.compile(
    r"(_projects|_roles|_tags|_skills|_members|_assignments|^map_|^rel_|^xref_)",
    re.IGNORECASE,
)

def choose_base_entity(intent_entity, dims, metrics, filters, model):
    entities = model["entities"]
    if intent_entity and intent_entity in entities:
        return intent_entity

    all_fields = dims + metrics + [f["field"] for f in filters]
    scores = {}
    for entity, details in entities.items():
        cols  = set(details.get("dimensions", []) + details.get("measures", []))
        score = sum(2 for col in all_fields if col in cols)
        score += len(details.get("relationships", {}))
        if _JUNCTION_TABLE_PATTERNS.search(entity):
            score -= 10
        scores[entity] = score

    return max(scores, key=scores.get)


# ---------------------------------------------------------------------------
# WHERE clause — with date auto-fix, subquery rejection
# ---------------------------------------------------------------------------

_DATE_YEAR_RE = re.compile(r"^\d{4}$")

def _fix_date_value(value, learned=None):
    s = str(value).strip()
    if _DATE_YEAR_RE.match(s):
        if learned:
            saved = _learner.get_date_format(s, learned)
            if saved:
                return saved
        fixed = f"{s}-01-01"
        logger.debug("Auto-fixed year '%s' → '%s'", s, fixed)
        return fixed
    return value


def _build_where(filters, model, base=None, learned=None):
    if not filters:
        return "", []

    conditions = []
    params     = []
    allowed_ops = {"=","!=","<>","<",">","<=",">=","LIKE","IN","NOT IN","IS","IS NOT"}

    for f in filters:
        if _is_restricted_column(f["field"], model):
            logger.warning("Dropped restricted filter column '%s'", f["field"])
            continue
        if not find_table_for_column(f["field"], model, base):
            logger.warning("Dropped unknown filter column '%s'", f["field"])
            continue
        field    = qualify_column(f["field"], model, base)
        operator = f["operator"].upper()
        value    = f["value"]

        if operator not in allowed_ops:
            continue
        if _is_subquery(str(value)):
            logger.warning("Dropped subquery filter for '%s'", field)
            continue

        # Auto-fix year-only date strings
        meta = _get_col_meta(f["field"], model)
        if meta.get("concept") in {"date_field", "datetime"}:
            value = _fix_date_value(value, learned)

        if operator in {"IN", "NOT IN"} and isinstance(value, list):
            conditions.append(f"{field} {operator} ({', '.join(['%s']*len(value))})")
            params.extend(value)
        elif operator in {"IS", "IS NOT"} and value is None:
            conditions.append(f"{field} {operator} NULL")
        else:
            conditions.append(f"{field} {operator} %s")
            params.append(value)

    where_sql = "WHERE " + " AND ".join(conditions) if conditions else ""
    return where_sql, params


def _build_having(having, model, base=None):
    """Build aggregate-only HAVING predicates using bound parameters."""
    conditions, params = [], []
    allowed_aggs = {"COUNT", "SUM", "AVG", "MAX", "MIN"}
    allowed_ops = {"=", "!=", "<>", "<", ">", "<=", ">="}

    for item in having:
        field = item["field"]
        aggregation = item["aggregation"].upper()
        operator = item["operator"].upper()
        if (_is_restricted_column(field, model)
                or not find_table_for_column(field, model, base)
                or aggregation not in allowed_aggs or operator not in allowed_ops):
            logger.warning("Dropped unsafe or invalid HAVING condition: %s", item)
            continue
        conditions.append(f"{aggregation}({qualify_column(field, model, base)}) {operator} %s")
        params.append(item["value"])

    return ("HAVING " + " AND ".join(conditions) if conditions else ""), params


def _build_order_by(order_by, metrics, explicit_fns, model, base=None):
    """Build a whitelisted ORDER BY clause; aggregate expressions are repeated."""
    pieces = []
    for item in order_by:
        field = normalize_column(item["field"], model)
        if _is_restricted_column(field, model) or not find_table_for_column(field, model, base):
            logger.warning("Dropped unsafe or unknown ORDER BY column '%s'", item["field"])
            continue
        direction = item["direction"].upper()
        matching_functions = [fn for col, fn in zip(metrics, explicit_fns) if col == field and fn]
        expression = (
            f"{matching_functions[0]}({qualify_column(field, model, base)})"
            if matching_functions else qualify_column(field, model, base)
        )
        pieces.append(f"{expression} {direction}")
    return "ORDER BY " + ", ".join(pieces) if pieces else ""


# ---------------------------------------------------------------------------
# Main entry-point
# ---------------------------------------------------------------------------

_COUNT_PHRASE_RE = re.compile(
    r"\b(number of|how many|count of|total number of|no\. of)\b",
    re.IGNORECASE,
)

# Detects when the user's raw query implies arithmetic aggregation
# even if the LLM forgot to add a "sum:" / "avg:" prefix on the metric.
# Maps regex → canonical aggregation function.
_QUERY_AGG_INTENT_RE = [
    (re.compile(r"\b(sum|total|add(?: up)?|summ(?:ation|arise)?)\b", re.IGNORECASE), "SUM"),
    (re.compile(r"\b(average|avg|mean)\b",                            re.IGNORECASE), "AVG"),
    (re.compile(r"\b(maximum|max|highest|largest|greatest)\b",        re.IGNORECASE), "MAX"),
    (re.compile(r"\b(minimum|min|lowest|smallest|least)\b",           re.IGNORECASE), "MIN"),
]

def _infer_query_agg_intent(raw_query: str) -> str | None:
    """
    Scan the raw natural-language query for aggregation keywords and return
    the implied SQL function (SUM / AVG / MAX / MIN), or None.

    This is the safety net for when the LLM correctly identifies a column
    but forgets to attach the 'sum:' / 'avg:' prefix.
    """
    for pattern, fn in _QUERY_AGG_INTENT_RE:
        if pattern.search(raw_query):
            return fn
    return None


def generate_sql(intent, model, learned=None):
    raw_metrics_raw = intent.get("metrics",    [])
    raw_dims        = intent.get("dimensions", [])
    intent_entity   = intent.get("entity",     "")
    raw_query       = intent.get("_raw_query", "")
    raw_having      = intent.get("having",     [])
    raw_order_by    = intent.get("order_by",   [])
    requested_limit = intent.get("limit")

    # ── Strip agg prefix FIRST, before any column resolution ─────────────
    stripped_metrics = []
    explicit_fns     = []
    for m in raw_metrics_raw:
        col, fn = _strip_agg_prefix(m)
        stripped_metrics.append(col)
        explicit_fns.append(fn)

    # ── Infer aggregation intent from the raw query text ─────────────────
    # This catches cases where the LLM sends ["phone"] instead of ["sum:phone"]
    # even though the user said "sum of phone numbers".
    query_demands_count = bool(_COUNT_PHRASE_RE.search(raw_query))
    query_agg_intent    = _infer_query_agg_intent(raw_query)

    explicit_fns = [
        fn                          # LLM gave explicit prefix → use it
        if fn is not None
        else (
            "COUNT"                 # user said "how many / count of"
            if query_demands_count
            else query_agg_intent   # user said "sum / avg / max / min" → inject
                                    # (None if no arithmetic intent detected)
        )
        for fn in explicit_fns
    ]

    dims    = [normalize_column(c, model, learned) for c in raw_dims]
    metrics = [normalize_column(c, model, learned) for c in stripped_metrics]

    # PII/secret fields are never selected. Unknown fields are also excluded so
    # an LLM response cannot turn into an invalid identifier or SQL fragment.
    dims = _drop_restricted_columns(dims, model, "SELECT/GROUP BY")
    permitted_metric_pairs = [
        (raw, metric, fn)
        for raw, metric, fn in zip(stripped_metrics, metrics, explicit_fns)
        if not _is_restricted_column(metric, model) and find_table_for_column(metric, model)
    ]
    for raw, metric in zip(stripped_metrics, metrics):
        if _is_restricted_column(metric, model):
            logger.warning("Dropped restricted metric '%s'", raw)
        elif not find_table_for_column(metric, model):
            logger.warning("Dropped unknown metric '%s'", raw)
    stripped_metrics = [raw for raw, _, _ in permitted_metric_pairs]
    metrics = [metric for _, metric, _ in permitted_metric_pairs]
    explicit_fns = [fn for _, _, fn in permitted_metric_pairs]
    dims = [d for d in dims if find_table_for_column(d, model)]

    if not (metrics or dims):
        raise SemanticQueryError(
            "No permitted output columns remain: sensitive, restricted, or "
            "unknown fields cannot be selected."
        )

    # Drop any filter whose value is a subquery — learner handles upstream
    filters = []
    for f in intent.get("filters", []):
        value = f.get("value", "")
        if _is_subquery(str(value)):
            logger.warning("Dropped subquery filter: %s", value)
            continue
        field = normalize_column(f["field"], model, learned)
        if _is_restricted_column(field, model):
            logger.warning("Dropped restricted filter '%s'", f["field"])
            continue
        filters.append({
            "field":    field,
            "operator": f["operator"],
            "value":    value,
        })

    base = choose_base_entity(intent_entity, dims, metrics, filters, model)

    # FIX 3: Re-anchor columns with non-aggregatable concepts to the base
    # entity where possible, preventing drift to remote tables (e.g. clients.phone)
    anchored_metrics = []
    for col, fn in zip(metrics, explicit_fns):
        concept = _get_concept(col, model)
        if concept in NON_AGGREGATABLE_CONCEPTS:
            col = _prefer_base_entity_column(col, concept, base, model)
        anchored_metrics.append(col)
    metrics = anchored_metrics

    # ── Semantic validation ───────────────────────────────────────────────
    # FIX 1 (multi-column): block nonsensical cross-concept arithmetic
    # FIX 2 (single-column): block SUM/AVG/MAX/MIN on non-aggregatable cols
    # Both checks happen here, before any SQL is assembled.
    _validate_multi_metric_semantics(metrics, explicit_fns, model)

    # Single-column explicit-agg check (catches "sum of phone" with 1 metric)
    for col, fn in zip(metrics, explicit_fns):
        if fn in {"SUM", "AVG", "MAX", "MIN"}:
            concept = _get_concept(col, model)
            if concept in _RAISE_ON_EXPLICIT_AGG:
                if not (learned and _learner.get_agg_override(col, learned) is True):
                    raise SemanticQueryError(
                        f"❌ Semantic error: {fn}({col}) is meaningless.\n"
                        f"   '{col}' has concept '{concept}' — arithmetic aggregation "
                        f"on this type of column produces no useful result.\n"
                        f"   💡 Use COUNT({col}) to count distinct values, or "
                        f"remove it from your query."
                    )
            elif concept in _WARN_AND_COUNT:
                print(
                    f"⚠️  Warning: {fn}({col}) is not meaningful "
                    f"(concept: '{concept}'). Using COUNT instead."
                )
                # Patch the fn so apply_aggregation sees COUNT, not SUM
                explicit_fns = [
                    "COUNT" if (c == col and f == fn) else f
                    for c, f in zip(metrics, explicit_fns)
                ]

    having = []
    for item in raw_having:
        field = normalize_column(item["field"], model, learned)
        if _is_restricted_column(field, model):
            logger.warning("Dropped restricted HAVING field '%s'", item["field"])
            continue
        having.append({**item, "field": field})

    required_entities = {base}
    for field in dims + metrics + [f["field"] for f in filters] + [h["field"] for h in having]:
        table = find_table_for_column(field, model)
        if table and table != base:
            required_entities.add(table)

    qualified_dims    = [qualify_column(d, model, base) for d in dims]
    qualified_metrics = [qualify_column(m, model, base) for m in metrics]

    # FIX 2: apply_aggregation now raises SemanticQueryError for hard violations
    agg_metrics = apply_aggregation(
        stripped_metrics, explicit_fns, qualified_metrics, model, learned
    )

    select_parts  = qualified_dims + agg_metrics
    select_clause = ", ".join(select_parts)

    # Only add DISTINCT when JOINs are present (which can introduce duplicates).
    # Single-table queries never need DISTINCT — aligns with system prompt Rule 5.
    distinct = "DISTINCT " if len(required_entities) > 1 else ""
    sql = f"SELECT {distinct}{select_clause} FROM {base}"
    for join in build_joins(base, required_entities, model):
        sql += f" {join}"

    where_sql, params = _build_where(filters, model, base, learned)
    if where_sql:
        sql += f" {where_sql}"

    real_aggs = [a for a in agg_metrics
                 if any(a.startswith(fn + "(") for fn in AGGREGATE_FUNCTIONS.values())]
    if (real_aggs or having) and qualified_dims:
        sql += " GROUP BY " + ", ".join(qualified_dims)

    having_sql, having_params = _build_having(having, model, base)
    if having_sql:
        sql += f" {having_sql}"
        params.extend(having_params)

    order_by_sql = _build_order_by(raw_order_by, metrics, explicit_fns, model, base)
    if order_by_sql:
        sql += f" {order_by_sql}"

    # An intent limit wins; otherwise use an explicit limit expressed in NL.
    # LIMIT is intentionally appended last so it always applies to the result.
    limit = requested_limit if isinstance(requested_limit, int) and requested_limit > 0 else _parse_limit(raw_query)
    if limit:
        sql += f" LIMIT {limit}"

    return sql, params
