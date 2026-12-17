"""Three small, rebuildable views over the original task snapshots."""
from pathlib import Path
import hashlib
import os
import re
import tempfile
from urllib.parse import quote

GROUPS = {'planned': '计划完成', 'pending': '待完成', 'completed': '已完成'}


def contract(core):
    """One source of truth for folder names; local copies must not drift."""
    naming = getattr(core, 'NAMING', None)
    if naming is None:
        return None
    core.require(dict(naming.GROUPS) == GROUPS, 'Task board folders drifted from the naming contract.')
    return naming


def inspect(root, core, project=None, selected=None, *, own_lock=False, locked_task=None, heads=None):
    core.require(root.is_dir(), 'Project root must already exist.')
    core.require(own_lock or not (core.child(root, '.yunshu') / '.yunshu.lock').exists(),
                 'State is locked; retry after the current writer finishes.')
    names = contract(core)
    groups = {key: [] for key in GROUPS}
    errors = []
    feedback = []
    directory = core.child(root, '.yunshu/tasks')
    for folder in sorted(directory.iterdir()) if directory.exists() else []:
        if not folder.is_dir():
            continue
        try:
            target = core.task_dir(root, folder.name)
            owned = own_lock and folder.name == locked_task
            core.require(owned or not (target / '.yunshu.lock').exists(), 'Task is locked.')
            before = [p.name for p in core.snapshot_files(target)]
            history = core.snapshots(root, folder.name)
            state = history[-1]
            core.require(before == [p.name for p in core.snapshot_files(target)] and
                         (owned or not (target / '.yunshu.lock').exists()), 'Task changed during inspection; reread.')
            if project and state['project'] != project:
                continue
            phase = state['phase']
            core.require(phase in core.PHASES, 'Unknown task phase.')
            group = 'planned' if phase == 'queued' else 'completed' if phase == 'done' else 'pending'
            row = {k: state[k] for k in ('task', 'project', 'goal', 'phase', 'snapshot', 'next_action', 'created_at')}
            row.update(summary=state['summary'], priority=state.get('priority', 0),
                       record=f'.yunshu/tasks/{state["task"]}/{state["seq"]:06d}-{state["snapshot"]}.json',
                       artifacts=[v['path'] for v in state['artifacts']],
                       verification=[v['path'] for v in state['verification']])
            groups[group].append(row)
            if heads is not None and project and group != "planned":
                heads.append(state)
            if project:
                for snap in history:
                    if snap["project"] == project:
                        feedback.extend(dict(event, at=snap["created_at"], task=snap["task"], seq=snap["seq"])
                                        for event in snap.get("feedback", []))
        except (core.YunshuError, OSError, ValueError, KeyError, TypeError) as exc:
            errors.append({'task': folder.name, 'error': str(exc)})
    groups['planned'].sort(key=lambda v: (-v['priority'], v['created_at'], v['task']))
    recommendation = None
    if selected:
        recommendation = next((v for group in groups.values() for v in group if v['task'] == selected), None)
        core.require(recommendation is not None, 'Selected task does not exist in this project.')
    elif len(groups['pending']) == 1:
        recommendation = groups['pending'][0]
    elif not groups['pending'] and groups['planned']:
        recommendation = groups['planned'][0]
    base = core.child(root, '.yunshu')
    loose = sorted(p.relative_to(root).as_posix() for p in base.iterdir()
                   if p.is_file() and p.suffix.lower() in ('.md', '.json')) if base.exists() else []
    contract_report = names.scan(root) if names else None
    return {'groups': groups, 'counts': {k: len(v) for k, v in groups.items()},
            **({'feedback': feedback} if feedback else {}),
            'contract': contract_report,
            'folders': {k: f'.yunshu/{name}/索引.md' for k, name in GROUPS.items()},
            'recommendation': recommendation['task'] if recommendation else None,
            'selection': 'explicit' if selected else 'resume' if recommendation and groups['pending'] else
                         'planned_candidate' if recommendation else 'choose_pending' if groups['pending'] else 'empty',
            'errors': errors, 'unassigned': loose,
            'notice': '目录按原任务归类；完成是历史验收记录，接续须核对现有文件。推荐不代表授权；未知旧资料留待核对，不移动或删除。'}


