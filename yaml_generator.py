# yaml_generator.py

NUMERIC_TYPES = (
    "int", "bigint", "smallint", "tinyint", "decimal", "numeric",
    "real", "double", "serial", "money",
)

# ---------------------------------------------------------------------------
# MASTER SEMANTIC KEYMAP
# ---------------------------------------------------------------------------
# Maps canonical "concept slugs" → lists of column-name fragments that signal
# that concept (all lower-case, matched as substrings or full tokens).
#
# HOW IT WORKS:
#   1. When yaml_generator builds the model, it annotates every column with
#      its concept slug (if one matches).
#   2. intent_parser passes this richer model to query_mapper.
#   3. query_mapper uses the concepts to:
#        • Resolve synonymous column names across different DBs ("emp_name",
#          "name", "employee_name" all → concept "person_name").
#        • Block semantically nonsensical aggregations (adding age + zip_code).
#        • Translate natural-language keywords ("old", "expensive", "recent")
#          to the correct column without hard-coded synonyms.
# ---------------------------------------------------------------------------

MASTER_KEYMAP = {
    # ── Identity / keys ──────────────────────────────────────────────────────
    "primary_key":   ["_id", "id"],               # surrogate PKs  → COUNT only
    "foreign_key":   ["_id", "_fk", "_ref"],      # FK cols        → COUNT only

    # ── People ───────────────────────────────────────────────────────────────
    "person_name":   ["name", "emp_name", "employee_name", "staff_name",
                      "worker_name", "full_name", "first_name", "last_name",
                      "fname", "lname", "contact_name"],
    "person_age":    ["age", "years_old", "emp_age", "employee_age"],
    "person_gender": ["gender", "sex"],
    "person_dob":    ["dob", "birth_date", "date_of_birth", "birthdate"],

    # ── Organisation ─────────────────────────────────────────────────────────
    "dept_name":     ["dept_name", "department_name", "department",
                      "division_name", "division", "dept"],
    "job_title":     ["job_title", "job", "position", "role", "designation",
                      "post", "title"],
    "company_name":  ["company_name", "company", "firm", "organisation",
                      "organization", "client_name", "vendor_name"],

    # ── Money / financials ───────────────────────────────────────────────────
    "money_amount":  ["amount", "salary", "wage", "pay_amount", "income", "revenue",
                      "cost", "price", "fee", "charge", "expenditure",
                      "expense", "budget", "spend", "earning", "profit",
                      "loss", "turnover", "sales_amount", "invoice_amount",
                      "payment_amount", "bonus", "commission", "remuneration"],
    "money_min":     ["min_salary", "min_wage", "min_pay", "minimum_salary"],
    "money_max":     ["max_salary", "max_wage"],

    # ── Time ─────────────────────────────────────────────────────────────────
    "datetime":      ["created_at", "updated_at", "timestamp", "datetime",
                      "date_time"],
    "date_field":    ["date", "_date", "day", "start_date", "end_date",
                      "hire_date", "join_date", "joining_date", "doj",
                      "purchase_date", "order_date", "invoice_date",
                      "due_date", "birth_date"],
    "year_field":    ["year", "_year", "fiscal_year"],
    "month_field":   ["month", "_month"],
    "duration":      ["duration", "tenure", "experience", "years_exp",
                      "age_years", "age_months"],

    # ── Location ─────────────────────────────────────────────────────────────
    "city":          ["city", "town", "municipality"],
    "country":       ["country", "nation", "country_name"],
    "state":         ["state", "province", "region"],
    "address":       ["address", "street", "addr", "location"],
    "zip_code":      ["zip", "zipcode", "zip_code", "postal", "postal_code",
                      "pincode", "pin_code"],     # NEVER aggregate arithmetically

    # ── Contact ──────────────────────────────────────────────────────────────
    "phone":         ["phone", "mobile", "telephone", "cell", "contact_no",
                      "phone_no"],               # NEVER aggregate
    "email":         ["email", "email_id", "mail"],

    # ── Counts / quantities ──────────────────────────────────────────────────
    "quantity":      ["quantity", "qty", "count", "num_", "number_of",
                      "total_items", "units"],
    "rating":        ["rating", "score", "rank", "stars", "grade"],

    # ── Project / task ───────────────────────────────────────────────────────
    "project_name":  ["project_name", "proj_name", "project", "initiative"],
    "task_name":     ["task_name", "task", "activity", "work_item"],

    # ── Status / flags ───────────────────────────────────────────────────────
    "status":        ["status", "state", "stage", "phase", "flag",
                      "is_active", "active", "enabled"],
    "category":      ["category", "type", "kind", "class", "genre",
                      "segment", "tier", "industry", "sector"],

    # ── Asset / inventory ────────────────────────────────────────────────────
    "asset_name":    ["asset_name", "asset", "item_name", "product_name",
                      "product", "item", "equipment"],
}

# Concepts for which arithmetic aggregation (SUM / AVG) is ALWAYS wrong.
# COUNT is still fine for these.
NON_AGGREGATABLE_CONCEPTS = {
    "primary_key",
    "foreign_key",
    "zip_code",
    "phone",
    "email",
    "person_age",     # averaging age is ok, but SUM("age") makes no business sense
    "person_gender",
    "person_dob",
    "status",
    "category",
    "city",
    "country",
    "state",
    "address",
    "year_field",
    "month_field",
    "date_field",
    "datetime",
}

