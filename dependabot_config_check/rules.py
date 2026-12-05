from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any
from .tables import ECOSYSTEMS, SEMVER_UNSUPPORTED, DEPENDENCY_TYPE_ECOSYSTEMS, ROOT_ECOSYSTEMS, PLACEHOLDER_KINDS


@dataclass(frozen=True)
class Finding:
    file: str
    pointer: str
    check_id: str
    severity: str
    message: str


def check_config(data: Any, filename: str) -> list[Finding]:
    if not isinstance(data, dict):
        from .parser import ParseError
        raise ParseError('line 1: top-level value must be a mapping')
    findings: list[Finding] = []
    def add(path: str, ident: str, severity: str = 'error', message: str = '') -> None:
        findings.append(Finding(filename, path, ident, severity, message or ident.replace('/', ': ').replace('-', ' ')))
    def ptr(s: Any) -> str:
        return str(s).replace('~', '~0').replace('/', '~1')
    def integer(v: Any) -> bool: return isinstance(v, int) and not isinstance(v, bool)
    def string(v: Any) -> bool: return isinstance(v, str) and bool(v)
    def strings(v: Any, nonempty: bool = False) -> bool: return isinstance(v, list) and (bool(v) or not nonempty) and all(string(x) for x in v)
    def member(v: Any, choices: Any) -> bool: return isinstance(v, str) and v in choices
    if not integer(data.get('version')) or data.get('version') != 2: add('/version', 'blocks-and-schedule/version')
    updates = data.get('updates')
    if not isinstance(updates, list) or not updates:
        add('/updates', 'blocks-and-schedule/updates'); return findings
    seen: set[tuple[str, str | None, str]] = set()
    for i, b in enumerate(updates):
        p = f'/updates/{i}'
        if not isinstance(b, dict): add(p, 'blocks-and-schedule/update-block'); continue
        eco = b.get('package-ecosystem'); valid_eco = member(eco, ECOSYSTEMS)
        if not valid_eco: add(p + '/package-ecosystem', 'cooldown/ecosystem')
        if 'cooldown' not in b: add(p, 'cooldown/default-applied', 'info', 'version updates get a built-in 3-day cooldown; security updates do not')
        elif not isinstance(b['cooldown'], dict): add(p + '/cooldown', 'cooldown/type')
        else:
            c = b['cooldown']
            for k in ('default-days', 'semver-major-days', 'semver-minor-days', 'semver-patch-days'):
                if k not in c: continue
                q = p + '/cooldown/' + k; v = c[k]
                if not integer(v): add(q, 'cooldown/days-type')
                elif not 0 <= v <= 90: add(q, 'cooldown/days-range', 'warning', 'SchemaStore specifies 0 to 90; the reference page states no limit')
                if k != 'default-days' and member(eco, SEMVER_UNSUPPORTED): add(q, 'cooldown/semver-unsupported', 'warning', 'SemVer-bump days are not supported; default-days applies')
            for k in ('include', 'exclude'):
                if k in c:
                    if not strings(c[k]): add(p + '/cooldown/' + k, 'cooldown/list-type')
                    if isinstance(c[k], list) and len(c[k]) > 150: add(p + '/cooldown/' + k, 'cooldown/list-limit')
            if strings(c.get('include')) and strings(c.get('exclude')):
                for name in sorted(set(c['include']) & set(c['exclude'])): add(p + '/cooldown/include', 'cooldown/include-exclude-overlap', 'info', f'{name}: exclude wins')
        has_d = 'directory' in b; has_ds = 'directories' in b
        if has_d and has_ds: add(p, 'blocks-and-schedule/directory-both')
        if not has_d and not has_ds: add(p, 'blocks-and-schedule/directory-missing')
        dirs: list[str] = []
        if has_d:
            d = b['directory']
            if not string(d): add(p + '/directory', 'blocks-and-schedule/directory-type')
            else:
                dirs.append(d)
                if '*' in d: add(p + '/directory', 'blocks-and-schedule/directory-glob')
                if member(eco, ROOT_ECOSYSTEMS) and d != '/': add(p + '/directory', 'blocks-and-schedule/directory-root-expected', 'warning')
        valid_dirs = strings(b.get('directories'), True)
        if has_ds:
            if not valid_dirs: add(p + '/directories', 'blocks-and-schedule/directories-type')
            else:
                dirs.extend(b['directories'])
                for j, d in enumerate(b['directories']):
                    if member(eco, ROOT_ECOSYSTEMS) and d != '/': add(p + f'/directories/{j}', 'blocks-and-schedule/directory-root-expected', 'warning')
        branch = b.get('target-branch')
        if branch is not None and not string(branch): add(p + '/target-branch', 'blocks-and-schedule/target-branch-type')
        if isinstance(eco, str) and (branch is None or string(branch)):
            keys = {(eco, branch, d) for d in dirs}
            if keys & seen: add(p, 'blocks-and-schedule/duplicate-block')
            seen.update(keys)
        multi = string(b.get('multi-ecosystem-group'))
        if 'schedule' not in b:
            if not multi: add(p + '/schedule', 'blocks-and-schedule/schedule-missing')
        elif not isinstance(b['schedule'], dict): add(p + '/schedule', 'blocks-and-schedule/schedule-type')
        else:
            s = b['schedule']; q = p + '/schedule'; interval = s.get('interval')
            valid_interval = member(interval, ('daily', 'weekly', 'monthly', 'quarterly', 'semiannually', 'yearly', 'cron'))
            if not valid_interval: add(q + '/interval', 'blocks-and-schedule/schedule-interval')
            if member(interval, ('quarterly', 'semiannually', 'yearly')): add(q + '/interval', 'blocks-and-schedule/schedule-ghes-interval', 'info', 'GitHub Enterprise Server 3.19 or later')
            if interval == 'cron' and not string(s.get('cronjob')): add(q + '/cronjob', 'blocks-and-schedule/schedule-cronjob-missing')
            if valid_interval and interval != 'cron' and 'cronjob' in s: add(q + '/cronjob', 'blocks-and-schedule/schedule-cronjob-unused', 'warning')
            if 'day' in s:
                if not member(s['day'], ('monday','tuesday','wednesday','thursday','friday','saturday','sunday')): add(q + '/day', 'blocks-and-schedule/schedule-day-invalid')
                if valid_interval and interval != 'weekly': add(q + '/day', 'blocks-and-schedule/schedule-day-unused', 'warning')
            if 'time' in s and (not isinstance(s['time'], str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', s['time'], flags=re.ASCII)): add(q + '/time', 'blocks-and-schedule/schedule-time-invalid')
        groups = b.get('groups')
        if 'groups' in b and not isinstance(groups, dict): add(p + '/groups', 'groups/type')
        if isinstance(groups, dict):
            patterns: set[str] = set()
            for name, g in groups.items():
                q = p + '/groups/' + ptr(name)
                if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z](?:[A-Za-z|_-]*[A-Za-z])?', name, flags=re.ASCII): add(q, 'groups/name')
                if not isinstance(g, dict): add(q, 'groups/entry-type'); continue
                if 'dependency-type' in g:
                    if valid_eco and eco not in DEPENDENCY_TYPE_ECOSYSTEMS: add(q + '/dependency-type', 'groups/dependency-type-ecosystem')
                    if not member(g['dependency-type'], ('development','production')): add(q + '/dependency-type', 'groups/dependency-type-value')
                if 'group-by' in g:
                    if g['group-by'] != 'dependency-name': add(q + '/group-by', 'groups/group-by-value')
                    if not valid_dirs or len(b['directories']) < 2: add(q + '/group-by', 'groups/group-by-directories')
                if 'update-types' in g and (not isinstance(g['update-types'], list) or not g['update-types'] or not all(member(x, ('major','minor','patch')) for x in g['update-types'])): add(q + '/update-types', 'groups/update-types')
                if 'applies-to' in g and not member(g['applies-to'], ('version-updates','security-updates')): add(q + '/applies-to', 'groups/applies-to')
                if 'patterns' in g:
                    if not strings(g['patterns'], True): add(q + '/patterns', 'groups/patterns')
                    else:
                        for pat in sorted(set(g['patterns']) & patterns): add(q + '/patterns', 'groups/pattern-overlap', 'info', f'{pat}: first matching group wins')
                        patterns.update(g['patterns'])
                if 'exclude-patterns' in g and not strings(g['exclude-patterns'], True): add(q + '/exclude-patterns', 'groups/exclude-patterns')
        if 'pull-request-branch-name' in b:
            x = b['pull-request-branch-name']; q = p + '/pull-request-branch-name'
            if not isinstance(x, dict): add(q, 'branch-name/type'); continue
            if 'separator' in x and not member(x['separator'], ('-', '_', '/')): add(q + '/separator', 'branch-name/separator')
            if 'prefix' in x and (not isinstance(x['prefix'], str) or len(x['prefix']) > 50): add(q + '/prefix', 'branch-name/prefix')
            if 'max-length' in x and (not integer(x['max-length']) or not 20 <= x['max-length'] <= 244): add(q + '/max-length', 'branch-name/max-length')
            if 'branch-name-case' in x and not member(x['branch-name-case'], ('lowercase','uppercase')): add(q + '/branch-name-case', 'branch-name/case')
            if 'template' in x:
                t = x['template']; tp = q + '/template'
                if not isinstance(t, str): add(tp, 'branch-name/template-type'); continue
                if len(t) > 200: add(tp, 'branch-name/template-length')
                if any(c in t for c in ' ~^:?*[\\') or '..' in t or '@{' in t or any(ord(c) < 32 or ord(c) == 127 for c in t): add(tp, 'branch-name/template-git-ref')
                start = None; placeholders = []; bad = False
                for j, ch in enumerate(t):
                    if ch == '{':
                        if start is not None: bad = True
                        else: start = j + 1
                    elif ch == '}':
                        if start is None: bad = True
                        else: placeholders.append(t[start:j]); start = None
                if start is not None: bad = True
                if bad: add(tp, 'branch-name/template-braces')
                else:
                    kinds = ('multi',) if multi else ('solo','grouped') if isinstance(groups, dict) and groups else ('solo',)
                    for ph in placeholders:
                        if ph not in PLACEHOLDER_KINDS: add(tp, 'branch-name/template-placeholder', message=f'unknown placeholder {{{ph}}}')
                        else:
                            for kind in kinds:
                                if kind not in PLACEHOLDER_KINDS[ph]: add(tp, 'branch-name/template-strategy', 'warning', f'{{{ph}}} is unavailable for {kind}; whether the whole config or one pull request is rejected is not documented')
    return findings
