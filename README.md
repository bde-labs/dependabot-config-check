# dependabot-config-check

Check a documented subset of Dependabot config options offline.

[![Checks](https://github.com/bde-labs/dependabot-config-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/dependabot-config-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

An offline engineering demo for synthetic configurations. It checks a documented subset of Dependabot options. GitHub's own validation is the authority. This is not a security review.

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing on your own config file
uvx --from git+https://github.com/bde-labs/dependabot-config-check dependabot-config-check path/to/dependabot.yml

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/dependabot-config-check
dependabot-config-check path/to/dependabot.yml

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/dependabot-config-check.git && cd dependabot-config-check
python3 -B -m dependabot_config_check samples/valid.yml
```

The bundled sample exits 0 and prints:

```
summary: files=1 errors=0 warnings=0 infos=0 verdict=PASS
```

## Run

```sh
python3 -B -m dependabot_config_check [--json] FILE...
```

Exit 0 means no errors, 1 means findings include errors, and 2 means usage, input, or parsing failed. Warnings and informational findings do not fail the check.

JSON files use strict JSON with unique keys and finite numbers. Other files use a restricted YAML subset: block mappings and sequences, scalar values, and single-line flow lists of scalars. Quoted strings support a limited set of escapes. Anchors, aliases, tags, block scalars, flow mappings, nested flow lists, duplicate keys, directives, and multiple documents are rejected. Indent with spaces. The reader rejects unsupported syntax rather than guessing.

The checks cover cooldown, update blocks and schedules, groups, and pull request branch names. The closed tables come from GitHub's [Dependabot options reference](https://docs.github.com/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference), read 2026-12-01. Refresh these tables periodically from that page. The comparison also refers to SchemaStore's [dependabot-2.0.json](https://github.com/SchemaStore/schemastore/blob/aa428f6a0/src/schemas/json/dependabot-2.0.json), revision aa428f6a0, 2026-11-19; the schema is not bundled.

## Contributing

Bug reports, sanitized config fixtures, and rule ideas are welcome. Open an [issue](https://github.com/bde-labs/dependabot-config-check/issues) or start a [discussion](https://github.com/bde-labs/dependabot-config-check/discussions). Run `bash check` from the repository root to verify all tests offline.
