#!/usr/bin/env python3
"""Extract bounded incident targets; suggest routes without fetching any URL."""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit, urlunsplit


def routes(prompt):
    targets, seen = [], set()
    for raw in re.findall(r"https://[^\s<>\"`]+", prompt):
        raw = raw.rstrip(".,;!)]}")
        try:
            value = urlsplit(raw)
            host = (value.hostname or "").lower()
            if value.username or value.password or value.port not in (None, 443):
                continue
        except ValueError:
            continue
        kind = None
        if host in {"jam.dev", "www.jam.dev"} and re.fullmatch(r"/c/[A-Za-z0-9_-]+/?", value.path):
            kind = "jam"
        elif host == "skytrade-hq.sentry.io" and value.path.startswith(("/issues/", "/explore/", "/performance/", "/traces/", "/insights/")):
            kind = "sentry"
        elif host == "sentry.io" and value.path.startswith("/organizations/skytrade-hq/"):
            remainder = value.path.removeprefix("/organizations/skytrade-hq/")
            if remainder.startswith(("issues/", "explore/", "performance/", "traces/", "insights/")):
                kind = "sentry"
        if not kind:
            continue
        url = urlunsplit(("https", host, value.path, "", ""))
        ids = {k: v[0] for k, v in parse_qs(value.query).items()
               if k in {"eventId", "event_id", "traceId", "trace_id", "project"}
               and len(v[0]) <= 128 and re.fullmatch(r"[A-Za-z0-9._-]+", v[0])}
        key = kind, url, json.dumps(ids, sort_keys=True)
        if key not in seen:
            targets.append({"skill": kind, "url": url, "identifiers": ids})
            seen.add(key)
    lower = prompt.lower()
    signals = {
        "bug": bool(re.search(r"\b(bug|error|exception|crash|failure|failed|broken)\b", lower)),
        "performance": bool(re.search(r"\b(slow|latency|performance|throughput|benchmark)\b", lower)),
        "design": bool(re.search(r"\b(architecture|redesign|refactor|migration|concurrency)\b", lower)),
        "coolify": "coolify" in lower,
        "database": bool(re.search(r"\b(database|postgres|postgresql|sql|read.only db)\b", lower)),
    }
    skills = [t["skill"] for t in targets]
    if signals["coolify"]:
        skills.append("coolify-logs")
    if signals["database"]:
        skills.append("digitalocean-db-readonly")
    return {"targets": targets, "signals": signals, "evidence_skills": list(dict.fromkeys(skills)),
            "note": "Suggestions only; confirm target/scope and actual MCP availability. No network requests made."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt-file", type=Path, required=True)
    args = parser.parse_args()
    value = args.prompt_file.read_text()
    if len(value) > 100000:
        parser.error("Use a focused task prompt of at most 100000 characters")
    print(json.dumps(routes(value), indent=2))


if __name__ == "__main__":
    main()
