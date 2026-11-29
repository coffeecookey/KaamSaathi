# Locale lookup for backend-owned user-facing text (SSE error messages).
# Mirrors frontend/lib/i18n.ts; keys are dotted, error keys are `error.<CODE>`.
import json
from functools import lru_cache
from pathlib import Path

LOCALES_DIR = Path(__file__).resolve().parent.parent / "locales"


@lru_cache(maxsize=None)
def _load(locale: str) -> dict[str, str]:
    path = LOCALES_DIR / f"{locale}.json"
    if not path.exists():
        path = LOCALES_DIR / "en.json"
    return json.loads(path.read_text(encoding="utf-8"))


def t(key: str, locale: str = "en", **vars: str) -> str:
    """Look up `key` in the given locale (falling back to en), substituting
    any `{name}` placeholders from `vars`."""
    table = _load(locale)
    template = table.get(key) or _load("en").get(key, key)
    for name, value in vars.items():
        template = template.replace(f"{{{name}}}", str(value))
    return template
