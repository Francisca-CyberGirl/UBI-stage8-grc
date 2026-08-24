"""
state.py

Reads and writes the sandbox's config files. The read side mirrors
portable_host.py's own values() parser exactly: skip blank lines and
comment lines, split on the first '=' if present, otherwise split on the
first run of whitespace.
"""
from __future__ import annotations

import json
import re
from pathlib import Path


def read_kv(path: Path) -> dict[str, str]:
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.lstrip().startswith("#"):
            continue
        if "=" in line:
            key, value = line.split("=", 1)
        else:
            key, value = line.split(None, 1)
        result[key.strip()] = value.strip()
    return result


def write_kv(path: Path, updates: dict[str, str]) -> None:
    """Apply `updates` in place, preserving every other line exactly
    (including comments, blank lines, and each modified line's original
    delimiter style) rather than rewriting the whole file from a dict."""
    lines = path.read_text(encoding="utf-8").splitlines(keepends=False)
    remaining = dict(updates)
    new_lines = []
    for line in lines:
        if not line or line.lstrip().startswith("#"):
            new_lines.append(line)
            continue
        if "=" in line:
            key, _, _old_value = line.partition("=")
            delim = "="
        else:
            m = re.match(r"^(\S+)(\s+)(.*)$", line)
            if not m:
                new_lines.append(line)
                continue
            key, delim, _old_value = m.group(1), m.group(2), m.group(3)
        stripped_key = key.strip()
        if stripped_key in remaining:
            new_value = remaining.pop(stripped_key)
            new_lines.append(f"{key}{delim}{new_value}")
        else:
            new_lines.append(line)
    if remaining:
        raise KeyError(f"key(s) not found in {path}, cannot update: {sorted(remaining)}")
    path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, updates: dict) -> None:
    """Compact separators (no spaces after ':' or ',') to match
    portable_host.py's own FILES dict literal exactly. This matters because
    rollback correctness is verified by BYTE-LEVEL hash comparison against
    baseline-manifest.json (portable_host.py verify-rollback), not semantic
    JSON equality -- a formatting-only difference still fails that check.
    Confirmed by actually running verify-rollback during development: the
    default json.dumps() spacing produced a hash mismatch even though every
    key/value was correct -- see decision-log.md D-008."""
    data = read_json(path)
    for k, v in updates.items():
        if k not in data:
            raise KeyError(f"key {k!r} not found in {path}, cannot update")
        data[k] = v
    path.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")


def read_values(path: Path, file_format: str) -> dict:
    if file_format == "kv":
        return read_kv(path)
    if file_format == "json":
        return read_json(path)
    raise ValueError(f"unknown file_format: {file_format!r}")


def write_values(path: Path, file_format: str, updates: dict) -> None:
    if file_format == "kv":
        write_kv(path, updates)
    elif file_format == "json":
        write_json(path, updates)
    else:
        raise ValueError(f"unknown file_format: {file_format!r}")
