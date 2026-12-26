import argparse
import asyncio
import contextlib
import gc
import io
import os
import sys
import typing as t
from dataclasses import dataclass
from unittest import mock

from ingots.defaults import Project
from ingots.defaults.cli import (
    BaseCommand,
    CliParser,
    CliTree,
    CliUnit,
    CommandRunner,
    CommandsUnit,
    ProjectCliArgs,
)
from ingots.defaults.components import ComponentsUnit
from ingots.puer import Slot

from .cli_fixtures import (
    EVENTS,
    PROJECTS,
    RECEIVED,
    GreetArgs,
    GreetingsArgs,
    ShopCliUnit,
    ShopProject,
)
from tests import TestCase


def list_tree(tree: CliTree, indent: str = "") -> list[str]:
    acc = []
    for child in tree.children:
        acc.append(f"{indent}{child.name} {'.'.join(child.path)}")
        acc.extend(list_tree(child, indent + "  "))
    return acc


class CliTreeTestCase(TestCase):
    def test_the_tree_follows_the_slots_in_declaration_order(self) -> None:
        self.assertEqual(
            list_tree(CliParser(ShopProject, CommandRunner).tree),
            [
                "settings settings",
                "  list settings.list",
                "logging logging",
                "  info logging.info",
                "components components",
                "  list components.list",
                "  run-forever components.run_forever",
                "completion completion",
                "  bash completion.bash",
                "greetings greetings",
                "  greet greetings.greet",
                "  whisper greetings.whisper",
                "server server",
                "  serve server.serve",
                "  run-stubborn server.run_stubborn",
                "fail fail",
            ],
        )

    def test_a_group_holds_only_commands_and_groups(self) -> None:
        with self.assertRaisesRegex(
            TypeError, "Mixed.components: ComponentsUnit is not on the command line"
        ):

            class Mixed(CommandsUnit):
                components = Slot(ComponentsUnit)

    def test_a_runner_takes_its_own_parser(self) -> None:
        class SnakeCaseParser(CliParser):
            @t.override
            def _get_cli_name(self, slot_name: str) -> str:
                return slot_name

        class Runner(CommandRunner):
            cli_parser_cls = SnakeCaseParser

        with contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit):
                Runner(ShopProject, ["server", "run-stubborn"]).run()
        self.assertIn("{serve,run_stubborn}", err.getvalue())


class HelpTestCase(TestCase):
    def get_help(self, *argv: str) -> str:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            with self.assertRaises(SystemExit) as exit:
                CommandRunner(ShopProject, [*argv, "--help"]).run()
        self.assertEqual(exit.exception.code, 0)
        return out.getvalue()

    def test_the_help_of_the_root(self) -> None:
        text = self.get_help()
        self.assertIn("The shop.", text)
        self.assertIn("--graceful-timeout SECONDS", text)
        self.assertIn("--config NAME=value", text)

    def test_a_group_shows_the_first_line_of_the_description_of_a_command(self) -> None:
        self.assertRegex(self.get_help("greetings"), r"greet +Greets someone\.\n")
        self.assertNotIn("Politely.", self.get_help("greetings"))
        self.assertIn("Politely.", self.get_help("greetings", "greet"))

    def test_a_command_is_required(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as exit:
                CommandRunner(ShopProject, ["greetings"]).run()
        self.assertEqual(exit.exception.code, 2)
        self.assertIn("arguments are required: {greet,whisper}", err.getvalue())


class CommandRunnerTestCase(TestCase):
    @t.override
    def setUp(self) -> None:
        for recorded in (EVENTS, PROJECTS, RECEIVED):
            recorded.clear()

    def test_every_node_on_the_path_gets_its_arguments(self) -> None:
        argv = ["greetings", "--loud", "greet", "--name", "Bo"]
        self.assertEqual(CommandRunner(ShopProject, argv).run(), 0)
        self.assertEqual(EVENTS, ["configure", "hello Bo", "shut down"])
        self.assertEqual(
            RECEIVED, [ProjectCliArgs(), GreetingsArgs(loud=True), GreetArgs("Bo")]
        )

    def test_a_node_off_the_path_has_no_arguments(self) -> None:
        project = ShopProject()
        greet = project.cli.greetings.greet
        with self.assertRaisesRegex(RuntimeError, "not on the path"):
            greet.cli_args

    def test_a_run_creates_only_the_nodes_on_its_path(self) -> None:
        created: list[object] = []

        class RecordingCommand(BaseCommand):
            project: "Project"

            @t.override
            async def _run(self) -> None:
                cli = self.project.cli
                created.extend(type(node) for node in cli.slots_walk_entities())

        class RecordingCliUnit(CliUnit):
            record = Slot(RecordingCommand)

        class RecordingProject(Project):
            cli = Slot(RecordingCliUnit)

        CommandRunner(RecordingProject, ["record"]).run()
        self.assertEqual(created, [RecordingCommand])

    def test_the_arguments_of_the_process_by_default(self) -> None:
        argv = ["shop", "greetings", "greet", "--name", "Ann"]
        with mock.patch.object(sys, "argv", argv):
            CommandRunner(ShopProject).run()
        self.assertEqual(EVENTS, ["configure", "hello Ann", "shut down"])

    def test_a_failing_command_exits_with_1_and_still_shuts_down(self) -> None:
        self.assertEqual(CommandRunner(ShopProject, ["fail"]).run(), 1)
        self.assertEqual(EVENTS, ["configure", "shut down"])

    def test_a_signal_asks_the_command_to_stop(self) -> None:
        self.assertEqual(CommandRunner(ShopProject, ["server", "serve"]).run(), 0)
        self.assertEqual(
            EVENTS, ["configure", "serving", "stop", "served", "shut down"]
        )

    def test_the_graceful_timeout_comes_from_the_command_line(self) -> None:
        argv = ["--graceful-timeout", "0.05", "server", "run-stubborn"]
        self.assertEqual(CommandRunner(ShopProject, argv).run(), 1)
        self.assertEqual(EVENTS, ["configure", "cancelled", "shut down"])

    def test_the_graceful_timeout_must_be_positive(self) -> None:
        for value in ("0", "-1", "soon"):
            with (
                self.subTest(value),
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit) as exit,
            ):
                CommandRunner(ShopProject, ["--graceful-timeout", value, "fail"]).run()
            self.assertEqual(exit.exception.code, 2)

    def test_the_debug_option_runs_the_loop_in_debug_mode(self) -> None:
        modes: list[bool] = []

        class DebugProject(ShopProject):
            @t.override
            async def _configure(self) -> None:
                modes.append(asyncio.get_running_loop().get_debug())

        CommandRunner(DebugProject, ["greetings", "greet"]).run()
        CommandRunner(DebugProject, ["--debug", "greetings", "greet"]).run()
        self.assertEqual(modes, [False, True])

    def test_the_runner_drops_the_project_when_done(self) -> None:
        gc.disable()
        try:
            runner = CommandRunner(ShopProject, ["greetings", "greet"])
            runner.run()
            [ref] = PROJECTS
            self.assertIsNone(ref(), "something keeps the project alive")
        finally:
            gc.enable()


