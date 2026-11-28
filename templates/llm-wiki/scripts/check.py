#!/usr/bin/env python3
"""LLM Wiki の決定的な検査（報告のみ。ファイルは書き換えない）。

使い方（プロジェクトのルートで）:
    python3 -I scripts/check.py

終了コード: 問題がなければ 0、あれば 1。
検査の項目は、llm-wiki-workflow.md の「セルフチェック」と「lint」に対応する。
標準ライブラリだけを使う。ファイル名の比較は、NFC に揃える。
"""
import json
import os
import re
import sys
import unicodedata
from urllib.parse import unquote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TYPES = {"sources": "source", "concepts": "concept", "entities": "entity"}
STATUSES = {"draft", "reviewed"}
REQUIRED = ["title", "type", "date", "lastmod", "tags", "description", "sources", "status"]
LOG_KINDS = {"ingest", "query", "lint", "lint-all", "schema", "init"}
CJK = r"\u3040-\u30ff\u4e00-\u9fff"  # ひらがな・カタカナ、漢字
TEXT_EXTS = {".md", ".markdown", ".txt"}


def nfc(s):
    return unicodedata.normalize("NFC", s)


problems = []
notices = []  # 問題ではないが、機械では確かめられなかったもの（終了コードに影響しない）


def report(kind, where, detail=""):
    problems.append(f"{kind}: {where}" + (f" — {detail}" if detail else ""))


def notice(kind, where, detail=""):
    notices.append(f"{kind}: {where}" + (f" — {detail}" if detail else ""))


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def split_frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None, text
    return m.group(1), text[m.end():]


def strip_notation(s):
    """引用の照合用。全角と半角を揃え（NFKC）、強調の記号とリンクの記法、空白と改行を除く。"""
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("\\_", "").replace("\\*", "")
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = s.replace("*", "").replace("_", "")
    return re.sub(r"\s+", "", s)


# ---- 読み込み ----
raw_dir = os.path.join(ROOT, "raw")
raws = {nfc(f) for f in os.listdir(raw_dir) if not f.startswith(".") and os.path.isfile(os.path.join(raw_dir, f))}

pages = {}
for d in TYPES:
    dd = os.path.join(ROOT, "wiki", d)
    if not os.path.isdir(dd):
        continue
    for f in sorted(os.listdir(dd)):
        if f.endswith(".md"):
            pages[f"wiki/{d}/{f}"] = read(f"wiki/{d}/{f}")

index_text = read("index.md")
index_lines = index_text.splitlines()

inbound = {p: 0 for p in pages}
ingested = set()

