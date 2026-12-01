"""Shared framing for JSON SSE endpoints."""
import json
from contextlib import suppress

import anyio
from fastapi.responses import StreamingResponse

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
HEARTBEAT_SECONDS = 15.0


def format_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


class EventStreamResponse(StreamingResponse):
    def __init__(self, iterator):
        super().__init__(iterator, media_type="text/event-stream", headers=SSE_HEADERS)

    async def stream_response(self, send):
        try:
            await super().stream_response(send)
        finally:
            # A send can fail while the async generator is paused at a yield.
            with anyio.CancelScope(shield=True), suppress(Exception):
                await self.body_iterator.aclose()
