# Ingots Changelog

Ingots is rewritten from scratch starting with 0.30.0; versions up to 0.29.0
are the previous implementation.

<!-- towncrier release notes start -->

## [0.43.0] - 2026-12-31
### Added
- A subclass of `OperationsRunner` may override `_check` and `_run_operation`, the steps every operation goes through, to measure the operations.
- The bootstrap `ingots/addon`: the repository of a new addon, its checks, workflows, changelog and project, which passes its `make check`.
- The bootstrap `ingots/project` takes `--class-prefix`, what its classes begin with, `OTel` of `ingot-otel`, and its test runs the entry point too.

## [0.42.0] - 2026-12-26
### Changed
- **Breaking:** `TupleConfig` takes no bool for an int, as `IntConfig` and
  `ListConfig` do: `["localhost", true]` is no port.
- **Breaking:** `testing run` exits with 1 when no test ran, a slip in `-k` or in
  a name: it was green. An unexpected success counts among the failed tests.
- **Breaking:** a class inheriting a `Factories` from several bases fails with a
  `TypeError` unless the first of them holds the classes of the others: the
  order of the bases dropped theirs silently, a policy of a change included.
  Declare the slot from the classes of all: `Factories[...](*First.checks.classes,
  *Second.checks.classes)`.
- **Breaking:** a value of an INI file is read as it is written. A single `%` no
  longer stops the run; `%%` is no longer read as `%`, and `%(NAME)s` is no
  longer replaced: write `%` once and the value in full.

### Fixed
- A check of the permissions that fails, the checker's service gone, skips its
  operation alone in `run_each_in_group()`, logged at `WARNING` with its
  traceback: it stopped the whole group, all the subscribers of an event.
- A client of `ingots.perf` raising `TimeoutError` fails the load: it ended it
  before its time in silence. Clients printing a lot no longer hang `perf point`.
- Components waiting for each other fail with the `RuntimeError` naming the loop
  when several of them are awaited at once, `components run-forever`: they hung.
  A task a component starts while it configures no longer fails with that error
  when it awaits this component, configured since.
- Two programs of names alike, `my-shop/manage.py` and `my_shop/manage.py`, each
  complete by their own completion of bash: the last sourced answered for both.

### Security
- A malformed line of an INI file is told by its number: the warning and the
  `ConfigsError` quoted the line, a secret in it included.

## [0.41.0] - 2026-12-25
### Changed
- The `ingots/project` bootstrap puts the env prefix of a flat application on its own line, `@ENV_CONFIGS_PREFIX@` (a comment in a package); it replaces `@PREFIX_LINE@`, which had its newline inside.

## [0.40.0] - 2026-12-24
### Added
- A page of the documentation on the bootstraps of the domain `ingots`: what
  each writes, its parameters and what is left to the author.
- Added the bootstrap `ingots/command`: a command of the command line with
  its group, in a module, and a test that runs it.
- Added the bootstrap `ingots/component`: a component in a module and a test
  of its place in a unit and its awaiting.
- Added the bootstrap `ingots/entity`: an entity in a module and a test of
  its place in a unit.
- Added the bootstrap `ingots/operation`: an operation with its parameters in a
  module and a test running it through the runner of the operations.
- Added the bootstrap `ingots/permission-flags`: the permission flags of a unit in
  its package and a test of their binding.
- Added the bootstrap `ingots/project`: the settings and logging units of
  a project, the project, an entry point and a test, as a package or,
  with no name, as a flat application.
- Added the bootstrap `ingots/test-case`: the test case of a project, run on a
  project of the fixture.
- Added the domain `ingots` of py-bootstrap with the bootstrap `ingots/unit`:
  the package of a unit and its test, into the package `parent`.
- The bootstraps tell after a build what is left to the author: the slot, the
  factory, the flags to bind, the folders of tests that need an `__init__.py`.

### Changed
- The bootstraps `unit`, `entity`, `component`, `operation`, `command` and
  `permission-flags` require `--parent`. A long import line in a generated test is
  no longer wrapped; run black on the result.

## [0.39.0] - 2026-12-04
### Added
- Added `PERF_MIN_CHANGE`, 3 by default: `perf analyze` marks a change `*` only when the rounds of the roles do not overlap and it is that many percent at least, so that the noise of a quiet host is not told a change.
- Added the bound class of a `Factory`, its second argument, a subclass of `BoundFactory`: `Factory(Order, BoundForm)` is a `BoundForm[Order]` on the instance, a subclass declaring it again with that class or one extending it. `BoundFactory` gives `full_name`, the place of the entities it creates, and is no longer final.

