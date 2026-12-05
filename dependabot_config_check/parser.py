from __future__ import annotations

import json
import math
import re
from typing import Any


class ParseError(ValueError):
    pass


def fail(line: int, message: str) -> None:
    raise ParseError(f'line {line}: {message}')


def quoted(s: str, line: int) -> str:
    quote = s[0]
    out = ''
    i = 1
    while i < len(s):
        c = s[i]
        if ord(c) < 32 or ord(c) == 127:
            fail(line, 'control character in string')
        if c == quote:
            if quote == "'" and i + 1 < len(s) and s[i + 1] == "'":
                out += "'"; i += 2; continue
            if s[i + 1:].strip(' '):
                fail(line, 'text after quoted string')
            return out
        if c == '\\' and quote == '"':
            i += 1
            escapes = {'"': '"', '\\': '\\', '/': '/', 'n': '\n', 'r': '\r', 't': '\t'}
            if i >= len(s) or s[i] not in escapes:
                fail(line, 'invalid escape')
            out += escapes[s[i]]
        else:
            out += c
        i += 1
    fail(line, 'unclosed quote')


def scalar(s: str, line: int, flow: bool = False, key: bool = False) -> Any:
    s = s.strip(' ')
    if not s:
        fail(line, 'empty scalar')
    if s[0] in "\"'":
        parsed = quoted(s, line)
        if key and parsed in ('', '<<'):
            fail(line, 'empty or merge key')
        return parsed
    if s[0] in '&*!|>{}[],?%@`~#' or s in ('-', ':') or s.startswith(('- ', ': ')) or ': ' in s or ' #' in s or s.endswith(':') or (flow and any(c in s for c in ',[]{}')):
        fail(line, 'unsupported scalar')
    if key:
        if s == '<<':
            fail(line, 'merge key')
        return s
    if s == 'true': return True
    if s == 'false': return False
    if s == 'null': return None
    if re.fullmatch(r'-?(?:0|[1-9][0-9]*)', s, flags=re.ASCII):
        # Convert in small chunks to avoid Python's decimal string digit limit.
        digits = s.lstrip('-')
        number = 0
        for start in range(0, len(digits), 9):
            chunk = digits[start:start + 9]
            number = number * 10 ** len(chunk) + int(chunk)
        return -number if s.startswith('-') else number
    return s


def strip_comment(s: str, line: int) -> str:
    quote = None
    at_start = True
    flow = False
    comment = None
    i = 0
    while i < len(s):
        c = s[i]
        if quote:
            if c == '\\' and quote == '"': i += 2; continue
            if c == quote:
                if quote == "'" and i + 1 < len(s) and s[i + 1] == "'": i += 2; continue
                quote = None
        else:
            if ord(c) < 32 or ord(c) == 127: fail(line, 'control character outside quote')
            if comment is not None:
                i += 1
                continue
            if c == '#' and (i == 0 or s[i - 1] == ' '):
                comment = i
                i += 1
                continue
            if c in "\"'" and at_start:
                quote = c
                at_start = False
            elif c == ':' and (i + 1 == len(s) or s[i + 1] == ' '):
                at_start = True
            elif c == '[' and at_start:
                flow = True
            elif c == ',' and flow:
                at_start = True
            elif c == '-' and at_start and i + 1 < len(s) and s[i + 1] == ' ':
                pass
            elif c != ' ':
                at_start = False
        i += 1
    return s[:comment].rstrip(' ') if comment is not None else s.rstrip(' ')


def split_mapping(s: str) -> tuple[str, str] | None:
    quote = None
    i = 0
    while i < len(s):
        c = s[i]
        if quote:
            if c == '\\' and quote == '"': i += 2; continue
            if c == quote:
                if quote == "'" and i + 1 < len(s) and s[i + 1] == "'": i += 2; continue
                quote = None
        elif c in "\"'" and not s[:i].strip(' '): quote = c
        elif c == ':' and (i + 1 == len(s) or s[i + 1] == ' '): return s[:i], s[i + 1:].strip(' ')
        i += 1
    return None


