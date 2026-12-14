from collections.abc import Iterable


def _clean_host(value: str) -> str:
    h = value.strip().lower()
    if h.startswith("www."):
        h = h[4:]
    return h


def is_work(host: str, rules: Iterable[str]) -> bool:
    """Return True if host matches any rule (exact or subdomain) after lower-casing and removing www."""
    h = _clean_host(host)
    if not h:
        return False
    for rule in rules:
        r = _clean_host(rule)
        if not r:
            continue
        if h == r or h.endswith("." + r):
            return True
    return False
