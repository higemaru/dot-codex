#!/usr/bin/env python3
"""Validate the portable parts of dot-codex without requiring Codex itself."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
errors = []

# 公開対象（.gitignore のホワイトリスト）だけを走査する。
# sessions/ や .tmp/ のような Codex の実行時データは対象外。
ROOT_FILES = ('AGENTS.md', 'README.md', 'config.sample.toml', 'hooks.json', 'skills-reference.md')
SCAN_ROOTS = ('rules', 'skills', 'templates', 'scripts', 'hooks')
SCAN_EXCLUDES = ('rules/private', 'skills/.system')
SCAN_SUFFIXES = {'.md', '.py', '.sh', '.toml', '.json'}


def parse_frontmatter(text):
    """SKILL.md 冒頭の --- ブロックを読む。1 行 key: value、クォートなしのみを想定。"""
    m = re.match(r'^---\n(.*?)\n---\n', text, re.S)
    if not m:
        return None
    data = {}
    for line in m.group(1).splitlines():
        if not line.strip():
            continue
        if ':' not in line:
            return None
        key, value = line.split(':', 1)
        data[key.strip()] = value.strip()
    return data


def scan_files():
    for name in ROOT_FILES:
        p = ROOT / name
        if p.is_file():
            yield p
    for root in SCAN_ROOTS:
        for p in (ROOT / root).rglob('*'):
            rel = p.relative_to(ROOT).as_posix()
            if any(rel == x or rel.startswith(x + '/') for x in SCAN_EXCLUDES):
                continue
            if p.is_file() and p.suffix in SCAN_SUFFIXES:
                yield p


if not (ROOT / 'AGENTS.md').is_file(): errors.append('AGENTS.md missing')
if not (ROOT / 'config.sample.toml').is_file(): errors.append('config.sample.toml missing')
if not (ROOT / 'hooks.json').is_file(): errors.append('hooks.json missing')

skills = sorted((ROOT / 'skills').glob('*/SKILL.md'))
for skill in skills:
    data = parse_frontmatter(skill.read_text())
    if data is None:
        errors.append(f'{skill}: invalid frontmatter')
        continue
    if set(data) - {'name', 'description'}:
        errors.append(f'{skill}: frontmatter must contain only name/description')
    if data.get('name') != skill.parent.name:
        errors.append(f'{skill}: name does not match directory')
    if not (skill.parent / 'agents' / 'openai.yaml').is_file():
        errors.append(f'{skill}: agents/openai.yaml missing')

for p in scan_files():
    if p == Path(__file__):
        continue
    text = p.read_text()
    for needle in ('~/.claude', 'CLAUDE.md', 'CLAUDE.local.md', 'context: fork', 'agent: Explore'):
        if needle in text:
            errors.append(f'{p}: contains {needle!r}')

if errors:
    print('FAILED')
    print('\n'.join(f'- {e}' for e in errors))
    sys.exit(1)
print(f'OK: {len(skills)} skills validated')
