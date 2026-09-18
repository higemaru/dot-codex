#!/usr/bin/env python3
"""
Codex の rollout JSONL を Markdown に変換する実験的なエクスポートスクリプト。

usage: python3 export-transcript.py <project_dir> [output_dir]
  project_dir: プロジェクトのルートディレクトリ
  output_dir:  出力先（省略時は project_dir/transcripts/）

Codex は ~/.codex/sessions/ 以下にセッションを保存します。rollout の先頭にある
session_meta が cwd と session_id を持っているので、それを読んで project_dir の
セッションだけを、古い順にすべて変換します。
"""

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# session_meta は rollout の先頭にしかない。全行走査せず、この行数だけ見る。
META_SCAN_LINES = 50

# 1 通目のユーザーメッセージには、Codex が合成した AGENTS.md と環境情報が
# 入っている。会話ではないので落とす。
SYNTHETIC_PREFIXES = (
    "# AGENTS.md instructions",
    "<INSTRUCTIONS>",
    "<environment_context>",
    "<user_instructions>",
)

# ツール呼び出しは本文を出さず、実行したことだけ残す（結果は省略）。
# 実データで確認できたのは custom_tool_call のみ。他は形式のゆらぎに備えたもの。
TOOL_CALL_TYPES = ("custom_tool_call", "function_call", "local_shell_call", "tool_call")


def iter_rollouts(codex_home: Path):
    sessions = codex_home / "sessions"
    if not sessions.is_dir():
        return []
    # ファイル名に日時が入っているので、パス順に並べれば古い順になる。
    return sorted(sessions.rglob("rollout-*.jsonl"))


def read_meta(rollout: Path):
    """rollout 先頭の session_meta から (cwd, session_id) を読む。無ければ (None, None)。"""
    try:
        with rollout.open(encoding="utf-8") as f:
            for i, line in enumerate(f):
                if i >= META_SCAN_LINES:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                payload = entry.get("payload", entry)
                if not isinstance(payload, dict):
                    continue
                cwd = payload.get("cwd") or payload.get("working_directory")
                if cwd:
                    return cwd, payload.get("session_id") or payload.get("id")
    except OSError:
        pass
    return None, None


def text_from_value(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        parts = [text_from_value(v) for v in value]
        return "\n".join(p for p in parts if p)
    if isinstance(value, dict):
        # Common Codex rollout shapes: {type: user_message, content: ...},
        # response items with text/content, and nested message objects.
        for key in ("text", "content", "message", "prompt", "last_assistant_message"):
            if key in value:
                text = text_from_value(value[key])
                if text:
                    return text
    return ""


def is_synthetic(text):
    return text.lstrip().startswith(SYNTHETIC_PREFIXES)


def message_texts(payload):
    """content を項目ごとに取り出し、合成ブロックを落として連結する。"""
    content = payload.get("content", payload) if isinstance(payload, dict) else payload
    items = content if isinstance(content, list) else [content]
    parts = []
    for item in items:
        text = text_from_value(item)
        if text and not is_synthetic(text):
            parts.append(text)
    return "\n".join(parts)


def role_and_text(entry):
    """Best-effort extraction across current and older rollout event shapes."""
    payload = entry.get("payload", entry)
    typ = payload.get("type") if isinstance(payload, dict) else None

    if typ in {"user_message", "user_input", "user"}:
        return "user", message_texts(payload)
    if typ in {"assistant_message", "assistant", "agent_message", "model_message"}:
        return "assistant", message_texts(payload)
    if typ in TOOL_CALL_TYPES:
        return "assistant", f"*[{payload.get('name') or 'tool'} を実行]*"

    # Some rollout records nest a message object.
    msg = payload.get("message") if isinstance(payload, dict) else None
    if isinstance(msg, dict):
        role = msg.get("role")
        if role in {"user", "assistant"}:
            return role, message_texts(msg)

    role = payload.get("role") if isinstance(payload, dict) else None
    if role in {"user", "assistant"}:
        return role, message_texts(payload)

    return None, ""


def timestamp(entry):
    payload = entry.get("payload", entry)
    raw = None
    if isinstance(entry, dict):
        raw = entry.get("timestamp") or entry.get("created_at")
    if raw is None and isinstance(payload, dict):
        raw = payload.get("timestamp") or payload.get("created_at")
    if not raw:
        return None
    try:
        if isinstance(raw, (int, float)):
            # Rollout timestamps are normally milliseconds when numeric.
            if raw > 10_000_000_000:
                raw /= 1000
            return datetime.fromtimestamp(raw, tz=timezone.utc).astimezone()
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00")).astimezone()
    except Exception:
        return None


def convert(rollout: Path):
    messages = []
    first_ts = None
    with rollout.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            role, text = role_and_text(entry)
            if role is None or not text:
                continue
            ts = timestamp(entry)
            if ts and first_ts is None:
                first_ts = ts
            messages.append((role, ts.strftime("%H:%M") if ts else "", text))

    if not messages:
        return None

    date_str = first_ts.strftime("%Y-%m-%d") if first_ts else datetime.now().strftime("%Y-%m-%d")
    lines = [f"# トランスクリプト {date_str}", ""]
    prev_role = None
    for role, ts, text in messages:
        # Codex は本文とツール呼び出しを別レコードに分ける。続けて同じ話者なら
        # 見出しを立て直さず、ひとつのブロックにまとめる。
        if role != prev_role:
            suffix = f" {ts}" if ts else ""
            lines += [f"## {'ユーザー' if role == 'user' else 'Codex'}{suffix}", ""]
        lines += [text, ""]
        prev_role = role
    return date_str, "\n".join(lines)


def main():
    if len(sys.argv) < 2:
        print(f"usage: {sys.argv[0]} <project_dir> [output_dir]", file=sys.stderr)
        raise SystemExit(1)

    project_dir = Path(sys.argv[1]).expanduser().resolve()
    output_dir = Path(sys.argv[2]).expanduser().resolve() if len(sys.argv) >= 3 else project_dir / "transcripts"
    output_dir.mkdir(parents=True, exist_ok=True)

    codex_home = Path(os.environ.get("CODEX_HOME", "~/.codex")).expanduser().resolve()
    rollouts = iter_rollouts(codex_home)
    if not rollouts:
        print(f"エラー: {codex_home / 'sessions'} に rollout JSONL が見つかりません", file=sys.stderr)
        raise SystemExit(1)

    # session_meta の cwd が project_dir と一致するセッションを、古い順にすべて変換する。
    saved = []
    for rollout in rollouts:
        cwd, session_id = read_meta(rollout)
        if not cwd:
            continue
        try:
            if Path(cwd).expanduser().resolve() != project_dir:
                continue
        except OSError:
            continue
        result = convert(rollout)
        if not result:
            continue
        date_str, md = result
        short_id = session_id[:8] if session_id else "session"
        out_path = output_dir / f"{date_str}_{short_id}.md"
        out_path.write_text(md, encoding="utf-8")
        saved.append(out_path)
        print(f"保存: {out_path}")

    if not saved:
        print(f"エラー: {project_dir} に対応する会話を {codex_home / 'sessions'} から見つけられませんでした", file=sys.stderr)
        raise SystemExit(1)

    print(f"\n{len(saved)} 件のトランスクリプトを {output_dir} に保存しました")


if __name__ == "__main__":
    main()