def compact(board, limit=5):
    contract_report = board.get('contract') or {}
    return {k: board[k] for k in ('counts', 'folders', 'recommendation', 'selection', 'errors', 'notice')} | {
        'candidates': [{k: v[k] for k in ('task', 'goal', 'phase', 'priority')}
                       for v in (board['groups']['pending'] or board['groups']['planned'])[:limit]],
        'unassigned_count': len(board['unassigned']),
        'residue': contract_report.get('seen', {}),
        'housekeeping': 'task tidy' if contract_report.get('violations') or board['unassigned'] else 'none'}


def safe_text(value):
    return ''.join('\\' + c if c in '\\*{}_[]<>' + chr(96) else c for c in str(value).replace('\n', ' '))


def render(board, group):
    folder = Path(board['folders'][group]).parent
    def link(path, label):
        relative = os.path.relpath(path, str(folder)).replace('\\', '/')
        return f'[{safe_text(label)}]({quote(relative, safe="/.")})'
    lines = [f'# {GROUPS[group]}', '', {
        'planned': '已经记下、尚未开工的目标。选中后核对当前授权，再开始这一轮。',
        'pending': '已经开始、仍需继续的任务。暂停、阻塞和结束对话都不会把它变成已完成。',
        'completed': '已按当时验收完成的任务。成果仍在原位置；后续改动可能让历史证据过期。'}[group],
        '', '本文件由原任务重新生成；修改任务请使用云舒任务接口。原记录、成果与证据不搬动。', '']
    for row in board['groups'][group]:
        lines += [f'## {safe_text(row["goal"])}', '',
                  f'- 任务：{link(row["record"], row["task"])}',
                  f'- 下一步：{safe_text(row["next_action"])}',
                  f'- 当前记录：{safe_text(row["summary"])}']
        paths = list(dict.fromkeys(row['artifacts'] + row['verification']))
        for path in paths:
            lines.append('- 原文件：' + link(path, path))
        lines.append('')
    if not board['groups'][group]:
        lines += ['目前没有此类任务。', '']
    if group == 'pending' and (board['unassigned'] or board['errors']):
        lines += ['## 需要核对的旧资料', '', '未找到明确任务归属，不据文件名或时间猜测完成。', '']
        lines += ['- ' + link(p, p) for p in board['unassigned']]
        lines += ['- 任务记录异常：' + safe_text(e['task']) + '；' + safe_text(e['error']) for e in board['errors']]
    body = '<!-- yunshu-board:v1 -->\n' + '\n'.join(lines).rstrip() + '\n'
    brief = f'{GROUPS[group]}任务的入口，按原任务状态更新。先看目标和下一步，需要核对时再打开原记录、成果与证据。'
    digest = hashlib.sha256(body.strip().encode('utf-8')).hexdigest()
    return f'<!-- yunshu-summary:{digest} -->\n{brief}\n<!-- /yunshu-summary -->\n' + body


def prepare(root, core):
    core.require(root.is_dir(), 'Project root must already exist.')
    with core.locked(core.child(root, '.yunshu')):
        board = inspect(root, core, own_lock=True)
        writes = []
        for group, relative in board['folders'].items():
            path = core.child(root, relative)
            content = render(board, group)
            if path.exists():
                old = path.read_text(encoding='utf-8')
                match = re.match(r'<!-- yunshu-summary:([0-9a-f]{64}) -->\n.*?\n<!-- /yunshu-summary -->\n(.*)', old, re.S)
                core.require(match and '<!-- yunshu-board:v1 -->' in match.group(2) and
                             hashlib.sha256(match.group(2).strip().encode('utf-8')).hexdigest() == match.group(1) and
                             old.split('\n', 1)[1].split('<!-- /yunshu-summary -->', 1)[0] ==
                             content.split('\n', 1)[1].split('<!-- /yunshu-summary -->', 1)[0],
                             f'Organization view was edited or is not owned by Yunshu: {relative}')
                if old == content:
                    continue
            writes.append((path, content))
        for path, content in writes:
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = None
            try:
                with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n', dir=path.parent,
                                                  prefix='.yunshu-board-', delete=False) as stream:
                    temp = Path(stream.name)
                    stream.write(content)
                os.replace(temp, path)
            finally:
                if temp and temp.exists():
                    temp.unlink()
        return compact(board) | {'updated': [p.relative_to(root).as_posix() for p, _ in writes]}