# Concepts that answer "how old / how far back" type questions
TEMPORAL_CONCEPTS = {"date_field", "datetime", "year_field", "month_field", "duration"}

# Concepts that answer "expensive / cheap / costly" type questions
FINANCIAL_CONCEPTS = {"money_amount", "money_min", "money_max", "quantity", "rating"}


def _infer_concept(col_name: str, col_type: str, table_name: str = "") -> str | None:
    """
    Walk every entry in MASTER_KEYMAP and return the best concept slug
    for the given column name.

    Matching rules (applied in strict priority order):
      1. Exact match          – col_name == fragment                 (highest)
      2. Full-token boundary  – fragment appears as a whole word
      3. Prefix/suffix match  – fragment ≥ 4 chars at start or end
      4. Substring match      – fragment ≥ 5 chars anywhere          (lowest)

    Table-context rule:
      When the table name itself matches a concept keyword (e.g. table
      "category" with column "name"), that concept is preferred over a
      generic match (avoids category.name → person_name).

    Short-fragment guard:
      Fragments shorter than 4 chars are accepted only for exact or
      full-token matches, preventing "age" in "manager" → person_age.
    """
    import re as _re

    col_lower   = col_name.lower()
    table_lower = table_name.lower()

    # ── Phase 0: table-context pre-check ───────────────────────────────
    # If the table name itself strongly signals a concept, and the column
    # is a generic name like "name" / "id" / "type", resolve via table.
    _TABLE_CONTEXT_MAP = {
        "category":   "category",
        "department":  "dept_name",
        "departments": "dept_name",
        "country":    "country",
        "countries":  "country",
        "city":       "city",
        "cities":     "city",
        "state":      "state",
        "states":     "state",
        "address":    "address",
        "job":        "job_title",
        "jobs":       "job_title",
        "project":    "project_name",
        "projects":   "project_name",
        "task":       "task_name",
        "tasks":      "task_name",
        "asset":      "asset_name",
        "assets":     "asset_name",
    }
    _GENERIC_COLS = {"name", "title", "type", "description", "label", "status"}

    if col_lower in _GENERIC_COLS and table_lower in _TABLE_CONTEXT_MAP:
        return _TABLE_CONTEXT_MAP[table_lower]

    # ── Phase 1–4: prioritized fragment matching ───────────────────────
    best_concept  = None
    best_priority = 99  # lower is better

    for concept, fragments in MASTER_KEYMAP.items():
        for frag in fragments:
            fl       = frag.lower()
            frag_len = len(fl)

            # Priority 1: Exact match (any fragment length)
            if col_lower == fl:
                priority = 1
            # Priority 2: Full-token boundary match (any fragment length)
            elif _re.search(rf"(?:^|_){_re.escape(fl)}(?:$|_)", col_lower):
                priority = 2
            # Priority 3: Prefix/suffix match (fragment ≥ 4 chars only)
            elif frag_len >= 4 and (col_lower.endswith(fl) or col_lower.startswith(fl)):
                priority = 3
            # Priority 4: Substring match (fragment ≥ 5 chars only)
            elif frag_len >= 5 and fl in col_lower:
                priority = 4
            else:
                continue

            if priority < best_priority:
                best_priority = priority
                best_concept  = concept
                if priority == 1:
                    return concept  # exact match — no need to search further

    return best_concept


def generate_yaml(schema, foreign_keys=None):
    """
    Build an in-memory semantic model dict from the live schema.

    Each column entry now carries:
        • its raw SQL type
        • its inferred semantic concept  (from MASTER_KEYMAP)
        • whether it is safe to aggregate arithmetically

    Relationship format per entity:
        relationships: {
            "other_table": {
                "column":            "fk_col_in_this_table",
                "referenced_column": "pk_col_in_other_table"
            }
        }
    """
    foreign_keys = foreign_keys or {}
    model = {"entities": {}}

    for table, columns in schema.items():
        dimensions = []   # non-numeric / text columns
        measures   = []   # numeric columns
        col_meta   = {}   # { col_name: { "concept": ..., "aggregatable": bool } }

        for col in columns:
            col_name = col["name"]
            col_type = col["type"].lower()

            concept      = _infer_concept(col_name, col_type, table_name=table)
            is_numeric   = any(t in col_type for t in NUMERIC_TYPES)
            aggregatable = (
                is_numeric
                and concept not in NON_AGGREGATABLE_CONCEPTS
            )

            col_meta[col_name] = {
                "concept":      concept,
                "aggregatable": aggregatable,
                "sql_type":     col_type,
            }

            if is_numeric:
                measures.append(col_name)
            else:
                dimensions.append(col_name)

        relationships = {}
        for related_table, rels in foreign_keys.get(table, {}).items():
            # rels is now a list of FK dicts (multi-FK support).
            # If only one FK exists, use the plain table name as key.
            # If multiple exist, suffix with the FK column name for uniqueness.
            if len(rels) == 1:
                relationships[related_table] = {
                    "column":            rels[0]["column"],
                    "referenced_column": rels[0]["referenced_column"],
                }
            else:
                for rel in rels:
                    key = f"{related_table}__{rel['column']}"
                    relationships[key] = {
                        "column":            rel["column"],
                        "referenced_column": rel["referenced_column"],
                        "table":             related_table,  # actual table name
                    }


        model["entities"][table] = {
            "table":         table,
            "dimensions":    dimensions,
            "measures":      measures,
            "relationships": relationships,
            "col_meta":      col_meta,   # <── NEW: rich per-column metadata
        }

    return model
