import json
from typing import Union


def format_sse(event: str, data: Union[dict, str]) -> str:
    """Format one SSE message block. Each field is its own line,
    terminated by a blank line, per the SSE wire spec."""
    if not isinstance(data, str):
        data = json.dumps(data)
    return f"event: {event}\ndata: {data}\n\n"