### Changed
- Changed the caller of the commands running an operation to the operator, `Caller(uid="cli", is_root=True)`, built by `BaseOperationCommand._get_caller()`, no constant giving the root; `operations.create_metadata()` takes its arguments by keyword, `caller=` and `run_uid=`, the caller `ANONYMOUS` unless given.
- Moved `BaseOperationCommand` from `ingots.defaults.operations` to the command line, `ingots.defaults.cli`: the operations import nothing of it.

### Removed
- Removed `CallersProvider` and the slot `callers` of `OperationsUnit`: the caller of a call that tells no one is the constant `ANONYMOUS`, with no permissions, an operation open to anyone requiring nothing; a caller with what anyone may in an application is of the addon that knows it, the auth for one.

## [0.38.0] - 2026-11-26
### Added
- The completion of the command line by bash: `completion bash` prints its
  script, built from the classes, no Python run on Tab; each node completes
  its sub-commands and its options, an option its value after a space or an
  `=`, by its `choices` or by the hook of its node, `_cli_complete()`, which
  gives a `CliCompletion`: the names of the configs after `--config`, the
  paths of the components after `--component`, the files after
  `--configs-file`. A console script is completed by its name; a script,
  `./manage.py`, `python manage.py`, `uv run manage.py`, by its absolute path;
  a module, `python -m shop`, `uv run -m shop`, by its name; any other line
  by the completion bound to the name before, or loaded for it. A command is
  quiet by `cli_is_quiet`: no configs printed on configuring unless asked;
  the commands printing for an operator or a shell are. `examples/demo` is an
  application of the defaults run by `./manage.py`.

### Changed
- The command line is a domain of the defaults, `ingots.defaults.cli`, the
  unit `cli` of the project: its root `CliUnit` takes the options of the
  project, `--config` and `--configs-file`, read from `project.cli.cli_args`,
  and the commands of the defaults; its sub-commands are groups of commands,
  `CommandsUnit`, a slot of one holding a group or a command, else the class
  fails. The domains hold no command: `SettingsUnit`, `LoggingUnit` and
  `ComponentsUnit` are plain units, their commands in `SettingsCommandsUnit`,
  `LoggingCommandsUnit` and `ComponentsCommandsUnit`. An addon extends the
  root with the group of its commands, `AuthCliUnit(CliUnit)`, and an
  application joins the roots of its addons, as it joins their settings. The
  name of a slot is its sub-command: `cli_name` is gone. The command lines
  stay as they were. `ingots.testing` gives `TestingCommandsUnit` and
  `TestingCliUnit`, `TestingUnit` gone; `ingots.perf` gives
  `PerfCommandsUnit`, `PerfCliUnit` and `PerfStandProject`, the base of the
  project of a scenario, `PerfUnit` a plain unit.
- `IS_PRINT_CONFIGS` is off by default: `settings list` prints the configs on
  demand. Printed on configuring, they go to the standard error, as the logs
  do, so that the output of a command is its own; `settings list` prints them
  to the standard output.

### Fixed
- A command line missing its sub-command names the sub-commands it takes,
  `{settings,logging,...}`, not the internal `_cli_level_0`.

### Removed
- `ingots.puer.cli` and `CliProject`: the command line moved to
  `ingots.defaults.cli`, `ingots.defaults.Project` no longer a node of it;
  `ProjectCliArgs` is in `ingots.defaults.cli`.

## [0.37.0] - 2026-11-24
### Added
- The events, `ingots.defaults.events`, `project.events` of the defaults: an
  event is a fact of a domain, a frozen dataclass, its subscribers the
  operations of a `Factories` in the unit of its domain, `ev_<name>`.
  `publish(subscribers, event, metadata)`, not awaited, runs them in the
  background by `run_each_in_group`, for the caller of the publisher; inside
  `hold()`, when the outermost hold ends, raising or not, its scope dropping
  them by `discard()`, as the facade of the transactions of an addon does on
  a rollback. The project waits for the subscribers running when it shuts
  down, before its components, `join()`.
- `run_each_in_group()` of the operations and their runner runs the
  operations of a `Factories` each on its own: one its caller may not run
  skipped, the others run together to their end, a refusal and a failure
  logged at `WARNING`, none raised; for operations independent of each
  other, the subscribers of an event.

