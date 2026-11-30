# Server-Sent Events wire format and keep-alive. format_event() turns one
# Pydantic event model into an `event: <name>\ndata: <json>\n\n` chunk under
# an explicit name (which can differ from any `type` field in the payload,
# e.g. the `warning` event's payload type is "safety"); stream_with_heartbeat
# runs the orchestrator's synchronous generator in a worker thread so a
# ": ping" comment can still be written every few seconds while it blocks
# on a Groq/Chroma/Tavily call (UC-08).
import asyncio
import threading
from collections.abc import AsyncIterator, Iterator

from pydantic import BaseModel

_SENTINEL = object()


def format_event(name: str, payload: BaseModel) -> str:
    """Serialise one event model into an SSE chunk under the literal SSE
    `event:` name `name`."""
    return f"event: {name}\ndata: {payload.model_dump_json()}\n\n"


async def stream_with_heartbeat(events: Iterator[str], heartbeat_s: float) -> AsyncIterator[str]:
    """Run `events` (a blocking generator of already-formatted SSE chunks)
    in a worker thread, forwarding each chunk as it arrives and writing
    `: ping\\n\\n` every `heartbeat_s` seconds of silence, so a slow
    synchronous pipeline call doesn't make the connection look idle."""
    loop = asyncio.get_event_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def produce() -> None:
        try:
            for chunk in events:
                loop.call_soon_threadsafe(queue.put_nowait, chunk)
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, _SENTINEL)

    threading.Thread(target=produce, daemon=True).start()
    async for chunk in _drain(queue, heartbeat_s):
        yield chunk


async def _drain(queue: "asyncio.Queue[object]", heartbeat_s: float) -> AsyncIterator[str]:
    while True:
        try:
            item = await asyncio.wait_for(queue.get(), timeout=heartbeat_s)
        except asyncio.TimeoutError:
            yield ": ping\n\n"
            continue
        if item is _SENTINEL:
            return
        yield item
