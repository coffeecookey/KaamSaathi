# Server-Sent Events wire format. One place that knows how a Pydantic event
# model becomes an `event: <type>\ndata: <json>\n\n` chunk.
from pydantic import BaseModel


def format_event(event: BaseModel) -> str:
    """Serialise one event model into an SSE chunk, using its `type` field
    as the event name."""
    event_type = event.model_dump()["type"]
    payload = event.model_dump_json()
    return f"event: {event_type}\ndata: {payload}\n\n"
