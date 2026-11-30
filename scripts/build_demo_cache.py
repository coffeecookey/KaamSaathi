#!/usr/bin/env python3
# Runs the LIVE pipeline (needs GROQ_API_KEY) on the scripted demo
# questions (Part 4b) and records their exact SSE events into
# data/demo_cache.json, so DEMO_MODE can replay real, verified answers
# (UC-19).
import argparse
import json
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app import config  # noqa: E402
from app.core.errors import AppError  # noqa: E402
from app.pipeline.orchestrator import run_chat_turn  # noqa: E402
from app.schemas import ChatRequest, HistoryTurn  # noqa: E402

# (entry_id, after, code, match_phrases, technician_text, expected_outcome).
# q5_web is scripted as a refusal, not a web_step: TAVILY_API_KEY is not
# part of this hackathon build's shipped keys, so the web fallback never
# runs -- see the README's "Known limitations" note.
_QUESTIONS = [
    ("q1_e4", None, "E4",
     ["mera split ac e4 error dikha raha hai", "ac me e4 aa raha hai", "AC showing E4 error", "एसी में ई4 एरर आ रहा है"],
     "Mera split AC E4 error dikha raha hai", "step"),
    ("q1_e4_t2", "q1_e4", "E4",
     ["sensor check kar liya abhi bhi e4 aa raha hai", "e4 phir se aa raha hai sensor saaf kar diya"],
     "Sensor check kar liya, abhi bhi E4 aa raha hai", "step"),
    ("q1_e4_t3", "q1_e4_t2", None,
     ["ho gaya ab theek chal raha hai", "thik ho gaya ab sab normal"],
     "Ho gaya, ab theek chal raha hai", "resolved"),
    ("q2_nocool", None, None,
     ["ac mein kuch problem hai samajh nahi aa raha kya karu", "ac thanda nahi kar raha samajh nahi aa raha"],
     "AC mein kuch problem hai, samajh nahi aa raha kya karu", "followup"),
    ("q2_nocool_t2", "q2_nocool", "E1",
     ["e1 likha aa raha hai", "e1 error dikha raha hai ac me"],
     "E1 likha aa raha hai", "step"),
    ("q3_hindi_leak", None, None,
     ["इनडोर यूनिट से पानी टपक रहा है", "indoor unit se pani tapak raha hai"],
     "इनडोर यूनिट से पानी टपक रहा है", "step"),
    ("q4_capacitor", None, None,
     ["outdoor unit ka capacitor kaise check karu", "capacitor kaise test karen outdoor unit ka"],
     "Outdoor unit ka capacitor kaise check karu?", "step"),
    # Scripted as a web_step in the original demo plan, but TAVILY_API_KEY
    # isn't part of this build's shipped keys (see README). With manual-only
    # sources that don't cover this fault, the live LLM asks a follow-up
    # rather than guess -- also a correct, non-hallucinated outcome.
    ("q5_unclear_fault", None, "H9",
     ["ac mein h9 error dikha raha hai jalne ki smell aa rahi hai", "h9 error aur jalne ki smell"],
     "AC mein H9 error dikha raha hai, jalne ki smell bhi aa rahi hai", "followup"),
    ("q6_refuse", None, None,
     ["ar18ty3qbua ko wifi se kaise connect karein", "ac ka wifi setup kaise karen ar18ty3qbua"],
     "AR18TY3QBUA ko WiFi se kaise connect karein?", "refusal"),
    ("q7_tamil", None, "E4",
     ["ac la e4 error varudhu", "e4 error varudhu ac la"],
     "AC la E4 error varudhu", "step"),
]


def main() -> int:
    args = _parse_args()
    if config.DEMO_MODE:
        print("Set GROQ_API_KEY to build the demo cache")
        return 1

    entries = []
    history_by_id: dict[str, list[HistoryTurn]] = {}
    for entry_id, after, code, phrases, text, expected in _QUESTIONS:
        history = history_by_id.get(after, [])
        try:
            events = _run_with_retries(args.company, text, history)
        except AppError as error:
            print(f"Turn {entry_id}: pipeline failed ({error.code}). Cache not written.")
            return 1

        outcome = _outcome_of(events)
        if outcome != expected:
            print(f"Turn {entry_id}: expected {expected}, got {outcome}. Cache not written.")
            return 1

        history_by_id[entry_id] = [*history, HistoryTurn(role="technician", text=text), _assistant_turn(events, outcome)]
        entries.append({"id": entry_id, "after": after, "code": code, "match_phrases": phrases, "expected_outcome": expected, "events": events})
        print(f"✓ {entry_id}: {outcome}")

    _write_cache(args.out, args.company, entries)
    print(f"✓ {len(entries)}/{len(_QUESTIONS)} demo turns cached")
    return 0


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Record the live pipeline's answers to the scripted demo questions.")
    parser.add_argument("--company", default=config.COMPANY_DEFAULT)
    parser.add_argument("--out", type=Path, default=Path(config.DEMO_CACHE_PATH))
    return parser.parse_args()


def _run_with_retries(company: str, text: str, history: list[HistoryTurn]) -> list[dict]:
    request = ChatRequest(session_id=str(uuid.uuid4()), company=company, text=text, history=history)
    for attempt in range(3):
        try:
            return [_strip_turn_id(e) for e in map(_parse_event, run_chat_turn(request, None, None))]
        except AppError as error:
            if error.code != "RATE_LIMITED" or attempt == 2:
                raise
            time.sleep(5)
    raise AssertionError("unreachable")


def _parse_event(chunk: str) -> dict:
    name, _, data_line = chunk.strip().partition("\n")
    return {"event": name.removeprefix("event: "), "data": json.loads(data_line.removeprefix("data: "))}


def _strip_turn_id(event: dict) -> dict:
    data = {k: v for k, v in event["data"].items() if k != "turn_id"}
    return {"event": event["event"], "data": data}


def _outcome_of(events: list[dict]) -> str:
    for event in events:
        if event["event"] in ("step", "followup", "refusal", "resolved", "error"):
            return event["event"]
    return "error"


def _assistant_turn(events: list[dict], outcome: str) -> HistoryTurn:
    step = next((e["data"] for e in events if e["event"] == "step"), None)
    text = step["text"] if step else next((e["data"].get("text", "") for e in events if e["event"] == outcome), "")
    return HistoryTurn(role="assistant", text=text, outcome=outcome if outcome != "error" else None)


def _write_cache(out_path: Path, company: str, entries: list[dict]) -> None:
    build_info_path = Path(config.BUILD_INFO_PATH)
    index_built_at = json.loads(build_info_path.read_text())["built_at"] if build_info_path.exists() else None
    cache = {
        "version": 1, "generated_at": datetime.now(UTC).isoformat(), "index_built_at": index_built_at,
        "company": company, "entries": entries,
    }
    out_path.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
