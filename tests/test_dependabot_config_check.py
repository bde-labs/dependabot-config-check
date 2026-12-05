from __future__ import annotations
import copy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from dependabot_config_check import check_config, check_text, ParseError
from dependabot_config_check.cli import main
from dependabot_config_check.parser import parse_yaml
from dependabot_config_check.tables import ECOSYSTEMS, SEMVER_SUPPORTED, SEMVER_UNSUPPORTED


def base() -> dict:
    return {'version': 2, 'updates': [{'package-ecosystem': 'npm', 'directory': '/', 'schedule': {'interval': 'weekly'}}]}


def ids(data: dict) -> list[str]:
    return [f.check_id for f in check_config(data, 'x')]


def pairs(data: dict) -> list[tuple[str, str]]:
    return [(f.check_id, f.severity) for f in check_config(data, 'x')]


class Tests(unittest.TestCase):
    def test_base_minimal_npm_builtin_cooldown_info(self):
        self.assertEqual(pairs(base()), [('cooldown/default-applied', 'info')])
        yaml = 'version: 2\nupdates:\n- package-ecosystem: npm\n  directory: /\n  schedule:\n    interval: weekly\n'
        out, err = io.StringIO(), io.StringIO()
        with patch.object(Path, 'read_text', return_value=yaml):
            status = main(['minimal.yml'], out, err)
        self.assertEqual(status, 0)
        self.assertEqual(err.getvalue(), '')
        self.assertIn('cooldown/default-applied info:', out.getvalue())
        self.assertIn('errors=0 warnings=0 infos=1 verdict=PASS', out.getvalue())

    def test_missing_required_version(self):
        d = base(); del d['version']
        self.assertIn(('blocks-and-schedule/version', 'error'), pairs(d))
        for v in (None, '2', True, 3):
            d = base(); d['version'] = v
            self.assertIn(('blocks-and-schedule/version', 'error'), pairs(d))

    def test_missing_or_empty_updates(self):
        self.assertIn(('blocks-and-schedule/updates', 'error'), pairs({'version': 2}))
        for v in (None, {}, []):
            self.assertIn(('blocks-and-schedule/updates', 'error'), pairs({'version': 2, 'updates': v}))
        self.assertIn(('blocks-and-schedule/update-block', 'error'), pairs({'version': 2, 'updates': [None]}))

    def test_cooldown_semver_unsupported_on_docker_and_allowed_on_npm(self):
        self.assertEqual((len(ECOSYSTEMS), len(SEMVER_SUPPORTED), len(SEMVER_UNSUPPORTED)), (34, 22, 12))
        self.assertFalse(SEMVER_SUPPORTED & SEMVER_UNSUPPORTED)
        self.assertEqual(SEMVER_SUPPORTED | SEMVER_UNSUPPORTED, ECOSYSTEMS)
        for eco in ECOSYSTEMS:
            d = base(); d['updates'][0].update({'package-ecosystem': eco, 'cooldown': {'semver-major-days': 7}})
            self.assertEqual(('cooldown/semver-unsupported', 'warning') in pairs(d), eco in SEMVER_UNSUPPORTED)

    def test_cooldown_days_range_and_type(self):
        for v, expected, sev in ((91, 'days-range', 'warning'), (-1, 'days-range', 'warning'), (True, 'days-type', 'error'), ('7', 'days-type', 'error')):
            d = base(); d['updates'][0]['cooldown'] = {'default-days': v}
            self.assertIn(('cooldown/' + expected, sev), pairs(d))
        d['updates'][0]['cooldown'] = {'default-days': 0}; self.assertEqual(pairs(d), [])
        d['updates'][0]['cooldown'] = False; self.assertIn(('cooldown/type', 'error'), pairs(d))

    def test_cooldown_include_exclude_limit_overlap_and_type(self):
        d = base(); b = d['updates'][0]
        b['cooldown'] = {'include': ['x'] * 151, 'exclude': ['x']}
        self.assertIn(('cooldown/list-limit', 'error'), pairs(d))
        self.assertIn(('cooldown/include-exclude-overlap', 'info'), pairs(d))
        b['cooldown']['include'] = ['x'] * 150; self.assertNotIn('cooldown/list-limit', ids(d))
        b['cooldown']['include'] = 1; self.assertIn(('cooldown/list-type', 'error'), pairs(d))

    def test_ecosystem_missing_and_unknown_hex(self):
        d = base(); del d['updates'][0]['package-ecosystem']
        self.assertIn(('cooldown/ecosystem', 'error'), pairs(d))
        for eco in (None, 'hex'):
            d = base(); d['updates'][0]['package-ecosystem'] = eco
            self.assertIn(('cooldown/ecosystem', 'error'), pairs(d))

    def test_blocks_directory_exclusivity_glob_and_root_warning(self):
        d = base(); b = d['updates'][0]; b['directories'] = []
        self.assertIn(('blocks-and-schedule/directory-both', 'error'), pairs(d))
        self.assertIn(('blocks-and-schedule/directories-type', 'error'), pairs(d))
        del b['directory']; del b['directories']; self.assertIn(('blocks-and-schedule/directory-missing', 'error'), pairs(d))
        b['directory'] = '/apps/*'; self.assertIn(('blocks-and-schedule/directory-glob', 'error'), pairs(d))
        del b['directory']; b['directories'] = ['/apps/*']; self.assertNotIn('blocks-and-schedule/directory-glob', ids(d))
        del b['directories']; b['directory'] = '/ci'
        for eco in ('github-actions', 'devcontainers'):
            b['package-ecosystem'] = eco
            self.assertIn(('blocks-and-schedule/directory-root-expected', 'warning'), pairs(d))

    def test_blocks_duplicate_and_target_branch(self):
        d = base(); d['updates'].append(copy.deepcopy(d['updates'][0]))
        self.assertIn(('blocks-and-schedule/duplicate-block', 'error'), pairs(d))
        d['updates'][1]['target-branch'] = 'next'; self.assertNotIn('blocks-and-schedule/duplicate-block', ids(d))
        d['updates'][1]['target-branch'] = 3; self.assertIn(('blocks-and-schedule/target-branch-type', 'error'), pairs(d))

    def test_schedule_missing_intervals_ghes_cron_day_and_time(self):
        d = base(); b = d['updates'][0]; del b['schedule']
        self.assertIn(('blocks-and-schedule/schedule-missing', 'error'), pairs(d))
        b['multi-ecosystem-group'] = 'all'; self.assertNotIn('blocks-and-schedule/schedule-missing', ids(d))
        del b['multi-ecosystem-group']
        for interval, ident, sev in [
            ('bad', 'schedule-interval', 'error'),
            ('quarterly', 'schedule-ghes-interval', 'info'),
            ('semiannually', 'schedule-ghes-interval', 'info'),
            ('yearly', 'schedule-ghes-interval', 'info'),
            ('cron', 'schedule-cronjob-missing', 'error'),
        ]:
            b['schedule'] = {'interval': interval}
            self.assertIn(('blocks-and-schedule/' + ident, sev), pairs(d))
        b['schedule'] = {'interval': 'weekly', 'cronjob': '0 0 * * 1'}
        self.assertIn(('blocks-and-schedule/schedule-cronjob-unused', 'warning'), pairs(d))
        b['schedule'] = {'interval': 'daily', 'day': 'monday'}
        self.assertIn(('blocks-and-schedule/schedule-day-unused', 'warning'), pairs(d))
        self.assertNotIn('blocks-and-schedule/schedule-day-invalid', ids(d))
        b['schedule'] = {'interval': 'weekly', 'day': 'funday'}
        self.assertIn(('blocks-and-schedule/schedule-day-invalid', 'error'), pairs(d))
        for bad_time in ('24:00', '08:00\n'):
            b['schedule'] = {'interval': 'weekly', 'time': bad_time}
            self.assertIn(('blocks-and-schedule/schedule-time-invalid', 'error'), pairs(d))
        time_findings = check_text(
            'version: 2\nupdates:\n- package-ecosystem: npm\n  directory: /\n  schedule:\n    interval: weekly\n    time: 08:00\n',
            filename='x',
        )
        self.assertEqual([(f.check_id, f.severity) for f in time_findings], [('cooldown/default-applied', 'info')])

    def test_groups_names_and_entry_type(self):
        d = base(); b = d['updates'][0]
        for name in ('NPM dependencies', '1deps', 'bad-', 'abc\n'):
            b['groups'] = {name: {}}; self.assertIn(('groups/name', 'error'), pairs(d))
        for name in ('front_end', 'a', 'a|b-c_d'):
            b['groups'] = {name: {}}; self.assertNotIn('groups/name', ids(d))
        b['groups'] = []; self.assertIn(('groups/type', 'error'), pairs(d))
        b['groups'] = {'a': None}; self.assertIn(('groups/entry-type', 'error'), pairs(d))

    def test_groups_dependency_type_and_group_by(self):
        d = base(); b = d['updates'][0]; b['package-ecosystem'] = 'docker'
        b['groups'] = {'a': {'dependency-type': 'production'}}
        self.assertIn(('groups/dependency-type-ecosystem', 'error'), pairs(d))
        self.assertNotIn('groups/dependency-type-value', ids(d))
        b['groups'] = {'a': {'dependency-type': 'dev', 'group-by': 'wrong'}}
        for s in ('dependency-type-ecosystem', 'dependency-type-value', 'group-by-value', 'group-by-directories'):
            self.assertIn(('groups/' + s, 'error'), pairs(d))
        b['package-ecosystem'] = 'npm'; b.pop('directory'); b['directories'] = ['/a', '/b']; b['groups']['a'] = {'dependency-type': 'production', 'group-by': 'dependency-name'}
        self.assertEqual(pairs(d), [('cooldown/default-applied', 'info')])
        b['directories'] = ['/a']; self.assertIn(('groups/group-by-directories', 'error'), pairs(d))

    def test_groups_update_types_applies_to_patterns_and_overlap(self):
        d = base(); b = d['updates'][0]; b['groups'] = {'a': {'update-types': [], 'applies-to': 'bad', 'patterns': [], 'exclude-patterns': []}}
        for s in ('update-types', 'applies-to', 'patterns', 'exclude-patterns'):
            self.assertIn(('groups/' + s, 'error'), pairs(d))
        b['groups'] = {'a': {'patterns': ['x']}, 'b': {'patterns': ['x']}}
        self.assertIn(('groups/pattern-overlap', 'info'), pairs(d))

    def test_branch_name_options_and_template_errors(self):
        d = base(); b = d['updates'][0]; b['pull-request-branch-name'] = {'separator': 'x', 'prefix': 'x'*51, 'max-length': True, 'branch-name-case': 'bad', 'template': '{prefix}/{bogus}'}
        for s in ('separator', 'prefix', 'max-length', 'case', 'template-placeholder'):
            self.assertIn(('branch-name/' + s, 'error'), pairs(d))
        for length in (19, 245):
            b['pull-request-branch-name'] = {'max-length': length}; self.assertIn(('branch-name/max-length', 'error'), pairs(d))
        for t, s in [('x'*201, 'template-length'), ('a b', 'template-git-ref'), ('a..b', 'template-git-ref'), ('@{x}', 'template-git-ref'), ('{prefix/{name}', 'template-braces')]:
            b['pull-request-branch-name'] = {'template': t}; self.assertIn(('branch-name/' + s, 'error'), pairs(d))
        b['pull-request-branch-name'] = []; self.assertIn(('branch-name/type', 'error'), pairs(d))

    def test_branch_name_template_strategy_warnings(self):
        d = base(); b = d['updates'][0]; b['groups'] = {'a': {}}; b['pull-request-branch-name'] = {'template': '{prefix}/{dependency}'}
        strat = [f for f in check_config(d, 'x') if f.check_id == 'branch-name/template-strategy']
        self.assertEqual(len(strat), 1); self.assertEqual(strat[0].severity, 'warning'); self.assertIn('grouped', strat[0].message)
        del b['groups']; self.assertNotIn('branch-name/template-strategy', ids(d))
        b['pull-request-branch-name']['template'] = '{group_name}'
        strat = [f for f in check_config(d, 'x') if f.check_id == 'branch-name/template-strategy']
        self.assertEqual(len(strat), 1); self.assertEqual(strat[0].severity, 'warning'); self.assertIn('solo', strat[0].message)
        b['multi-ecosystem-group'] = 'all'; b['pull-request-branch-name']['template'] = '{directory}'
        strat = [f for f in check_config(d, 'x') if f.check_id == 'branch-name/template-strategy']
        self.assertEqual(len(strat), 1); self.assertEqual(strat[0].severity, 'warning'); self.assertIn('multi', strat[0].message)

    def test_yaml_parser_fail_closed_rejections(self):
        cases = ['a: &x 1', 'a: *x', 'a: !x', 'a: |', 'a: >', '<<: x', 'a: {}', 'a: [[x]]', 'a: [x,]', 'a: [x', 'a:\t1', 'a: 1\na: 2', 'foo: 1\n"foo": 2', 'a: -', 'a: :', 'a: ~', 'a: "\\q"', 'a: "x', '%YAML 1.2', '---\na: 1\n---', '- x']
        cases.extend(['"": x', '"<<": x', 'a: abc"\tdef"',
                      'a: [one,\n  two]', 'a: 1 # comment\tbad',
                      '# comment\x01bad', 'a: 1 # comment\x7fbad',
                      'a:\n  -', 'a:\n  -\n  - x', 'a: "ok"\u00a0'])
        cases.append('\n'.join(' ' * (2 * i) + f'k{i}:' for i in range(1100)) + '\n' + ' ' * 2200 + 'leaf: 1')
        for text in cases:
            with self.subTest(text=text[:40]), self.assertRaisesRegex(ParseError, r'line [0-9]+'): check_text(text, filename='x')

        self.assertEqual(parse_yaml('---foo: x\n...foo: y'), {'---foo': 'x', '...foo': 'y'})
        self.assertEqual(parse_yaml('key\u00a0: value\u00a0'), {'key\u00a0': 'value\u00a0'})
        self.assertEqual(
            parse_yaml('owner\'s dependencies: x\nkey"name: [can\'t, say"hi, "quoted, item"]'),
            {"owner's dependencies": 'x', 'key"name': ["can't", 'say"hi', 'quoted, item']},
        )
        huge = '9' * 5000
        parsed = parse_yaml('value: ' + huge)['value']
        self.assertIsInstance(parsed, int)
        self.assertEqual(parsed % 1000000000, 999999999)

    def test_yaml_indentless_sequence_returns_to_parent_mapping(self):
        yaml_text = (
            'version: 2\n'
            'updates:\n'
            '- package-ecosystem: npm\n'
            '  directory: /\n'
            '  schedule:\n'
            '    interval: weekly\n'
            '  cooldown:\n'
            '    default-days: 7\n'
            '    include:\n'
            '    - foo\n'
            '    exclude:\n'
            '    - bar\n'
            'registries:\n'
            '  private:\n'
            '    type: npm-registry\n'
            '    url: https://registry.example.test\n'
        )
        parsed = parse_yaml(yaml_text)
        self.assertEqual(parsed['updates'][0]['cooldown'], {'default-days': 7, 'include': ['foo'], 'exclude': ['bar']})
        self.assertEqual(parsed['registries']['private']['type'], 'npm-registry')
        self.assertEqual(check_text(yaml_text, filename='x'), [])
        for bad in (
            'a:\n  - foo\n  b: 1\n',
            'a:\n- foo\nbare_scalar\n',
            'a:\n- foo\na:\n- bar\n',
        ):
            with self.subTest(bad=bad), self.assertRaisesRegex(ParseError, r'line [0-9]+'):
                parse_yaml(bad)

    def test_json_input_valid_and_strict_rejections(self):
        data = base(); self.assertEqual(ids(data), [f.check_id for f in check_text(json.dumps(data), filename='x.json')])
        yaml = 'version: 2\nupdates:\n- package-ecosystem: npm\n  directory: /\n  schedule:\n    interval: weekly\n'
        self.assertEqual(check_text(yaml, filename='x'), check_text(json.dumps(data), filename='x', is_json=True))
        for text in ('{"a":1,"a":2}', '{"a":NaN}', '{"a":1e400}', '{"a":-1e400}', '{', '[]'):
            with self.subTest(text=text), self.assertRaises(ParseError): check_text(text, filename='x.json')

    def test_cli_samples_text_json_and_exit_codes(self):
        for filename, status, counts in [('samples/valid.yml', 0, (0,0,0)), ('samples/fail.yml', 1, (10,2,1))]:
            for args in ([filename], ['--json', filename]):
                out, err = io.StringIO(), io.StringIO(); self.assertEqual(main(args, out, err), status); self.assertEqual(err.getvalue(), '')
                if args[0] == '--json':
                    summary = json.loads(out.getvalue())['summary']; self.assertEqual(tuple(summary[k] for k in ('errors','warnings','infos')), counts)
                else: self.assertIn(f'errors={counts[0]} warnings={counts[1]} infos={counts[2]}', out.getvalue())
        out = io.StringIO(); self.assertEqual(main(['--json', 'samples/fail.yml'], out, io.StringIO()), 1)
        self.assertEqual([f['check_id'] for f in json.loads(out.getvalue())['findings']], [
            'cooldown/ecosystem', 'cooldown/default-applied', 'blocks-and-schedule/directory-glob',
            'blocks-and-schedule/schedule-cronjob-missing', 'cooldown/semver-unsupported',
            'blocks-and-schedule/schedule-day-unused', 'groups/name', 'groups/dependency-type-ecosystem',
            'groups/group-by-directories', 'groups/patterns', 'branch-name/prefix',
            'branch-name/max-length', 'branch-name/template-placeholder'])
        for args in ([], ['--bogus'], ['samples/nonexistent.yml'], ['samples/anchor.yml'], ['samples/valid.yml', 'samples/anchor.yml']):
            out, err = io.StringIO(), io.StringIO(); self.assertEqual(main(args, out, err), 2); self.assertEqual(out.getvalue(), ''); self.assertTrue(err.getvalue())
            if 'samples/anchor.yml' in args: self.assertIn('line 2', err.getvalue())
