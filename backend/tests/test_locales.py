# Localisation guard (Part 0, Localisation): every fixed-text key used in
# backend or frontend code must exist in its en.json, and an unknown
# locale falls back to en. Static regex scan, no running server needed.
import json
import re
from pathlib import Path

from app.core.messages import t

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_APP = REPO_ROOT / "backend" / "app"
FRONTEND_SRC = REPO_ROOT / "frontend"

_T_CALL = re.compile(r'\bt\(\s*"([^"]+)"')
_MESSAGE_KEY_ARG = re.compile(r'AppError\(\s*"[A-Z_]+"\s*,\s*\d+\s*,\s*"(error\.[A-Za-z_]+)"')


def _keys_in(paths: list[Path], extra_pattern: re.Pattern | None = None) -> set[str]:
    keys: set[str] = set()
    for path in paths:
        text = path.read_text(encoding="utf-8")
        keys.update(_T_CALL.findall(text))
        if extra_pattern:
            keys.update(extra_pattern.findall(text))
    return keys


def test_every_backend_t_key_exists_in_backend_en_json():
    catalogue = json.loads((BACKEND_APP / "locales" / "en.json").read_text(encoding="utf-8"))
    used = _keys_in(list(BACKEND_APP.rglob("*.py")), extra_pattern=_MESSAGE_KEY_ARG)
    missing = used - catalogue.keys()
    assert not missing, f"missing backend locale keys: {missing}"


def test_every_frontend_t_key_exists_in_frontend_en_json():
    catalogue = json.loads((FRONTEND_SRC / "locales" / "en.json").read_text(encoding="utf-8"))
    files = [*FRONTEND_SRC.rglob("*.ts"), *FRONTEND_SRC.rglob("*.tsx")]
    files = [f for f in files if "node_modules" not in f.parts and ".next" not in f.parts]
    used = _keys_in(files)
    missing = used - catalogue.keys()
    assert not missing, f"missing frontend locale keys: {missing}"


def test_unknown_locale_falls_back_to_en():
    assert t("refusal.default", "hi") == t("refusal.default", "en")
    assert t("refusal.default", "xx-unknown") == t("refusal.default", "en")