@dataclass(frozen=True, slots=True, kw_only=True)
class VerboseCliArgs(ProjectCliArgs):
    verbose: bool


class VerboseCliUnit(ShopCliUnit):
    """Adds an option of its own to those of the defaults."""

    @t.override
    @classmethod
    def _cli_prepare_parser(cls, parser: argparse.ArgumentParser) -> None:
        super()._cli_prepare_parser(parser)
        parser.add_argument("--verbose", action="store_true")

    @t.override
    @classmethod
    def _cli_build_args(cls, namespace: argparse.Namespace) -> VerboseCliArgs:
        configs = super()._cli_build_args(namespace).configs
        return VerboseCliArgs(configs=configs, verbose=namespace.verbose)


class VerboseProject(ShopProject):
    cli = Slot(VerboseCliUnit)


class QuietCommandTestCase(TestCase):
    @t.override
    def setUp(self) -> None:
        RECEIVED.clear()

    def test_a_quiet_command_prints_no_configs_unless_asked(self) -> None:
        argv = ["--config", "IS_PRINT_CONFIGS=on", "greetings", "whisper"]
        CommandRunner(ShopProject, argv).run()
        self.assertEqual(
            RECEIVED[0],
            ProjectCliArgs(
                configs=(("IS_PRINT_CONFIGS", "off"), ("IS_PRINT_CONFIGS", "on"))
            ),
        )

    def test_a_quiet_command_keeps_the_other_options_of_the_root(self) -> None:
        CommandRunner(VerboseProject, ["--verbose", "greetings", "whisper"]).run()
        self.assertEqual(
            RECEIVED[0],
            VerboseCliArgs(configs=(("IS_PRINT_CONFIGS", "off"),), verbose=True),
        )

    def test_a_root_of_other_arguments_is_left_as_it_is(self) -> None:
        class OwnCliUnit(ShopCliUnit):
            @t.override
            @classmethod
            def _cli_build_args(cls, namespace: argparse.Namespace) -> t.Any:
                return "own"

        class OwnProject(ShopProject):
            cli = Slot(OwnCliUnit)

        CommandRunner(OwnProject, ["greetings", "whisper"]).run()
        self.assertEqual(RECEIVED[0], "own")

    def test_the_commands_printing_for_an_operator_are_quiet(self) -> None:
        self.enterContext(
            mock.patch.dict(os.environ, {"INGOT_IS_PRINT_CONFIGS": "on"}, clear=True)
        )
        for argv in (
            ["settings", "list"],
            ["logging", "info"],
            ["components", "list"],
            ["completion", "bash", "--command", "shop"],
        ):
            with (
                self.subTest(argv),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()) as err,
            ):
                self.assertEqual(CommandRunner(Project, argv).run(), 0)
                self.assertNotIn("Configs:", err.getvalue())
