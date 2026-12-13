#!/usr/bin/env python3
"""Validate the reachable local Markdown navigation, not model understanding."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

BRIEF = re.compile(r'<!-- yunshu-summary:([0-9a-f]{64}) -->\n(.*?)\n<!-- /yunshu-summary -->(?:\n)?', re.S)
NAMING = re.compile(r'<!-- yunshu-naming:([0-9a-f]{64}) -->')
CLI_BLOCK = re.compile(r'<!-- yunshu-cli:begin -->\n(.*?)\n<!-- yunshu-cli:end -->', re.S)
def contract_check(root):
    """The naming contract in code and the one in prose must not drift apart."""
    errors = []
    spec = importlib.util.spec_from_file_location('naming', root / 'scripts' / 'naming.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    document = root / 'references' / 'naming.md'
    if not document.is_file():
        return ['references/naming.md: missing contract document'], module
    match = NAMING.search(document.read_text(encoding='utf-8-sig'))
    signature = module.signature()
    if not match:
        errors.append('references/naming.md: missing yunshu-naming signature line')
    elif match.group(1) != signature:
        errors.append(f'references/naming.md: contract signature {match.group(1)[:12]} != naming.py {signature[:12]}')
    for token in (list(module.EVIDENCE_KINDS) + list(module.PHASES) + list(module.ROLES)
                  + list(module.RESUME_FIELDS)):
        if token not in document.read_text(encoding='utf-8-sig'):
            errors.append(f'references/naming.md: contract token missing from prose: {token}')
    return errors, module


def command_surface(root):
    """The real command paths and their usage lines, read from the parser, not from prose."""
    groups = {}
    for action in _parser(root)._actions:
        if not isinstance(action, argparse._SubParsersAction):
            continue
        for name, group in action.choices.items():
            children = {}
            for child in group._actions:
                if isinstance(child, argparse._SubParsersAction):
                    children = dict(child.choices)
            groups[name] = {"group": group, "children": children}
    return groups


def usage_line(name, entry):
    """Use executable help for groups; never emit shell pipes as alternatives."""
    head = f'python -X utf8 scripts/yunshu.py {name}'
    if entry['children']:
        return head + ' --help'
    parts = [head]
    for action in entry['group']._actions:
        if isinstance(action, argparse._SubParsersAction) or action.dest in ('help', 'function', 'action', 'initial_phase', 'fork_to', 'diagnostic'):
            continue
        if not action.option_strings:
            parts.append(action.metavar or action.dest.upper())
            continue
        flag = action.option_strings[-1]
        token = flag if isinstance(action, (argparse._StoreTrueAction, argparse._StoreFalseAction)) else f'{flag} {action.metavar or action.dest.upper()}'
        parts.append(token if action.required else f'[{token}]')
    return ' '.join(parts)


_PARSERS = {}


def _parser(root):
    """Load the real parser once; a document cannot invent a command the CLI does not have."""
    key = root.resolve()
    if key not in _PARSERS:
        spec = importlib.util.spec_from_file_location('yunshu_cli', root / 'scripts' / 'yunshu.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _PARSERS[key] = module.parser()
    return _PARSERS[key]


def cli_block(root):
    groups = command_surface(root)
    lines = ['本次可用命令，由 argparse 生成，勿手改：', '', "```text"]
    for name in sorted(groups):
        lines.append(usage_line(name, groups[name]))
    lines += ["```", '']
    return '\n'.join(lines)


def cli_check(root):
    """The generated block must match the parser, and no document may name a command that moved."""
    document = root / 'references' / 'runtime.md'
    errors = []
    if not document.is_file():
        return ['references/runtime.md: missing command reference']
    text = document.read_text(encoding='utf-8-sig').replace('\r\n', '\n')
    match = CLI_BLOCK.search(text)
    expected = cli_block(root)
    if not match:
        errors.append('references/runtime.md: missing yunshu-cli block')
    elif match.group(1).strip() != expected.strip():
        errors.append('references/runtime.md: generated command block is stale; run --sync')
    surface = command_surface(root)
    pattern = re.compile(r'yunshu\.py\s+([a-z][a-z-]*)(?:\s+([a-z][a-z-]*))?')
    for path in sorted(root.rglob('*.md')):
        if {'.git', '__pycache__', 'node_modules', '.venv', 'backups', 'tmp'} & set(path.relative_to(root).parts):
            continue
        for number, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
            for group, child in pattern.findall(line):
                if group not in surface:
                    errors.append(f'{path.relative_to(root).as_posix()}:{number}: unknown command group: {group}')
                    continue
                children = surface[group]['children']
                if children and child and child not in children:
                    errors.append(f'{path.relative_to(root).as_posix()}:{number}: unknown subcommand: {group} {child}')
    return errors

def sync_generated(root):
    """Refresh generated CLI text only; content changes must leave briefs stale."""
    changed = []
    for path in sorted(root.rglob('*.md')):
        if {'.git', '__pycache__', 'node_modules', '.venv', 'backups', 'tmp'} & set(path.relative_to(root).parts):
            continue
        text = path.read_text(encoding='utf-8-sig').replace('\r\n', '\n')
        rebuilt = text
        if CLI_BLOCK.search(rebuilt) and CLI_BLOCK.search(rebuilt).group(1).strip() != cli_block(root).strip():
            rebuilt = CLI_BLOCK.sub(lambda _: '<!-- yunshu-cli:begin -->\n' + cli_block(root) + '\n<!-- yunshu-cli:end -->', rebuilt)
        if rebuilt != text:
            path.write_text(rebuilt, encoding='utf-8', newline='\n')
            changed.append(path.relative_to(root).as_posix())
    return changed


def brief_coverage(root):
    errors = []
    counts = dict(total=0, current=0, missing=0, stale=0, malformed=0)
    for path in sorted(root.rglob('*.md')):
        if {'.git', '__pycache__', 'node_modules', '.venv', 'backups', 'tmp'} & set(path.relative_to(root).parts):
            continue
        counts['total'] += 1
        text = path.read_text(encoding='utf-8-sig').replace('\r\n', '\n')
        matches = list(BRIEF.finditer(text))
        if not matches and '<!-- yunshu-summary:' not in text:
            status = 'missing'
        elif len(matches) != 1 or text.count('<!-- yunshu-summary:') != 1 or text.count('<!-- /yunshu-summary -->') != 1 or not matches[0].group(2).strip():
            status = 'malformed'
        else:
            digest = hashlib.sha256(BRIEF.sub('', text).strip().encode('utf-8')).hexdigest()
            status = 'current' if matches[0].group(1) == digest else 'stale'
            front = re.match(r'\A---\n.*?\n---(?:\n|$)', text, re.S)
            if path.name == 'SKILL.md' and (not front or matches[0].start() < front.end()):
                status = 'malformed'
        counts[status] += 1
        if status != 'current': errors.append(f'{path.relative_to(root).as_posix()}: brief {status}')
    return counts, errors


def validate(root: Path) -> dict:
    entry = root / "SKILL.md"
    errors, visited, queue = [], set(), [entry]
    links = external = 0
    while queue:
        path = queue.pop()
        if path in visited:
            continue
        visited.add(path)
        if not path.is_file():
            errors.append(f"Missing entry: {path.name}")
            continue
        text = path.read_text(encoding="utf-8-sig")
        if path.name == "SKILL.md":
            front = re.match(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)", text, re.S)
            if not front:
                errors.append(f"{path.relative_to(root)}: missing frontmatter")
            else:
                for field in ("name", "description"):
                    if not re.search(rf"^{field}:\s*\S+", front.group(1), re.M):
                        errors.append(f"{path.relative_to(root)}: missing {field}")
        # Templates contain example links and placeholders inside fences.
        body = re.sub(r"^```[^\n]*\n.*?^```\s*$", "", text, flags=re.M | re.S)
        for match in re.finditer(r"(?<!!)\[[^\]\n]+\]\(([^)\n]+)\)", body):
            raw = match.group(1).strip().split(' "', 1)[0].strip("<>")
            if not raw or raw.startswith("#"):
                continue
            url = urlsplit(raw)
            if url.scheme or raw.startswith("//"):
                external += 1
                continue
            relative = unquote(url.path)
            target = (path.parent / relative).resolve()
            links += 1
            label = str(path.relative_to(root))
            if not target.is_relative_to(root):
                errors.append(f"{label}: link escapes skill root: {raw}")
            elif not target.exists():
                errors.append(f"{label}: missing target: {raw}")
            elif target.suffix.lower() == ".md":
                queue.append(target)
    briefs, brief_errors = brief_coverage(root)
    errors.extend(brief_errors)
    contract_errors, _ = contract_check(root)
    errors.extend(contract_errors)
    errors.extend(cli_check(root))
    return {"ok": not errors, "briefs": briefs, "markdown_scanned": len(visited), "navigation_links": links,
            "external_links_not_fetched": external, "errors": errors,
            "coverage": "Reachable navigation, SKILL frontmatter, one brief per packaged Markdown file, and the naming contract signature; no semantic accuracy, external URL, asset quality or model behavior assertion."}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--sync", "--fix-briefs", dest="sync", action="store_true",
                        help="Refresh the generated CLI block only, then validate; never certify stale briefs or contract prose without review")
    args = parser.parse_args()
    try:
        changed = sync_generated(args.root.resolve()) if args.sync else []
        result = validate(args.root.resolve())
        if args.sync:
            result["changed"] = changed
    except (OSError, UnicodeError, ValueError) as exc:
        result = {"ok": False, "errors": [str(exc)]}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