### Changed
- A slot declared again in a subclass is checked for its kind alone when the
  class is created, a `Slot` replaced by a `Slot`, a `Factory` by a
  `Factory`: the class it holds is for mypy to check against the type of the
  slot of the base, which an annotation may widen, `notifier: Slot[BaseNotifier]
  = Slot(MailNotifier)` letting a subclass hold a sibling of the default. A slot
  the subclass inherits from one of bases holding different slots must still
  hold a subclass of what each holds, the new hook `_joins()` of a kind of
  slot telling it: the order of the bases picks none silently.
- The operations runner logs a run that succeeds, `started` and `done`, at `DEBUG` alone: a server pays no line of the logs for each of its calls; a failure stays at `INFO`.
- `run_group()` of the operations and their runner is `run_all_in_group()`
  now, beside `run_each_in_group()`: it runs a group as a whole, the caller
  checked for every operation before any runs, the failures raised
  together. Breaking: a call of `run_group()` moves to `run_all_in_group()`.

## [0.36.0] - 2026-11-20
### Added
- The config `ListConfig`: items of one type, as many as given, `ListConfig(int, (1, 2, 4))`.
- The load of a project, `ingots.perf`: a scenario a module of a stand giving its `PerfProject` with the unit `perf`, its `LoadGroup` of `LoadClient`s, its `CsvSeed`; the commands `perf plan`, `seed`, `point`, `smoke` against a target up, and `analyze`, the candidate against the baseline by `MedianAnalysis`; the configs files of the stand and of the scenario found beside the module, the relative paths of a run of the stand, its modules importing.

## [0.35.1] - 2026-11-17
### Added
- `ingots.testing.TestingProject`, a project whose tests run by its own
  command, `testing run`, configured as the project is, its fixtures taking
  what the command took; the options of unittest, `-k`, `-v`, `--failfast`
  and the names of the tests; `TestsFailedError` and `OutsideRunError`.

## [0.35.0] - 2026-11-17
### Added
- `ingots.testing`: `ProjectFixture` and `ProjectTestCase`, the project of a
  test case created and configured for each test in its event loop, by its own
  configs, not by the environment, and shut down after it; the config
  `IS_CONFIGURE_LOGGING`, off leaving the logging of the process to its owner.

### Changed
- A `ConfigsError`, now a `UserError` of `ingots.puer`, fails a run by its message, no traceback: a runner logs a user error so.
- `EnumConfig` takes a member name in any case, `none` for `NONE`; a name matching several members only by case is ambiguous.

## [0.34.0] - 2026-11-14
### Changed
- An entity is created by its owner, the slot or the factory of its
  attribute, `create_entity()` of the slot: its place first, then its
  `__init__`, which takes nothing now, the place known in it. An entity knows
  its `parents`, weak references from the project to the owner of its slot,
  `project` the first and `parent` the last, its `name`, that of the slot,
  its `full_name`, the dotted path from the project, built once, and
  `find_parent(kind)`, the nearest parent of a kind. An `__init__` taking the
  project, `super().__init__(project)`, moves to `__init__(self)`, and an
  entity made out of the slots, `Entity(project)`, to
  `create_entity(cls, parent)`, at the name of its class by default. A kind
  of slot gives its entities more before their `__init__` by the hook
  `_prepare_entity()`. No entity is created for a project gone. A component
  is named in the messages by its full name.
- The permissions are of the units owning operations: `PermissionFlags`
  takes no `domain=` now, its flags nested in the unit or next to it, bound
  by its slot `permissions`, a `PermissionsSlot`, in a unit mixing
  `OperationsOwner` in; their domain is the full name of the unit, and a unit
  placed twice is of two domains. On the class the slot gives the enum,
  `flags`; on a unit a `BoundPermissions`, created once, `flags` and
  `domain`, called with flags for their mask. `Permissions` takes masks by
  domain only, a flag alone telling no domain. An operation declares no
  constant `PERMISSIONS` any more: its hook `_get_permissions()`, abstract,
  builds them by the permissions of the unit it reaches, its parent
  narrowed, so that mypy checks the flags and the hook, an operation
  forgetting it refused where a factory takes it; run anyway, it is refused
  to all. An integration adds the permissions of the operations it runs.

### Removed
- The constants `ROOT_CALLER` and `ANONYMOUS_CALLER` of
  `ingots.defaults.operations`, deprecated since 0.33.2: the root is
  `operations.callers.ROOT`, the anonymous caller
  `operations.callers.get_anonymous()`, with what the application gives
  anyone.

