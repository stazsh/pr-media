#!/usr/bin/env python3
"""tsdump: dump Frappe Cloud Troubleshoot chats to a Markdown file, and print it.

Reads through frappectl (read-only), so it needs a frappectl profile that can read
Troubleshoot Conversation, Troubleshoot Message and Team.

  tsdump [HOURS] [--full] [--team TEAM] [--profile PROFILE] [--out-dir DIR]

HOURS: chats active in the last HOURS (default 5; 0 for all), shown whole, latest first.
Default output: the conversation and every tool call with its arguments. --full adds the
tool results. Opens the file in less (arrows, /search, q to quit) when run in a terminal, and
prints its path; --no-pager or a pipe prints the path, the counts, then the file.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

ROW_LIMIT = 100000
CHUNK = 40  # conversations per message query, to keep the filter short
SEPARATOR = "\n" + "=" * 80 + "\n\n"
CONVERSATION_FIELDS = "name,title,team,user,status,resource_type,resource,allow_database_queries,creation,modified"
MESSAGE_FIELDS = "name,conversation,role,message,discarded,input_tokens,output_tokens,cost,creation"


def frappectl_list(profile: str, doctype: str, filters: list, fields: str, order_by: str) -> list[dict]:
	command = ["frappectl", "-s", profile, "--json", "doc", "list", doctype, "--filters-json", json.dumps(filters)]
	# --all stops at 200 rows, so ask for one big page and fail if it fills up
	command += ["--fields", fields, "--order-by", order_by, "--limit", str(ROW_LIMIT)]
	try:
		result = subprocess.run(command, capture_output=True, text=True)
	except FileNotFoundError:
		sys.exit("tsdump: frappectl isn't installed or isn't on PATH.")
	if result.returncode != 0:
		sys.exit(f"tsdump: frappectl failed for {doctype}: {result.stderr.strip()[-500:]}")
	rows = json.loads(result.stdout or "[]")
	if len(rows) >= ROW_LIMIT:
		sys.exit(f"tsdump: {doctype} hit the {ROW_LIMIT}-row limit; use fewer hours or --team.")
	return rows


def team_owners(profile: str, conversations: list[dict]) -> dict[str, str]:
	"""Each team's owner's email; a team's id is a random string."""
	ids = sorted({chat["team"] for chat in conversations if chat.get("team")})
	rows = frappectl_list(profile, "Team", [["name", "in", ids]], "name,user", "name asc") if ids else []
	return {row["name"]: row.get("user") or row["name"] for row in rows}


def render(conversations: list[dict], messages: list[dict], owners: dict, args: argparse.Namespace) -> str:
	by_chat: dict[str, list[dict]] = {}
	for row in messages:
		by_chat.setdefault(row["conversation"], []).append(row)
	chats, grand_total = [], 0.0
	for chat in conversations:
		rows = sorted(by_chat.get(chat["name"], []), key=lambda r: r["creation"])
		total = sum(r.get("cost") or 0 for r in rows)
		grand_total += total
		calls: Counter = Counter()
		body = chat_messages(rows, calls, args.full, args.max_result_chars)
		used = ", ".join(f"{name} ×{count}" for name, count in calls.most_common()) or "none"
		chats.append("".join([chat_header(chat, total, owners), *body, f"- **Tools:** {sum(calls.values())}: {used}\n"]))
	window = f"last {args.hours:g} h" if args.hours else "all time"
	kind = "with tool results" if args.full else "no tool results"
	head = f"# Troubleshoot chats ({kind}): {len(conversations)} chats | ${grand_total:.4f} | {window}"
	head += f" | team {args.team}" if args.team else ""
	head += f" | dumped {datetime.now():%Y-%m-%d %H:%M}\n"
	return head + SEPARATOR + SEPARATOR.join(chats)


def chat_header(chat: dict, total: float, owners: dict) -> str:
	resource = f"{chat.get('resource_type') or ''} {chat.get('resource') or ''}".strip() or "no resource"
	database = "DB on" if chat.get("allow_database_queries") else "DB off"
	started, last = str(chat.get("creation") or "")[:16], str(chat.get("modified") or "")[11:16]
	owner = owners.get(chat.get("team"), chat.get("team"))
	return (
		f"## {chat.get('title') or '(no title)'}\n"
		f"{chat['name']} · {chat.get('status')} · {chat.get('user')} · team owner {owner} · {resource} · "
		f"{database} · {started} → {last} · ${total:.5f}\n\n"
	)


