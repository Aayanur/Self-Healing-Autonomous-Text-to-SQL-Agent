import re

SYNONYMS = {
    "money generated": "revenue", "earnings": "revenue", "income": "revenue", "sales": "revenue",
    "items sold": "sales_volume", "quantity bought": "sales_volume",
    "client": "customer", "buyer": "customer", "time taken": "duration", "delay": "duration",
}


def apply_key_mappings(query):
    """Return a normalized query plus the business terms translated locally."""
    normalized, applied = query, {}
    for phrase, canonical in sorted(SYNONYMS.items(), key=lambda item: len(item[0]), reverse=True):
        if re.search(rf"\b{re.escape(phrase)}\b", normalized, re.I):
            normalized = re.sub(rf"\b{re.escape(phrase)}\b", canonical, normalized, flags=re.I)
            applied[phrase] = canonical
    return normalized, applied
