# CLAUDE.md

Guidance for Claude Code in this repository. Keep it under 200 lines and do not
repeat what README, `docs/` or the ADRs say: link to them.

## What this is

`ingots`: statically typed composition of Python applications from reusable
addons. Rewritten from scratch since 0.30.0.
A library (ADR 0003), Python >= 3.14, part of the
[ak-ingots](https://github.com/ak-ingots) ecosystem; the meta repository
`ingots-libs` holds the ecosystem-wide decisions in `docs/adr/`.

## Layout

The concepts are documented in `docs/concepts/`, each part of the defaults
in `docs/defaults/`; `docs/contributing.md` is for contributors.

- `puer/`: the PUER core, the project, the unit, the entity, the runner;
  `slots/`, the typed slots and their checks; `components/`.
- `defaults/`: `Project` (`project.py`) and its units: `cli/`, the command
  line, a domain, the commands of the others in `cli/extensions/`, `settings/`,
  `logging/`, `components/`, `operations/` (the permissions, the callers,
  the groups run all or each), `events/` (published after the commit of the
  transaction holding them).
- `testing/`: the project of a test case as a fixture, a project of
  scenarios run by its command `testing run`.
- `perf/`: the load of a project, a scenario its project.
- `py_bootstrap/`: the domain `ingots` of py-bootstrap, the parts of an
  application (`bootstrap build ingots/<name>`); each is tested by
  `tests/py_bootstrap/`.
- `examples/demo`: an application of the defaults alone, run by
  `python manage.py`, tested by `tests/examples`.

## Commands

Everything goes through `make` (run `make` alone for the target list); uv
provides the environments and interpreters.

```bash
make check        # what CI runs: lint, test, coverage, wheel-test, doc, cl-check
make lint         # black --check, isort --check, flake8, mypy --strict
make test         # unittest on the working tree
make coverage     # the same under coverage; fails below 99%
make wheel-test   # unittest on the built wheel, PYTHONS="3.14 3.15"
make format       # isort, black
make doc          # apidoc, then Sphinx; warnings are errors
make doc-serve    # doc, then serve docs/build/ [DOC_HOST=0.0.0.0 DOC_PORT=8000]
```

One test: `uv run python -m unittest tests.test_canary.CanaryTestCase`.
Logs of a run: `INGOTS_TEST_LOG=info make test` (test cases derive from
`tests.TestCase` to show what `assertLogs` captures too).

## Rules

The rules of every package, the commits, GitHub, the releases, the code
and the comments, are in the `CLAUDE.md` of the meta repository
(`ingots-libs`, next to this one) and in its `docs/adr/`. Of this package:

- The supported interpreters are listed in three places with nothing linking
  them: `PYTHONS` in the Makefile, the classifiers and the `wheel` matrix in
  `.github/workflows/ci.yml`. Change them together.

## Design

Composition follows ADR 0004 (static composition with typed slots; the
dynamic and generics-based designs were rejected, do not propose them again),
contract tests ADR 0005, design principles ADR 0006. The prototypes behind ADR
0004 are in `ingots-libs/docs/design/extension-composition/`. The previous
implementation (cloned as `ingots-libs/ingots-current/` when present) is a
reference for the runner, CLI and defaults, not for composition.