def chat_messages(rows: list[dict], calls: Counter, full: bool, max_chars: int) -> list[str]:
	out, round_number = [], 0
	results = tool_results(rows) if full else {}
	for row in rows:
		if row["role"] == "tool":
			continue
		message = json.loads(row.get("message") or "{}")
		blocks = [b for b in blocks_of(message) if b.get("type") != "tool_result"]
		if row["role"] == "user":
			text = " ".join(b.get("text") or "" for b in blocks if b.get("type") == "text").strip()
			if text:
				out.append(f"- **Q:** {' '.join(text.split())}\n")
			continue
		round_number += 1
		tokens = f"{(row.get('input_tokens') or 0) / 1000:.1f}k in / {row.get('output_tokens') or 0} out"
		out.append(f"- R{round_number} ({tokens}{', discarded' if row.get('discarded') else ''})\n")
		for block in blocks:
			if block.get("type") == "tool_use":
				calls[block.get("name")] += 1
				out.append(call_line(block))
				if full and block.get("id") in results:
					out.append(result_block(results[block["id"]], max_chars))
			elif block.get("type") == "text" and (block.get("text") or "").strip():
				# The reply keeps its lines, so its tables and lists still read
				out.append("".join(f"  > {line}\n" for line in block["text"].strip().splitlines()))
	return out


def blocks_of(message: dict) -> list[dict]:
	"""OpenAI keeps text in content and calls in tool_calls; Anthropic keeps both as content blocks."""
	content = message.get("content")
	blocks = list(content) if isinstance(content, list) else ([{"type": "text", "text": content}] if content else [])
	for call in message.get("tool_calls") or []:
		function = call.get("function") or {}
		blocks.append({"type": "tool_use", "id": call.get("id"), "name": function.get("name"), "input": function.get("arguments")})
	return blocks


def tool_results(rows: list[dict]) -> dict:
	"""Each tool call's result, by call id, from OpenAI tool messages and Anthropic tool_result blocks."""
	results = {}
	for row in rows:
		message = json.loads(row.get("message") or "{}")
		if row["role"] == "tool":
			results[message.get("tool_call_id")] = message.get("content")
		for block in message.get("content") if isinstance(message.get("content"), list) else []:
			if block.get("type") == "tool_result":
				results[block.get("tool_use_id")] = block.get("content")
	return results


def call_line(block: dict) -> str:
	arguments = block.get("input")
	if not isinstance(arguments, str):
		arguments = json.dumps(arguments, ensure_ascii=False)
	return f"  - `{block.get('name')}` {arguments}\n"


def result_block(result, max_chars: int) -> str:
	if not isinstance(result, str):
		result = json.dumps(result, ensure_ascii=False, indent=1)
	cut = ""
	if len(result) > max_chars:
		cut = f"\n… cut, {len(result) - max_chars} more characters"
		result = result[:max_chars]
	indented = "".join(f"    {line}\n" for line in f"{result}{cut}".splitlines())
	return f"    ```\n{indented}    ```\n"


def main():
	parser = argparse.ArgumentParser(prog="tsdump", description="Dump Frappe Cloud Troubleshoot chats to Markdown.")
	parser.add_argument("hours", nargs="?", type=float, default=5, help="chats active in the last HOURS; 0 for all")
	parser.add_argument("--full", action="store_true", help="add each tool call's result")
	parser.add_argument("--team", help="only this team's chats (the team's id)")
	parser.add_argument("--profile", default=os.environ.get("TSDUMP_PROFILE", "cloud-prod"))
	parser.add_argument("--out-dir", default=os.environ.get("TSDUMP_DIR", "~/troubleshoot-dumps"))
	parser.add_argument("--max-result-chars", type=int, default=4000)
	parser.add_argument("--no-pager", action="store_true", help="print the dump instead of opening it in less")
	args = parser.parse_args()

	filters = []
	if args.hours:
		since = datetime.now() - timedelta(hours=args.hours)
		filters.append(["modified", ">", since.strftime("%Y-%m-%d %H:%M:%S")])
	if args.team:
		filters.append(["team", "=", args.team])
	conversations = frappectl_list(args.profile, "Troubleshoot Conversation", filters, CONVERSATION_FIELDS, "modified desc")
	names = [chat["name"] for chat in conversations]
	messages = []
	for start in range(0, len(names), CHUNK):
		chunk = names[start : start + CHUNK]
		messages += frappectl_list(args.profile, "Troubleshoot Message", [["conversation", "in", chunk]], MESSAGE_FIELDS, "creation asc")

	text = render(conversations, messages, team_owners(args.profile, conversations), args)
	folder = Path(args.out_dir).expanduser()
	folder.mkdir(parents=True, exist_ok=True)
	path = folder / f"troubleshoot-{'full' if args.full else 'lite'}-{datetime.now():%Y%m%d-%H%M%S}.md"
	path.write_text(text)
	calls = sum(1 for m in messages if m["role"] == "tool")
	show(path, f"{len(conversations)} chats, {calls} tool calls", text, args.no_pager)


def show(path: Path, counts: str, text: str, no_pager: bool):
	"""Open the dump in a pager in a terminal, then print its path, so it stays on screen."""
	pager = shlex.split(os.environ.get("TSDUMP_PAGER", "less -R -i -M"))
	if no_pager or not sys.stdout.isatty() or not shutil.which(pager[0]):
		print(f"{path}\n{counts}\n")
		print(text)
		return
	env = {**os.environ, "LESSCHARSET": os.environ.get("LESSCHARSET", "utf-8")}
	try:
		subprocess.run([*pager, str(path)], env=env)
	except KeyboardInterrupt:
		pass
	print(f"{path}\n{counts}")


if __name__ == "__main__":
	main()
