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

## Commits and GitHub

- Never commit, amend, push, open a pull request, tag or rewrite history on
  your own initiative: show a summary and the proposed message, wait for an
  explicit approval of that commit. One approval does not extend to the
  next. Never merge a pull request: the user does (`gh pr merge` is denied).
- The remote is `ak-ingots/ingots`. Inside the `ingots-libs`
  checkout, run gh and git network commands as
  `direnv exec /home/bee/work/ingots-libs <cmd>` (the token comes from its
  `.envrc`; never read it).
- `main` and `release/X.Y` are protected by a ruleset: no direct push, force
  push or deletion; pull requests only, squash-merged, with every CI job
  green on a branch up to date with `main`. One change per branch and PR,
  kept to one commit; the squash commit takes the PR title and description,
  so write them as the commit message. The `Co-Authored-By` trailer goes in
  the branch commit only: GitHub carries it to the end of the squash commit.
- Before pushing a branch, rebase it onto the current `main` and run
  `make check`. After the user merges, switch to `main`, pull and delete the
  local branch.
- A release: a pull request sets the version (`uv version X.Y.Z`) and
  collates the changelog (`make cl-build VERSION=X.Y.Z`); after the merge,
  the tag `vX.Y.Z` on its commit starts the `release` workflow, which
  publishes to TestPyPI, tests the package installed from it (the shared
  workflow `index-test`), then publishes to PyPI once the user approves the
  `pypi` environment. Run by hand, the workflow rehearses on TestPyPI only.

## Rules

- Every change users should know about adds a fragment to `changelog.d/`
  (`<issue>.<type>.md` or `+<slug>.<type>.md`, see `changelog.d/README.md`);
  `cl-check` fails CI without one.
- The version is static in `pyproject.toml` (`uv_build`, no setuptools-scm);
  it changes only at release time.
- Flat layout: the package is `ingots/` at the root. The wheel must be
  complete: `make wheel-test` imports the package only from the wheel.
- Tests are stdlib `unittest`, no pytest. Code passes `mypy --strict` with
  `explicit-override`: every override takes `@t.override`; black at 88
  columns.
- The supported interpreters are listed in three places with nothing linking
  them: `PYTHONS` in the Makefile, the classifiers and the `wheel` matrix in
  `.github/workflows/ci.yml`. Change them together.
- CI runs exactly the `make` targets; a new check goes into `make check` and
  `ci.yml` together.
- A comment tells what the code cannot: why it is so, a constraint from
  outside (a bug of a library, a standard, a measure), a trap for the next
  change. None repeats the code, a name, a docstring or what a key of a
  config says, nor tells the history of a change: that is the commit's.
  Reading it, one thinks "ah, so that's it"; a comment that gives no such
  moment states the obvious and goes.
- A TODO names its issue of GitHub, `# TODO(#42): ...`, of another
  repository `# TODO(ak-ingots/ingots#42): ...`: one without an issue is
  never done. No issue, no TODO: do it now, or open the issue first.
- A type is narrowed by an annotation in the class, not by `t.cast` at
  each use: an entity its project or parent, `project: "AuthProject"`,
  `parent: AuthProofsOwner`, a mixin too, a mixin of two projects naming a
  type of both; an error its `args`, `args: tuple[str, int]`. `t.cast`
  stays where no class can carry the type: a function whose parameter
  cannot be narrowed, a value from a library or from outside.
- Code layout and naming follow ADR 0007: class members and module contents
  top-down, verbs for methods, `Base` only for incomplete classes
  (`@abc.abstractmethod`, no `ABC`), mixin members under the mixin's prefix
  (`_slots_get_project`), module functions for services on a class, type
  parameters named after what fills them. `flake8-class-attributes-order`
  checks the member order; `__init_subclass__` takes an explicit
  `@classmethod`.

## Design

Composition follows ADR 0004 (static composition with typed slots; the
dynamic and generics-based designs were rejected, do not propose them again),
contract tests ADR 0005, design principles ADR 0006. The prototypes behind ADR
0004 are in `ingots-libs/docs/design/extension-composition/`. The previous
implementation (cloned as `ingots-libs/ingots-current/` when present) is a
reference for the runner, CLI and defaults, not for composition.
