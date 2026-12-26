"""核對指定的 plugin 或壓縮保護設定，只列位置，不執行設定內的命令。"""
import argparse
import json
import re
import sys
from pathlib import Path


def unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('duplicate keys')
    return obj


def reject_constant(token):
    raise ValueError(f'invalid JSON constant: {token}')


def read_config(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError('not a regular file')
    obj = json.loads(
        path.read_text(encoding='utf-8'),
        object_pairs_hook=unique_keys,
        parse_constant=reject_constant,
    )
    if not isinstance(obj, dict):
        raise ValueError('expected an object')
    return obj


SEMVER_RE = re.compile(r'^[01]\.\d+\.\d+$')
PLUGIN_HOOK_RE = re.compile(r'"\$\{CLAUDE_PLUGIN_ROOT\}/(hooks/[A-Za-z0-9_.-]+)"')


def target(package):
    info = read_config(package / '.claude-plugin/plugin.json')
    name = info['name']
    version = info['version']
    if not isinstance(name, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]*', name) or not isinstance(version, str):
        raise ValueError('invalid plugin metadata')
    # 舊預覽版（0.1.0-preview.1）維持原三包嚴格核對表；正式語意化版本（X.Y.Z）由包內 hooks/hooks.json 推導單／多事件舊註冊。
    preview_table = {
        ('worktree-remove-gate', '0.1.0-preview.1'): ('Bash', 'python3', {'timeout': 30}),
        ('read-image-shrink', '0.1.0-preview.1'): ('Read', '/opt/homebrew/bin/python3 -I', {'timeout': 30}),
        ('always-on-size-gate', '0.1.0-preview.1'): (
            'Edit|Write|MultiEdit', 'python3', {'timeout': 5, 'statusMessage': '檢查常駐規則淨增體積上限...'},
        ),
    }
    if (name, version) in preview_table:
        matcher, interpreter, options = preview_table[(name, version)]
        script = f'hooks/{name}.py'
        command = {'type': 'command', 'command': f'{interpreter} "${{CLAUDE_PLUGIN_ROOT}}/{script}"', **options}
        expected = {'hooks': {'PreToolUse': [{'matcher': matcher, 'hooks': [command]}]}}
        if read_config(package / 'hooks/hooks.json') != expected:
            raise ValueError('unknown registration')
        legacy = {**command, 'command': f'{interpreter} ~/.claude/{script}'}
        return f'{name}@{version}', [('PreToolUse', matcher, legacy)]
    if not SEMVER_RE.fullmatch(version):
        raise ValueError('unsupported plugin version')
    hooks_doc = read_config(package / 'hooks/hooks.json')
    events = hooks_doc.get('hooks')
    if not isinstance(events, dict) or not events:
        raise ValueError('missing hooks')
    targets = []
    allowed_scripts = {f'hooks/{name}.py', f'hooks/{name}.sh'}
    for event, groups in events.items():
        if not isinstance(groups, list) or not re.fullmatch('[a-zA-Z]+', event):
            raise ValueError('invalid event')
        for group in groups:
            if not isinstance(group, dict) or not isinstance(group.get('hooks'), list) or not set(group).issubset({'matcher', 'hooks'}):
                raise ValueError('invalid group')
            matcher = group.get('matcher')
            if matcher is not None and not isinstance(matcher, str):
                raise ValueError('invalid matcher')
            for hook in group['hooks']:
                if not isinstance(hook, dict) or not isinstance(hook.get('command'), str):
                    raise ValueError('invalid hook')
                matches = PLUGIN_HOOK_RE.findall(hook['command'])
                if len(matches) != 1 or matches[0] not in allowed_scripts:
                    raise ValueError('unknown plugin script target')
                script = matches[0]
                legacy_cmd = hook['command'].replace(f'"${{CLAUDE_PLUGIN_ROOT}}/{script}"', f'~/.claude/{script}')
                targets.append((event, matcher, {**hook, 'command': legacy_cmd}))
    if not targets:
        raise ValueError('empty hook targets')
    return f'{name}@{version}', targets


def registrations(settings, number):
    events = settings.get('hooks', {})
    if not isinstance(events, dict):
        raise ValueError('invalid hooks')
    for event, groups in events.items():
        if not isinstance(groups, list) or not re.fullmatch('[a-zA-Z]+', event):
            raise ValueError('invalid event')
        for i, group in enumerate(groups):
            if not isinstance(group, dict) or not isinstance(group.get('hooks'), list):
                raise ValueError('invalid group')
            for j, hook in enumerate(group['hooks']):
                loc = f'{number}:{event}[{i}].hooks[{j}]'
                yield loc, event, group, hook


def classify(settings, number, targets, result):
    legacy_cmds = {legacy['command'] for _, _, legacy in targets}
    for loc, event, group, hook in registrations(settings, number):
        exact = False
        same_hook_other_event = False
        for t_event, t_matcher, t_legacy in targets:
            expected_keys = {'hooks'} if t_matcher is None else {'matcher', 'hooks'}
            if event == t_event and group.get('matcher') == t_matcher and set(group) == expected_keys and hook == t_legacy:
                exact = True
                break
            if event != t_event and hook == t_legacy:
                same_hook_other_event = True
        if exact:
            result['conflicts'].append(loc)
            continue
        if isinstance(hook, dict) and hook.get('command') in legacy_cmds:
            result['shared'].append(loc)
            if same_hook_other_event:
                continue
        result['unknown'].append(loc)


COMPACT_SCRIPT = '~/.claude/compact-guard/bin/compact-guard.mjs'
COMPACT_EVENTS = {
    'PreCompact': ('manual|auto', 'saving checkpoint'),
    'PostCompact': ('manual|auto', 'auditing compaction'),
    'SessionStart': ('compact', 'restoring checkpoint'),
}


def classify_compact(settings, number, vendor, result):
    for loc, event, group, hook in registrations(settings, number):
        # 只有舊公開版 Claude 的單一命令群組可明確認定。安裝器寫的絕對路徑也帶同一個 ID。
        if vendor == 'claude' and event in COMPACT_EVENTS:
            matcher, action = COMPACT_EVENTS[event]
            old = {'type': 'command', 'timeout': 10, 'statusMessage': f'Compact Guard: {action}',
                   'command': f'node {COMPACT_SCRIPT} --vendor claude --managed-id compact-guard/v1/claude/{event.lower()}'}
            if group == {'matcher': matcher, 'hooks': [old]}:
                result['conflicts'].append(loc)
                continue
        command = hook.get('command') if isinstance(hook, dict) else None
        if isinstance(command, str):
            if COMPACT_SCRIPT in command:
                result['shared'].append(loc)
            if 'compact-guard/v1/' in command:
                result['reviewIds'].append(loc)
        result['unknown'].append(loc)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--plugin', type=Path, help='目標 plugin 的根目錄')
    mode.add_argument('--compact-guard', nargs=2, action='append', metavar=('VENDOR', 'FILE'),
                      help='指定 claude 或 codex 與一份設定檔，可重複指定')
    parser.add_argument('settings', type=Path, nargs='*', help='依序列出要檢查的 plugin 設定檔')
    args = parser.parse_args()
    if args.compact_guard:
        if args.settings or any(v not in ('claude', 'codex') for v, _ in args.compact_guard):
            parser.error('請用 --compact-guard claude 設定檔 或 --compact-guard codex 設定檔')
        inputs = [(v, Path(p)) for v, p in args.compact_guard]
    elif not args.settings:
        parser.error('請指定要檢查的設定檔')
    else:
        inputs = [(None, p) for p in args.settings]
    context = '目標 plugin'
    try:
        result = {'conflicts': [], 'shared': [], 'unknown': []}
        if args.compact_guard:
            result.update({
                'vendors': [v for v, _ in inputs], 'reviewIds': [],
                'scope': '只認指定設定中的舊公開版 Claude 三種註冊。冒號前對應 vendors 順序（從 1 起），方括號從 0 起。共用舊路徑列 shared，其他同類識別碼列 reviewIds，均須人工核對。沒有命中不代表能安全安裝；兩端可能部分安裝。',
                'remove': '暫勿安裝或升級。先備份兩端設定。若決定移除舊項，逐一核對 conflicts，只移開相符的舊群組，從後往前操作。保留共用程式、shared 和 unknown，先核對 reviewIds，勿直接重跑安裝器。',
                'restore': '先停用新版，分別核對兩端。只撤掉本次新增的註冊，依備份在原位還原舊項，保留其他改動。重開後驗證。',
            })
        else:
            label, targets = target(args.plugin)
            result = {'plugin': label, **result,
                      'scope': '僅核對所列檔案中的手動 hook。冒號前為第幾份檔案，方括號從 0 起算。未檢查其他來源或是否已啟用 plugin。',
                      'remove': '先備份。若決定升級，只停用 conflicts 中核對相符的舊註冊，同組從後往前移除。保留同組其他項目、共用腳本及 shared、unknown；未知項請先人工確認。只啟用一份目標 plugin，重開後驗證。',
                      'restore': '先停用新版 plugin，再依備份還原原本位置的註冊，保留其間其他改動，重開後驗證。'}
        seen = set()
        for number, (vendor, path) in enumerate(inputs, 1):
            context = f'第 {number} 份設定'
            resolved = path.resolve()
            if resolved in seen:
                raise ValueError('duplicate input')
            seen.add(resolved)
            settings = read_config(path)
            if vendor:
                classify_compact(settings, number, vendor, result)
            else:
                classify(settings, number, targets, result)
    except (OSError, ValueError, KeyError, TypeError, RecursionError, RuntimeError):
        sys.exit(f'{context}無法核對。請確認版本、一般檔案與 JSON 格式，先保留原設定。')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