## [0.33.2] - 2026-11-13
### Added
- The callers every project has, `operations.callers`, a `CallersProvider`:
  the root, its attribute `ROOT`, and the anonymous one, `get_anonymous()`,
  with what anyone may, nothing by default, which an application or an addon
  adds to by the hook `_get_anonymous_permissions()`, each to what its base
  gives. A command running an operation runs as `operations.callers.ROOT`.
  The module `caller` of the operations is merged into `callers`; the names
  stay exported from `ingots.defaults.operations`.

### Deprecated
- `ROOT_CALLER` and `ANONYMOUS_CALLER` of `ingots.defaults.operations`, to
  be removed in 0.34: the root is `operations.callers.ROOT`, the anonymous
  caller `operations.callers.get_anonymous()`, which has what the
  application gives anyone.

## [0.33.1] - 2026-11-12
### Added
- Operations independent of each other run together:
  `OperationsUnit.run_group()` runs the operations of a `Factories`, a new
  slot of several classes, concurrently with the same parameters, checking
  the caller for every one before any runs, their failures raised together
  in an `ExceptionGroup`, their results in `OperationsResults`, by class.

### Changed
- `BaseSlot` holds no class any more: a slot of one class extends
  `BaseClassSlot`, which has `cls`, one of several `BaseClassesSlot`.
  `SlotsOwner.slots_iter()` and `slots_walk()` give the slots of one class
  only, typed `BaseClassSlot`.

## [0.33.0] - 2026-11-09
### Added
- `BaseOperationCommand` runs an operation from the command line: a command
  gives it in `_get_operation()` and calls `run_operation()`, which gives the
  result; the caller is the root unless `_get_caller()` says otherwise.

### Changed
- The units that only group others are named by their kind, as ADR 0014 of
  the ecosystem says: `Settings` is `SettingsUnit`, `Logging` `LoggingUnit`,
  `Components` `ComponentsUnit` and `Operations` `OperationsUnit`; the names
  of their slots stay.
- What a caller needs to run an operation is its `get_permissions()`: the hook
  `_get_permissions()` gives the constant `PERMISSIONS` by default, and an
  operation whose permissions depend on its project overrides it. The runner
  creates the operation, asks it and gives the permissions to the checker:
  `PermissionsChecker.check(operation_cls, required, metadata)`. An operation
  declaring neither raises `TypeError` when its class is created, not on its
  run; a refused caller now costs an instance of the operation, not run.

## [0.32.3] - 2026-11-01
### Added
- `Operations.run()` and `run_safe()` run an operation with the runner of
  the unit: `project.operations.run(project.shop.pay, parameters, metadata)`.

## [0.32.2] - 2026-10-28
### Added
- A command or a CLI unit names its sub-command with `cli_name`, taken from
  its slot when empty; two slots of a unit giving the same sub-command are
  refused with a `TypeError`.

## [0.32.1] - 2026-10-26
The changes of 0.32.0, on PyPI: the release of 0.32.0 stopped at the test of the package from TestPyPI, which holds it alone.

## [0.32.0] - 2026-10-26
### Added
- Added `Factory`, the slot of an entity for one use at a time: on the instance it is a `BoundFactory` creating a new entity on every call, `project.shop.pay()`, and giving its class as `cls`, owned by the caller, so the project neither walks nor shuts it down; a component or a unit takes a `Slot`. Both extend `BaseSlot`, which `slots_iter()` and `slots_walk()` now give; `slots_find_entity()` finds the entities of slots only.
- Added the operations of the defaults: a `BaseOperation`, typed by its parameters and its result, declares the `Permissions` it requires, the flags of their domains in a `PermissionFlags` (explicit bits, 31 per domain, for masks stored and sent between services), and runs in `_run()`; the unit of its domain declares it as a `Factory`. `project.operations.create_metadata(caller, run_uid=request_id)` prepares the `OperationMetadata` of a run, and `project.operations.runner.run(project.shop.pay, parameters, metadata)` runs a new instance with the uids of the run and of the caller in the log context; an operation runs others with the same metadata, as one run, and `run_safe()` gives `None` for one that fails, logging it. `operations.checker` lets a `Caller` run each or raises `OperationPermissionsError`; an exception of an operation is raised as it is.

### Changed
- A failed stage of the runner, a failed stop of the workflow and a component failing to shut down log the `repr()` of the exception in the message, its message and its context, `failed: RuntimeError('boom')`, before the traceback: the `str()` of an exception following the pattern of Ingots holds its message only.