def value(s: str, line: int) -> Any:
    if not s.startswith('['): return scalar(s, line)
    if not s.endswith(']'): fail(line, 'invalid flow list')
    body = s[1:-1]
    if not body.strip(' '): return []
    parts = []
    start = 0
    quote = None
    i = 0
    while i < len(body):
        c = body[i]
        if quote:
            if c == '\\' and quote == '"': i += 2; continue
            if c == quote:
                if quote == "'" and i + 1 < len(body) and body[i + 1] == "'": i += 2; continue
                quote = None
        elif c in "\"'" and not body[start:i].strip(' '): quote = c
        elif c == ',': parts.append(body[start:i]); start = i + 1
        elif c in '[]{}': fail(line, 'nested flow structure')
        i += 1
    parts.append(body[start:])
    return [scalar(part, line, flow=True) for part in parts]


def parse_yaml(text: str) -> dict[str, Any]:
    lines = []
    marker = False
    for number, raw in enumerate(text.replace('\r\n', '\n').replace('\r', '\n').split('\n'), 1):
        s = strip_comment(raw, number)
        if not s.strip(' '): continue
        indent = len(s) - len(s.lstrip(' ')); content = s[indent:]
        if content == '---' and indent == 0 and not lines and not marker:
            marker = True; continue
        if content.startswith('%') or re.match(r'^(?:---|\.\.\.)(?: |$)', content): fail(number, 'unsupported document marker')
        lines.append((indent, content, number))
    if not lines: fail(1, 'empty document')
    if lines[0][0] != 0: fail(lines[0][2], 'invalid indentation')

    def block(pos: int, indent: int, depth: int = 0, indentless: bool = False) -> tuple[Any, int]:
        if depth > 100: fail(lines[pos][2], 'nesting depth limit exceeded')
        seq = lines[pos][1] == '-' or lines[pos][1].startswith('- ')
        result: Any = [] if seq else {}
        while pos < len(lines) and lines[pos][0] == indent:
            _, content, number = lines[pos]
            is_seq = content == '-' or content.startswith('- ')
            if is_seq != seq:
                if seq and indentless:
                    break
                fail(number, 'mixed sequence and mapping')
            if seq:
                rest = content[1:].strip(' '); key_indent = indent + 1 + len(content[1:]) - len(content[1:].lstrip(' ')); pos += 1
                if rest.startswith('- ' ) or rest == '-': fail(number, 'compact nested sequence')
                if not rest:
                    if pos < len(lines) and lines[pos][0] > indent:
                        item, pos = block(pos, lines[pos][0], depth + 1)
                    else: fail(number, 'bare sequence item requires indented child block')
                elif split_mapping(rest):
                    # Parse compact mapping by inserting its first entry at the key column.
                    lines.insert(pos, (key_indent, rest, number))
                    item, pos = block(pos, key_indent, depth + 1)
                else: item = value(rest, number)
                result.append(item)
            else:
                pair = split_mapping(content)
                if pair is None: fail(number, 'expected mapping')
                key = scalar(pair[0], number, key=True)
                if key in result: fail(number, 'duplicate key')
                rest = pair[1]; pos += 1
                if rest: item = value(rest, number)
                elif pos < len(lines) and (lines[pos][0] > indent or (lines[pos][0] == indent and (lines[pos][1] == '-' or lines[pos][1].startswith('- ')))):
                    item, pos = block(pos, lines[pos][0], depth + 1, indentless=(lines[pos][0] == indent))
                else: item = None
                result[key] = item
            if pos < len(lines) and lines[pos][0] > indent: fail(lines[pos][2], 'invalid indentation')
        return result, pos
    try:
        data, end = block(0, 0)
    except RecursionError:
        fail(lines[0][2], 'nesting depth limit exceeded')
    if end != len(lines): fail(lines[end][2], 'invalid indentation')
    if not isinstance(data, dict): fail(lines[0][2], 'top-level value must be a mapping')
    return data


def parse_json(text: str) -> dict[str, Any]:
    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result = {}
        for key, val in items:
            if key in result: raise ValueError('duplicate key: ' + key)
            result[key] = val
        return result
    def constant(s: str) -> None:
        raise ValueError('invalid constant: ' + s)
    def finite_float(s: str) -> float:
        val = float(s)
        if not math.isfinite(val): raise ValueError('non-finite float: ' + s)
        return val
    try:
        data = json.loads(text, object_pairs_hook=pairs, parse_constant=constant, parse_float=finite_float)
    except (ValueError, RecursionError) as exc:
        raise ParseError(f'line {getattr(exc, "lineno", 1)}: {exc}') from exc
    if not isinstance(data, dict): fail(1, 'top-level value must be a mapping')
    return data
