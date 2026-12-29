#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6"]
# ///
"""Look up Tailscale API operations in the Tailscale OpenAPI spec (cached 1h).

  list [TEXT]          one line per operation: METHOD PATH | tag | summary, filtered by TEXT
  show METHOD PATH     one operation as JSON: parameters, request body, responses, with $ref resolved

PATH may be a template (/device/{deviceId}/routes) or a concrete path (/device/n123/routes).
Pass --refresh before the subcommand to bypass the local cache.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import yaml

SPEC_URL = "https://api.tailscale.com/api/v2?outputOpenapiSchema=true"
CACHE_TTL_SECONDS = 3600
METHODS = ("get", "post", "put", "patch", "delete")


def cache_path() -> Path:
    return Path(tempfile.gettempdir()) / "tailscale-api" / "openapi.yaml"


def load_spec(refresh: bool = False) -> dict:
    cached = cache_path()
    if not refresh:
        try:
            stat = cached.stat()
            if time.time() - stat.st_mtime < CACHE_TTL_SECONDS:
                data = yaml.safe_load(cached.read_bytes())
                if isinstance(data, dict) and "paths" in data:
                    return data
        except (OSError, yaml.YAMLError):
            pass
    request = urllib.request.Request(SPEC_URL, headers={"User-Agent": "tailscale-api-skill"})
    with urllib.request.urlopen(request, timeout=60) as response:
        raw = response.read()
    spec = yaml.safe_load(raw)
    try:
        cached.parent.mkdir(parents=True, exist_ok=True)
        tmp = cached.with_name(f"{cached.name}.{os.getpid()}.tmp")
        tmp.write_bytes(raw)
        os.replace(tmp, cached)
    except OSError:
        pass
    return spec


def resolve(node, spec: dict, seen: tuple[str, ...] = ()):
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/"):
            if ref in seen:
                return {"$ref": ref, "note": "recursive"}
            target = spec
            for part in ref[2:].split("/"):
                target = target[part]
            merged = {**target, **{k: v for k, v in node.items() if k != "$ref"}}
            return resolve(merged, spec, seen + (ref,))
        return {key: resolve(value, spec, seen) for key, value in node.items()}
    if isinstance(node, list):
        return [resolve(item, spec, seen) for item in node]
    return node


def normalize(path: str) -> list[str]:
    path = path.split("?", 1)[0]
    if path.startswith("/api/v2"):
        path = path[len("/api/v2"):]
    return [segment for segment in path.split("/") if segment]


def find(spec: dict, method: str, path: str) -> tuple[str, dict]:
    """Match a template or concrete path; prefer the template with the most literal segments."""
    wanted = normalize(path)
    best = None
    for template, operations in spec["paths"].items():
        parts = normalize(template)
        if len(parts) != len(wanted) or method not in operations:
            continue
        literal = 0
        for part, segment in zip(parts, wanted):
            if part == segment:
                literal += 1
            elif not (part.startswith("{") and part.endswith("}")):
                break
        else:
            if best is None or literal > best[0]:
                best = (literal, template, operations[method])
    if best is None:
        raise SystemExit(f"no operation matches {method.upper()} {path}; run: list {wanted[-1] if wanted else ''}")
    return best[1], best[2]


def command_list(spec: dict, text: str | None) -> None:
    needle = (text or "").lower()
    for template, operations in spec["paths"].items():
        for method in METHODS:
            operation = operations.get(method)
            if not operation:
                continue
            line = f"{method.upper()} {template} | {','.join(operation.get('tags', []))} | {operation.get('summary', '')}"
            if needle in line.lower():
                print(line)


def command_show(spec: dict, method: str, path: str) -> None:
    template, operation = find(spec, method.lower(), path)
    operation = resolve(operation, spec)
    shared = resolve(spec["paths"][template].get("parameters", []), spec)
    result = {
        "operation": f"{method.upper()} {template}",
        "summary": operation.get("summary"),
        "description": operation.get("description"),
        "parameters": shared + operation.get("parameters", []),
        "requestBody": operation.get("requestBody"),
        "responses": operation.get("responses"),
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--refresh", action="store_true", help="ignore the local cache and fetch the live spec")
    commands = parser.add_subparsers(dest="command", required=True)
    list_parser = commands.add_parser("list", help="list operations, optionally filtered by text")
    list_parser.add_argument("text", nargs="?")
    show_parser = commands.add_parser("show", help="show one operation with $ref resolved")
    show_parser.add_argument("method")
    show_parser.add_argument("path")
    args = parser.parse_args()

    try:
        spec = load_spec(refresh=args.refresh)
    except Exception as error:  # network or parse failure
        print(f"tailscale-spec: cannot load {SPEC_URL}: {error}", file=sys.stderr)
        return 2
    if args.command == "list":
        command_list(spec, args.text)
    else:
        command_show(spec, args.method, args.path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
