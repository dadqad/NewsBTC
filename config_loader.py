#!/usr/bin/env python3
"""Minimal YAML-style config loader for local tooling."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _parse_scalar(value: str) -> Any:
    text = value.strip()
    if not text:
        return ""
    lowered = text.lower()
    if lowered in {"true", "yes", "on"}:
        return True
    if lowered in {"false", "no", "off"}:
        return False
    if lowered in {"null", "none", "~"}:
        return None
    if (text.startswith('"') and text.endswith('"')) or (text.startswith("'") and text.endswith("'")):
        return text[1:-1]
    try:
        if "." in text:
            return float(text)
        return int(text)
    except ValueError:
        return text


def _peek_next_significant(lines: list[str], start: int) -> str | None:
    for idx in range(start, len(lines)):
        raw = lines[idx]
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        return stripped
    return None


def load_simple_yaml(path: str | Path) -> dict[str, Any]:
    file_path = Path(path)
    if not file_path.exists():
        return {}

    lines = file_path.read_text(encoding="utf-8").splitlines()
    root: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(-1, root)]

    for index, raw_line in enumerate(lines):
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue

        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()

        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()

        parent = stack[-1][1]

        if stripped.startswith("- "):
            if not isinstance(parent, list):
                raise ValueError(f"Invalid list item at line {index + 1}")
            parent.append(_parse_scalar(stripped[2:]))
            continue

        if ":" not in stripped:
            raise ValueError(f"Invalid config line {index + 1}: {raw_line}")

        key, raw_value = stripped.split(":", 1)
        key = key.strip()
        value_text = raw_value.strip()

        if not value_text:
            next_item = _peek_next_significant(lines, index + 1)
            if next_item and next_item.startswith("- "):
                container: Any = []
            else:
                container = {}
            if isinstance(parent, dict):
                parent[key] = container
            else:
                raise ValueError(f"Invalid mapping at line {index + 1}")
            stack.append((indent, container))
            continue

        if isinstance(parent, dict):
            parent[key] = _parse_scalar(value_text)
        else:
            raise ValueError(f"Invalid scalar placement at line {index + 1}")

    return root
