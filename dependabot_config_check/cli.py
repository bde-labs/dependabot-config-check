from __future__ import annotations
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import TextIO
from .checker import check_text
from .parser import ParseError


def main(argv: list[str] | None = None, stdout: TextIO | None = None, stderr: TextIO | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    out = sys.stdout if stdout is None else stdout
    err = sys.stderr if stderr is None else stderr
    json_output = False; files = []
    for arg in args:
        if arg == '--json': json_output = True
        elif arg.startswith('-'):
            print(f'unknown option: {arg}', file=err); return 2
        else: files.append(arg)
    if not files:
        print('usage: python3 -B -m dependabot_config_check [--json] FILE...', file=err); return 2
    findings = []
    for name in files:
        try:
            text = Path(name).read_text(encoding='utf-8')
            findings.extend(check_text(text, filename=name))
        except (OSError, UnicodeError, ParseError) as exc:
            print(f'{name}: {exc}', file=err); return 2
    counts = {s: sum(f.severity == s for f in findings) for s in ('error', 'warning', 'info')}
    summary = {'files': len(files), 'errors': counts['error'], 'warnings': counts['warning'], 'infos': counts['info'], 'verdict': 'FAIL' if counts['error'] else 'PASS'}
    if json_output: print(json.dumps({'files': files, 'findings': [asdict(f) for f in findings], 'summary': summary}), file=out)
    else:
        for f in findings: print(f'{f.file}:{f.pointer} {f.check_id} {f.severity}: {f.message}', file=out)
        print('summary: ' + ' '.join(f'{k}={v}' for k, v in summary.items()), file=out)
    return 1 if counts['error'] else 0
