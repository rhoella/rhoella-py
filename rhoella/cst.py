"""The concrete syntax tree (rhoella/rhoella#271): a lossless,
span-carrying view of an FTL resource. Every character of the source
belongs to exactly one node:

  comment  -- a ``#`` comment line (trivia)
  blank    -- a whitespace-only line outside a message block (trivia)
  message  -- a message (or term) block: its id line, continuation
              lines, attribute lines and interior blank lines
  junk     -- any line the parser does not take

Spans are [start, stop) code-point offsets into the source; line and
column are 1-based (columns in code points). ``cst_print`` concatenates
the nodes' slices -- the round-trip: parse -> print -> parse is
identical.

``CstStream`` is the incremental parser: ``feed(chunk)`` returns the
nodes that have become stable (a chunk boundary never splits a node),
and ``finish`` returns the rest. The entries of the concatenated feeds
equal ``cst_parse(source)``.

``cst_diagnostics`` is the first consumer of the spans: the parser's
error records with line/column and the node's span.
"""
from __future__ import annotations

import re

from ._inspect import inspect as _inspect

ID_LINE = re.compile(r"\A(-?[A-Za-z][A-Za-z0-9_-]*)[ \t]*=[ \t]?(.*)\Z")
ATTR_LINE = re.compile(r"\A\.([A-Za-z][A-Za-z0-9_-]*)[ \t]*=[ \t]?(.*)\Z")
_WS_CHARS = " \t\n\x0b\x0c\r\x00"


def _is_blank(text: str) -> bool:
    return not text.strip(_WS_CHARS)


def _scan_lines(source: str) -> list[tuple[int, int]]:
    lines: list[tuple[int, int]] = []
    pos = 0
    n = len(source)
    while pos < n:
        nl = source.find("\n", pos)
        cr = source.find("\r", pos)
        if nl == -1 and cr == -1:
            lines.append((pos, n))
            break
        if cr != -1 and (nl == -1 or cr < nl):
            stop = cr + 2 if cr + 1 < n and source[cr + 1] == "\n" else cr + 1
            lines.append((pos, stop))
            pos = stop
        else:
            lines.append((pos, nl + 1))
            pos = nl + 1
    return lines


def _line_text(source: str, span: tuple[int, int]) -> str:
    start, stop = span
    if stop > start and source[stop - 1] == "\n":
        stop -= 1
    if stop > start and source[stop - 1] == "\r":
        stop -= 1
    return source[start:stop]


class _Block:
    __slots__ = ("value", "attrs", "current")

    def __init__(self, rest: str):
        self.value: list[str] = [rest]
        self.attrs: list[dict] = []
        self.current: int | None = None

    def unbalanced(self) -> bool:
        raw = list(self.value)
        for attr in self.attrs:
            raw.extend(attr["lines"])
        joined = "\n".join(raw)
        open_braces = 0
        in_string = False
        for ch in joined:
            if in_string:
                if ch == '"':
                    in_string = False
            elif ch == '"':
                in_string = True
            elif ch == "{":
                open_braces += 1
            elif ch == "}":
                open_braces -= 1
        return open_braces > 0


def _leaf(kind: str, source: str, span: tuple[int, int], line_no: int) -> dict:
    return {
        "kind": kind,
        "span": [span[0], span[1]],
        "line": line_no,
        "text": source[span[0]:span[1]],
    }


