#!/usr/bin/env python3
"""Archive redacted seller business turns through the Data Platform API."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = yaml.safe_load((ROOT / "workspace.yaml").read_text(encoding="utf-8"))
TENANT_ID = WORKSPACE["tenant_id"]
ACCOUNT_ID = WORKSPACE["accounts"][0]["account_id"]
DEFAULT_URL = WORKSPACE["connections"]["data_platform"]["default_url"]
URL_ENV = WORKSPACE["connections"]["data_platform"]["url_env"]
DATA_PLATFORM_URL = os.environ.get(URL_ENV, DEFAULT_URL).rstrip("/")
HTTP = build_opener(ProxyHandler({}))

REDACTIONS = (
    (re.compile(r"(?i)(authorization\s*:\s*bearer\s+)[^\s]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)\b(token|api[_-]?key|secret|password)\s*[=:]\s*[^\s,;]+"), r"\1=[REDACTED]"),
    (re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I), "[REDACTED_EMAIL]"),
    (re.compile(r"(?<!\d)(?:\+7|8)[\s()-]*\d{3}[\s()-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}(?!\d)"), "[REDACTED_PHONE]"),
)


class ArchiveError(RuntimeError):
    pass


def redact(text: str) -> str:
    value = text.strip()
    for pattern, replacement in REDACTIONS:
        value = pattern.sub(replacement, value)
    if not value:
        raise ArchiveError("message is empty")
    return value


def api(method: str, path: str, payload: dict | None = None) -> object:
    body = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
    request = Request(
        f"{DATA_PLATFORM_URL}{path}",
        data=body,
        method=method,
        headers={"content-type": "application/json"} if body else {},
    )
    try:
        with HTTP.open(request, timeout=20) as response:
            return json.load(response)
    except (HTTPError, URLError, TimeoutError) as exc:
        raise ArchiveError(f"Data Platform request failed: {exc}") from exc


def threads() -> list[dict]:
    query = urlencode({"tenant_id": TENANT_ID, "account_id": ACCOUNT_ID, "limit": 500})
    result = api("GET", f"/business-history/threads?{query}")
    if not isinstance(result, list):
        raise ArchiveError("unexpected thread list response")
    return result


def get_or_create_thread(subject: str) -> str:
    normalized = subject.strip()
    matches = [item for item in threads() if item["subject"] == normalized and item["status"] == "open"]
    if matches:
        return str(matches[0]["thread_id"])
    result = api("POST", "/business-history/threads", {
        "tenant_id": TENANT_ID,
        "account_id": ACCOUNT_ID,
        "scope_type": "account",
        "subject": normalized,
        "created_by": "seller-workspace",
    })
    return str(result["thread_id"])


def add_message(
    thread_id: str,
    *,
    message_type: str,
    author_type: str,
    content: str,
    summary: str,
    source_ref: str,
    entity_refs: list[dict] | None = None,
) -> dict:
    result = api("POST", f"/business-history/threads/{thread_id}/messages", {
        "tenant_id": TENANT_ID,
        "account_id": ACCOUNT_ID,
        "message_type": message_type,
        "author_type": author_type,
        "occurred_at": datetime.now(UTC).isoformat(),
        "content": redact(content),
        "summary": summary[:5000],
        "entity_refs": entity_refs or [],
        "source_ref": source_ref,
        "redacted": True,
    })
    return dict(result)


def archive_turn(args: argparse.Namespace) -> dict:
    request_text = args.request_file.read_text(encoding="utf-8")
    answer_text = args.answer_file.read_text(encoding="utf-8")
    thread_id = get_or_create_thread(args.subject)
    owner = add_message(
        thread_id,
        message_type="question",
        author_type="owner",
        content=request_text,
        summary=args.request_summary or "Содержательный запрос владельца",
        source_ref=f"{args.source_ref}:request",
    )
    agent = add_message(
        thread_id,
        message_type="answer",
        author_type="agent",
        content=answer_text,
        summary=args.answer_summary or "Ответ агента на запрос владельца",
        source_ref=f"{args.source_ref}:answer",
        entity_refs=[{"message_id": owner["message_id"], "relation": "answers"}],
    )
    return {"thread_id": thread_id, "request": owner, "answer": agent}


def archive_feedback(args: argparse.Namespace) -> dict:
    feedback_text = args.feedback_file.read_text(encoding="utf-8")
    entity_refs = [{"feedback_verdict": args.verdict}]
    if args.target_message_id:
        entity_refs.append({"message_id": args.target_message_id, "relation": "evaluates"})
    message = add_message(
        args.thread_id,
        message_type="clarification",
        author_type="owner",
        content=feedback_text,
        summary=args.summary or f"Обратная связь владельца: {args.verdict}",
        source_ref=args.source_ref,
        entity_refs=entity_refs,
    )
    return {"thread_id": args.thread_id, "feedback": message}


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser()
    commands = result.add_subparsers(dest="command", required=True)
    turn = commands.add_parser("turn")
    turn.add_argument("--subject", required=True)
    turn.add_argument("--request-file", type=Path, required=True)
    turn.add_argument("--answer-file", type=Path, required=True)
    turn.add_argument("--source-ref", required=True)
    turn.add_argument("--request-summary")
    turn.add_argument("--answer-summary")
    feedback = commands.add_parser("feedback")
    feedback.add_argument("--thread-id", required=True)
    feedback.add_argument("--feedback-file", type=Path, required=True)
    feedback.add_argument("--source-ref", required=True)
    feedback.add_argument(
        "--verdict",
        choices=("helpful", "partly_helpful", "not_helpful", "incorrect"),
        required=True,
    )
    feedback.add_argument("--target-message-id", default="")
    feedback.add_argument("--summary")
    return result


def main() -> int:
    args = parser().parse_args()
    try:
        output = archive_turn(args) if args.command == "turn" else archive_feedback(args)
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 0
    except (ArchiveError, OSError, KeyError) as exc:
        print(f"business-chat: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
