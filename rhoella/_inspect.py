"""The reference's `inspect` rendering for embedded values.

Every error message that embeds a value uses it, so the text matches
the arbiter byte for byte: Python's repr would print 'single-quoted'
where the reference prints "double", and None where it prints nil.
"""
from __future__ import annotations

import json


def inspect(value) -> str:
    if value is None:
        return "nil"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    return repr(value)