# ---- ページごとの検査 ----
for path, text in pages.items():
    d = path.split("/")[1]
    fm, body = split_frontmatter(text)
    if fm is None:
        report("frontmatter なし", path)
        continue
    keys = set(re.findall(r"^([A-Za-z_]+):", fm, re.M))
    for k in REQUIRED:
        if k not in keys:
            report("frontmatter の欠け", path, k)
    m = re.search(r"^type: (\S+)", fm, re.M)
    if m and m.group(1) != TYPES[d]:
        report("type が置き場と違う", path, f"{m.group(1)}（期待: {TYPES[d]}）")
    m = re.search(r"^status: (\S+)", fm, re.M)
    if m and m.group(1) not in STATUSES:
        report("status の値", path, m.group(1))
    if TYPES[d] == "source":
        if "fetched" not in keys:
            report("source ページに fetched がない", path)
        if "url" not in keys and "origin" not in keys:
            report("source ページに url も origin もない", path)

    # sources のパス
    src = []
    m = re.search(r"^sources: (\[.*\])$", fm, re.M)
    if m:
        try:
            src = json.loads(m.group(1))
        except json.JSONDecodeError:
            report("sources が JSON として読めない", path)
    for s in src:
        name = nfc(s.split("/", 1)[1]) if "/" in s else nfc(s)
        if not s.startswith("raw/") or name not in raws:
            report("sources のパス切れ", path, s)
        else:
            ingested.add(name)

    # description と index.md
    m = re.search(r'^description: "(.*)"$', fm, re.M)
    desc = m.group(1) if m else None
    lines = [l for l in index_lines if f"({path})" in l]
    if not lines:
        report("index.md にない", path)
    elif desc is not None and not lines[0].endswith(" — " + desc):
        report("description と index.md のずれ", path)

    # リンク
    code_free = re.sub(r"```.*?```", "", body, flags=re.S)
    code_free = re.sub(r"`[^`\n]*`", "", code_free)
    for lk in re.findall(r"\]\(([^)\s]+)\)", code_free):
        if lk.startswith(("http://", "https://", "mailto:", "#")):
            continue
        target = lk.split("#")[0]
        if not target:
            continue
        full = os.path.normpath(os.path.join(ROOT, os.path.dirname(path), unquote(target)))
        rel = nfc(os.path.relpath(full, ROOT))
        if rel.startswith("raw/"):
            report("raw へのリンク（url にする）", path, lk[:70])
        elif not os.path.exists(full):
            report("リンク切れ", path, lk)
        elif rel in inbound:
            inbound[rel] += 1

    # 全角と半角数字のスペース（コード、引用ブロック、raw へのリンクは除く）
    in_code = False
    for line in body.splitlines():
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code or line.lstrip().startswith(">"):
            continue
        l2 = re.sub(r"`[^`]*`", "", line)
        l2 = re.sub(r"\[[^\]]*\]\([^)]*raw[^)]*\)", "", l2)
        l2 = re.sub(r"\]\([^)]*\)", "]", l2)
        if re.search(rf"[{CJK}][0-9]|[0-9][{CJK}]", l2):
            report("全角と半角数字の間にスペースがない", path, line.strip()[:70])

    # 引用の照合（markdown の出典と照合する。PDF など、テキストでない出典は照合できないので、注意に出す）
    quotes = [l for l in body.splitlines() if l.lstrip().startswith(">")]
    cited = [r for r in raws if any(nfc(s.split("/", 1)[-1]) == r for s in src)]
    text_cited = [r for r in cited if os.path.splitext(r)[1].lower() in TEXT_EXTS]
    has_non_text = len(text_cited) != len(cited)
    if quotes:
        corpus = "\n".join(
            strip_notation(open(os.path.join(raw_dir, r), encoding="utf-8").read())
            for r in text_cited
        )
        for q in quotes:
            qt = strip_notation(re.sub(r"^\s*>\s?", "", q))
            if not qt or qt in corpus:
                continue
            if has_non_text:
                notice("PDF などの出典があるため、スクリプトでは照合できない引用", path, qt[:70])
            else:
                report("引用が出典の raw にない（候補。読んで判断する）", path, qt[:70])

    # メールアドレス
    for em in re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", body):
        report("メールアドレスらしきもの", path, em)

# ---- 全体の検査 ----
for p, c in inbound.items():
    if c == 0 and f"({p})" not in index_text:
        report("孤立ページ", p)

for r in sorted(raws - ingested):
    report("未取り込みの raw", r)

for lk in re.findall(r"\]\(([^)\s]+\.md)\)", index_text):
    if not os.path.exists(os.path.join(ROOT, lk)):
        report("index.md のリンク切れ", lk)

for h in re.findall(r"^## \[(.*)$", read("log.md"), re.M):
    m = re.match(r"(\d{4}-\d{2}-\d{2})\] (\S+) \| ", h)
    if not m or m.group(2) not in LOG_KINDS:
        report("log.md の見出しの形", h[:60])

print(f"ページ {len(pages)}、raw {len(raws)}、問題 {len(problems)} 件、注意 {len(notices)} 件")
for p in problems:
    print("-", p)
if notices:
    print("注意（読んで判断する）:")
    for n in notices:
        print("-", n)
sys.exit(1 if problems else 0)
