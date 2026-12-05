from __future__ import annotations
from .parser import parse_json, parse_yaml
from .rules import Finding, check_config


def check_text(text: str, *, filename: str, is_json: bool = False) -> list[Finding]:
    return check_config(parse_json(text) if is_json or filename.lower().endswith('.json') else parse_yaml(text), filename)