def _parse_block(source: str, lines: list[tuple[int, int]], index: int, match,
                 entries: list[dict]) -> int:
    first = lines[index]
    block = _Block(match.group(2))
    ident = match.group(1)
    i = index + 1
    n = len(lines)
    while i < n:
        span = lines[i]
        text = _line_text(source, span)
        if ID_LINE.match(text) or text.startswith("#"):
            break
        if _is_blank(text):
            j = i + 1
            while j < n and _is_blank(_line_text(source, lines[j])):
                j += 1
            nxt = _line_text(source, lines[j]) if j < n else None
            if nxt is not None and (nxt.startswith(" ") or nxt.startswith("\t")
                                    or block.unbalanced()):
                last_stop = lines[j - 1][1]
                for _ in range(i, j):
                    if block.current is None:
                        block.value.append("")
                    else:
                        attr = block.attrs[block.current]
                        attr["lines"].append("")
                        if last_stop > attr["last_stop"]:
                            attr["last_stop"] = last_stop
                i = j
                continue
            break
        indented = text.startswith(" ") or text.startswith("\t")
        attr_match = ATTR_LINE.match(text.strip(_WS_CHARS)) if indented else None
        if attr_match:
            name = attr_match.group(1)
            lead = len(text) - len(text.lstrip(_WS_CHARS))
            name_start = span[0] + lead + 1
            idx = next((k for k, a in enumerate(block.attrs) if a["name"] == name), None)
            if idx is None:
                block.attrs.append({
                    "name": name,
                    "name_span": [name_start, name_start + len(name)],
                    "start": span[0],
                    "last_stop": span[1],
                    "lines": [attr_match.group(2)],
                })
                idx = len(block.attrs) - 1
            else:
                attr = block.attrs[idx]
                attr["name_span"] = [name_start, name_start + len(name)]
                attr["start"] = span[0]
                attr["last_stop"] = span[1]
                attr["lines"] = [attr_match.group(2)]
            block.current = idx
            i += 1
        elif indented or block.unbalanced():
            content = _line_text(source, span)
            if block.current is None:
                block.value.append(content)
            else:
                attr = block.attrs[block.current]
                attr["lines"].append(content)
                if span[1] > attr["last_stop"]:
                    attr["last_stop"] = span[1]
            i += 1
        else:
            break
    stop = lines[i - 1][1]
    entries.append({
        "kind": "message",
        "span": [first[0], stop],
        "line": index + 1,
        "text": source[first[0]:stop],
        "id": ident,
        "id_span": [first[0], first[0] + len(ident)],
        "attributes": [
            {"name": a["name"], "name_span": a["name_span"],
             "span": [a["start"], a["last_stop"]]}
            for a in block.attrs
        ],
    })
    return i


def cst_parse(source: str) -> list[dict]:
    """Parse a source into its CST entries (contiguous, covering the source)."""
    source = str(source)
    lines = _scan_lines(source)
    entries: list[dict] = []
    i = 0
    n = len(lines)
    while i < n:
        span = lines[i]
        text = _line_text(source, span)
        match = ID_LINE.match(text)
        if match:
            i = _parse_block(source, lines, i, match, entries)
        elif text.startswith("#"):
            entries.append(_leaf("comment", source, span, i + 1))
            i += 1
        elif _is_blank(text):
            entries.append(_leaf("blank", source, span, i + 1))
            i += 1
        else:
            entries.append(_leaf("junk", source, span, i + 1))
            i += 1
    return entries


def cst_print(entries: list[dict]) -> str:
    """The round-trip printer: the nodes' source slices, concatenated."""
    return "".join(entry["text"] for entry in entries)


def cst_diagnostics(source: str) -> list[dict]:
    """The parser's error records with positions -- the first consumer of
    the spans."""
    from . import parse_with_junk

    out: list[dict] = []
    for entry in cst_parse(str(source)):
        if entry["kind"] == "junk":
            content = re.sub(r"\r?\n\Z", "", entry["text"])
            content = re.sub(r"\r\Z", "", content)
            out.append({
                "type": "Parser",
                "message": f"junk line {_inspect(content)}",
                "line": entry["line"],
                "column": 1,
                "span": entry["span"],
            })
        elif entry["kind"] == "message":
            for record in parse_with_junk(entry["text"]).errors:
                out.append({
                    "type": record.type,
                    "message": record.desc,
                    "line": entry["line"],
                    "column": 1,
                    "span": entry["span"],
                })
    return out


class CstStream:
    """The incremental parser: ``feed(chunk)`` returns the entries that
    have become stable; ``finish`` returns the rest. The emitted entries
    equal ``cst_parse`` of the whole input."""

    def __init__(self) -> None:
        self._buffer = ""
        self._emitted = 0

    def feed(self, chunk: str) -> list[dict]:
        self._buffer += str(chunk)
        return self._emit(final=False)

    def finish(self) -> list[dict]:
        return self._emit(final=True)

    def _emit(self, final: bool) -> list[dict]:
        entries = cst_parse(self._buffer)
        hold_from = len(entries)
        if not final:
            for i in range(len(entries) - 1, -1, -1):
                if entries[i]["kind"] == "message":
                    hold_from = min(hold_from, i)
                    break
            if self._buffer and not self._buffer.endswith("\n") and entries:
                hold_from = min(hold_from, len(entries) - 1)
        newly = entries[self._emitted:hold_from]
        if hold_from > self._emitted:
            self._emitted = hold_from
        return newly
