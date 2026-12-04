"""Local, JSON-backed cache and repair memory for validated SELECT queries."""
import json
import re
from pathlib import Path

STORE_PATH = Path("query_store.json")


def normalize_prompt(prompt):
    return re.sub(r"\s+", " ", prompt.strip().lower())


def _load():
    if not STORE_PATH.exists():
        return {"cache": {}, "repairs": []}
    try:
        return json.loads(STORE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"cache": {}, "repairs": []}


def _save(data):
    temporary = STORE_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temporary.replace(STORE_PATH)


def get_cached(prompt):
    return _load()["cache"].get(normalize_prompt(prompt))


def cache_query(prompt, sql, params, key_mappings, metadata=None):
    # Cache only parameterized read queries produced and executed successfully.
    if not sql.lstrip().upper().startswith("SELECT"):
        return
    data = _load()
    data["cache"][normalize_prompt(prompt)] = {
        "sql": sql, "params": list(params or []), "key_mappings": key_mappings,
    }
    if metadata:
        data["cache"][normalize_prompt(prompt)]["metadata"] = metadata
    _save(data)


def record_repair(prompt, failed_sql, error, repaired_sql):
    data = _load()
    data["repairs"].append({
        "prompt": prompt, "failed_sql": failed_sql, "error": str(error),
        "corrected_sql": repaired_sql,
    })
    _save(data)
