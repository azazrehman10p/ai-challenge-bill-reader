import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT = Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(ROOT))
PKT = timezone(timedelta(hours=5))
RESULT_CHARS = 600

REDACTIONS = [
    (re.compile(re.escape(str(Path.home()))), "~"),
    (re.compile(rf"\b{re.escape(Path.home().name)}\b"), "[user]"),
    (re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), "[email]"),
    (re.compile(r"\b\d{5}-\d{7}-\d\b"), "[cnic]"),
    (re.compile(r"\b\d{12,}\b"), "[id]"),
]
CONTEXT = re.compile(r"<(ide_opened_file|ide_selection|system-reminder|local-command-caveat|task-notification)>.*?</\1>", re.S)
REJECTION = "The user provided the following reason for the rejection:"
PASTE = re.compile(r"</?pasted_content[^>]*>")
COMMAND = re.compile(r"<command-name>(.*?)</command-name>.*?(?:<command-args>(.*?)</command-args>)?", re.S)


def clean(text: str) -> str:
    text = PASTE.sub("", CONTEXT.sub("", text))
    for rx, repl in REDACTIONS:
        text = rx.sub(repl, text)
    return text.strip()


def when(entry: dict) -> str:
    ts = entry.get("timestamp")
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(PKT).strftime("%Y-%m-%d %H:%M PKT") if ts else ""


def blocks_text(content) -> tuple[str, bool]:
    if isinstance(content, str):
        return content, False
    texts = [b.get("text", "") for b in content if b.get("type") == "text"]
    return "\n".join(texts), any(b.get("type") == "image" for b in content)


def human_prompt(entry: dict) -> str | None:
    if entry.get("type") == "attachment":
        att = entry.get("attachment", {})
        if att.get("type") != "queued_command" or not att.get("humanTurn"):
            return None
        text, image = blocks_text(att.get("prompt", ""))
    elif entry.get("type") == "user" and not entry.get("isMeta") and not entry.get("isCompactSummary"):
        content = entry["message"]["content"]
        results = [b for b in content if b.get("type") == "tool_result"] if isinstance(content, list) else []
        if results:
            return tool_reply(entry, results)
        text, image = blocks_text(content)
    else:
        return None
    if "<local-command-stdout>" in text:
        return None
    if m := COMMAND.search(text):
        return f"/{m.group(1).lstrip('/')} {m.group(2) or ''}".strip()
    text = clean(text)
    if image:
        text = f"[image attached]\n{text}".strip()
    return text or None


def tool_reply(entry: dict, results: list[dict]) -> str | None:
    reply = entry.get("toolUseResult")
    if isinstance(reply, dict) and reply.get("answers"):
        return "Answers to Claude's questions:\n\n" + "\n".join(
            f"- {clean(q)[:200]} → **{clean(a)}**" for q, a in reply["answers"].items()
        )
    text = result_text(results[0])
    if REJECTION in text:
        return f"(Rejected the proposed step) {text.split(REJECTION, 1)[1].strip()}"
    if text.startswith("User has approved your plan"):
        return "(Approved the plan)"
    return None


def tool_summary(block: dict) -> str:
    args = block.get("input", {})
    detail = args.get("description") or args.get("file_path") or args.get("command") or args.get("prompt") or ""
    return clean(f"{block.get('name')}: {str(detail).splitlines()[0] if detail else ''}")[:300]


def result_text(block: dict) -> str:
    content = block.get("content")
    if isinstance(content, list):
        content = "\n".join(x.get("text", "[image]") if x.get("type") == "text" else "[image]" for x in content)
    text = clean(str(content or ""))
    return text if len(text) <= RESULT_CHARS else text[:RESULT_CHARS] + " …[truncated]"


def render(path: Path, prompts: list[str], lines: list[str]) -> None:
    for raw in path.open(encoding="utf-8"):
        entry = json.loads(raw)
        if (prompt := human_prompt(entry)) is not None:
            prompts.append(f"### {when(entry)}\n\n{prompt}\n")
            lines.append(f"\n---\n\n## User · {when(entry)}\n\n{prompt}\n")
        elif entry.get("type") == "user" and entry.get("isCompactSummary"):
            summary, _ = blocks_text(entry["message"]["content"])
            lines.append(f"\n<details><summary>Context compaction summary</summary>\n\n{clean(summary)}\n\n</details>\n")
        elif entry.get("type") == "assistant":
            for block in entry["message"]["content"]:
                if block.get("type") == "text" and block["text"].strip():
                    lines.append(f"\n**Assistant:** {clean(block['text'])}\n")
                elif block.get("type") == "tool_use":
                    lines.append(f"- `{tool_summary(block)}`")
        elif entry.get("type") == "user" and isinstance(entry["message"]["content"], list):
            for block in entry["message"]["content"]:
                if block.get("type") == "tool_result" and (text := result_text(block)):
                    body = text.replace("```", "ʼʼʼ")
                    lines.append(f"\n  <details><summary>result</summary>\n\n```text\n{body}\n```\n\n  </details>\n")


def main() -> None:
    project = Path(sys.argv[1]) if len(sys.argv) > 1 else PROJECT
    sessions = sorted(project.glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    prompts: list[str] = []
    lines = [
        "# Development trajectory (Claude Code)\n",
        "Exported from the Claude Code session logs with `prompts/export_trajectory.py`. The export shows the user prompts, "
        "the assistant's visible messages, each tool call, truncated tool results and the context-compaction summaries. "
        "Internal reasoning, images and injected system context are left out. Personal identifiers are redacted.\n",
    ]
    for session in sessions:
        lines.append(f"\n# Session {session.stem}\n")
        render(session, prompts, lines)
        for agent in sorted((project / session.stem / "subagents").glob("*.jsonl")):
            lines.append(f"\n## Subagent {agent.stem}\n")
            render(agent, [], lines)
    out = ROOT / "prompts"
    (out / "trajectory.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    header = "# Coding-agent prompts\n\nEvery prompt sent to Claude Code (Claude Opus 5.5) while building the solution, in order. Times are PKT.\n\n"
    (out / "coding-agent-prompts.md").write_text(header + "\n".join(prompts), encoding="utf-8")
    print(f"{len(prompts)} prompts, {len(lines)} trajectory lines from {len(sessions)} session(s)")


if __name__ == "__main__":
    main()