## [0.31.0] - 2026-10-24
### Changed
- Joining units fails when the class is created instead of losing a source: settings must list in `LOADERS` the loaders of all their bases, and the formats of a file loader may not share an extension.

## [0.30.1] - 2026-10-22
### Fixed
- A project of the defaults reads its environment variables with the prefix `INGOT` unless it sets its own `env_configs_prefix`, instead of failing: an addon run on its own no longer repeats the prefix of the ecosystem.

## [0.30.0] - 2026-10-22
### Added
- Added `ingots.defaults` with its `Project` and the first standard unit, `settings`: typed, read-only configs in one flat namespace per project (`Configs`), extended by addons through slots, with configs for the built-in scalar types, dates and times, enums, logging levels and tuples. The values are applied once while the project is configured and printed when `IS_PRINT_CONFIGS` is on; `settings list` prints them on demand.
- Added the components: entities holding a resource, a server or a client, configured on first `await` and shut down with the project. A `Component` is an entity with a `SHUTDOWN_ORDER` and two hooks, `_configure()` and `_shut_down()`, in a plain slot; awaiting it, which is `@typing.final`, configures it once, through its project, which keeps the configured components. Shutting the project down shuts the configured components down by order, 1 to 9, and the project's `state` keeps any from being configured afterwards; components waiting for each other fail instead of hanging. The `components` unit of the defaults lists them (`components list`) and runs any of them until stopped (`components run-forever --component PATH`). `slots_find_path(entity)` gives the path of an entity under a project or a unit.
- Added the core of PUER in `ingots.puer`: `Project`, `Unit` and `Entity`, and `Slot`, a typed descriptor through which a project or a unit declares a child entity, created on first access and customized by declaring the slot again with a subclass (ADR 0004). Slot conflicts between bases are rejected when the class is created, a slot cannot be assigned on an instance, and entities hold their project through a weak reference.
- Added the hooks of the PUER flow: the framework keeps the flow in its hands, `runner.run()` and the `slots_` methods are `@typing.final`, and a subclass overrides the hooks, whose names start with an underscore. The runner awaits `Project._configure()`, runs the workflow and shuts the project down, which runs `Project._shut_down()`; neither needs `super()` for the framework. `BaseRunner` takes `_prepare_run()`, `_run_workflow()`, `_stop_workflow()` and `_create_project()`, `BaseCommand` takes `_run()` and `_stop()`, `CliNode` takes `_cli_prepare_parser()` and `_cli_build_args()`. Ingots checks its overrides with mypy's `explicit-override`, and the docs mark them with `@typing.override`.
- Added the logging of the defaults: `configure_startup_logging()` logs from the start of the process, then the `Logging` unit of `Project` configures the logging from the `LOGGING_*` configs of `Configs` once the settings are configured; `app logging info` prints the configuration. A `LogContextVar` puts a value bound in the context, a request id for example, into every log record. A `LogLevelConfig` prints the name of its level.
- Added the overrides of the settings: the configs are loaded from INI and JSON files (`--configs-file`), from the environment variables with the project's `env_configs_prefix` and from `--config NAME=value`, the later winning, then converted and applied in a second phase. A wrong override is logged and ignored, or, with `IS_STRICT_CONFIGS` on, fails the configuration with every problem at once. A source of another kind is a loader in a slot of `Settings`, listed in `Settings.LOADERS`. Joining the configs of addons fails when two of them declare one config name.
- Added the runner and the command line of PUER. `BaseRunner` runs a project in three stages - configures it, runs a workflow, shuts it down whatever happened - and drops it; each SIGINT/SIGTERM insists more: the first asks the workflow to stop and cancels it after the graceful timeout, the second cancels the current stage, the third kills the process. `ingots.puer.cli` builds the command line from the project's slots - `CliUnit` sub-commands and `BaseCommand` commands, each node adding its own options - through `CliParser`, which a runner may replace, and `CommandRunner` runs the chosen command, creating only the units on its path.
- Added the walks of the slots: projects and units walk their slots by the kind of entity, `slots_iter()`, `slots_walk()` with dotted paths, `slots_find_entity(path, kind)` and `slots_walk_entities()`. `Project.state`, a `ProjectState`, tells where the project is in its life: active, shutting down, shut down.
- Rewrote Ingots from scratch around static composition, with the development automation - `make check` (lint, tests on the working tree and on the built wheel for every supported Python, documentation build, changelog check), towncrier news fragments, the Sphinx documentation for Read the Docs and the `ci` workflow running the same targets.
