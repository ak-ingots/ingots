import contextlib
import importlib
import io
import os
import pathlib
import sys
import tempfile
import typing as t
import unittest
from unittest import mock

from ingots.defaults import Project
from ingots.defaults.cli import CommandRunner
from ingots.testing import OutsideRunError, TestsFailedError
from ingots.testing.commands import get_package

from tests import TestCase

RUNS = pathlib.Path(__file__).parent / "runs"


class PlainProject(Project):
    """A project declared in a module, not in the ``__init__`` of a package."""


class RunTestsTestCase(TestCase):
    @t.override
    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, clear=True))
        self.enterContext(mock.patch.object(sys, "path", [str(RUNS), *sys.path]))
        # the scenarios, out of the suite and of mypy: no package holds them
        self.play: t.Any = importlib.import_module("play")
        self.play.SEEN.clear()

    def run_tests(self, *options: str, given: tuple[str, ...] = ()) -> tuple[int, str]:
        """``testing run`` with its options, its project ``given`` others."""
        argv = [
            *("--config", "IS_CONFIGURE_LOGGING=off", *given),
            *("testing", "run", *options),
        ]
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = CommandRunner(self.play.PlayProject, argv).run()
        return code, err.getvalue()

    def list_seen(self) -> list[str]:
        """The scenarios run, in order."""
        return [seen["test"] for seen in self.play.SEEN]

    def test_the_scenarios_are_configured_as_the_command(self) -> None:
        os.environ["PLAY_PLAY_HOST"] = "game.local"
        with tempfile.NamedTemporaryFile("w", suffix=".ini") as file:
            file.write("PLAY_PORT = 50061\nPLAY_NAME = file\n")
            file.flush()
            code, _ = self.run_tests(
                *("-k", "game"),
                given=("--configs-file", file.name, "--config", "PLAY_NAME=run"),
            )
        self.assertEqual(code, 0)
        self.assertEqual(
            self.play.SEEN,
            [
                {
                    "test": "game",
                    "host": "game.local",
                    "port": 50061,
                    "name": "scenario",  # the fixture wins
                    "is_configure_logging": False,  # the run keeps its logging
                    # a project of another class: no run of its own
                    "host of the other": "localhost",
                }
            ],
        )

    def test_all_the_scenarios_of_the_package_run_by_default(self) -> None:
        with self.assertNoLogs("ingots.puer.runner"):
            code, _ = self.run_tests()
        self.assertEqual(code, 0)
        self.assertCountEqual(
            self.list_seen(), ["game", "second", "known bug", "erring", "failing"]
        )

    def test_a_failed_run_fails_the_command_by_its_count(self) -> None:
        with self.assertLogs("ingots.puer.runner", "ERROR") as logs:
            code, err = self.run_tests(given=("--config", "PLAY_NAME=fail"))
        self.assertEqual(code, 1)
        [record] = logs.records
        self.assertEqual(
            record.getMessage(), "the workflow failed: 2 of 5 tests failed"
        )
        self.assertIsNone(record.exc_info)
        self.assertIn("FAIL: test_fails_when_asked", err)

    def test_the_run_stops_at_the_first_failure_when_asked(self) -> None:
        with self.assertLogs("ingots.puer.runner", "ERROR"):
            self.run_tests("--failfast", given=("--config", "PLAY_NAME=fail"))
        self.assertEqual(self.list_seen(), ["erring"])

    def test_the_tests_are_named_as_unittest_names_them(self) -> None:
        for options, seen in (
            (("test_play.PlayScenario.test_the_second",), ["second"]),
            (("-k", "second", "-k", "fails"), ["failing", "second"]),
            (("-k", "*test_the_*"), ["game", "second"]),
        ):
            with self.subTest(options):
                self.play.SEEN.clear()
                code, _ = self.run_tests(*options)
                self.assertEqual(code, 0)
                self.assertEqual(self.list_seen(), seen)

    def test_a_run_of_no_test_fails(self) -> None:
        for options in (
            ("-k", "sceond"),
            ("-k", "test_play.Play*"),  # with a star, the whole name
        ):
            with (
                self.subTest(options),
                self.assertLogs("ingots.puer.runner", "ERROR") as logs,
            ):
                self.assertEqual(self.run_tests(*options)[0], 1)
                self.assertEqual(
                    logs.records[0].getMessage(), "the workflow failed: no test ran"
                )

    def test_a_known_bug_gone_is_told_as_a_failure(self) -> None:
        with self.assertLogs("ingots.puer.runner", "ERROR") as logs:
            code, _ = self.run_tests(given=("--config", "PLAY_NAME=surprise"))
        self.assertEqual(code, 1)
        self.assertEqual(
            logs.records[0].getMessage(), "the workflow failed: 1 of 5 tests failed"
        )

    def test_each_test_is_printed_as_it_runs_when_asked(self) -> None:
        self.assertNotIn("test_the_second", self.run_tests()[1])
        self.assertIn("test_the_second", self.run_tests("-v")[1])

    def test_a_scenario_outside_its_command_tells_the_command(self) -> None:
        self.run_tests()  # a run over leaves nothing
        test_play = importlib.import_module("play.test_play")
        result = unittest.TestResult()
        test_play.PlayScenario("test_the_second").run(result)
        [(_, error)] = result.errors
        self.assertIn("OutsideRunError: run by: python -m play testing run", error)

    def test_the_errors_tell_their_parts(self) -> None:
        failed = TestsFailedError.for_counts(2, 5)
        self.assertEqual(
            (str(failed), failed.failed, failed.run), ("2 of 5 tests failed", 2, 5)
        )
        self.assertEqual(OutsideRunError.for_package("play").package, "play")

    def test_the_package_of_a_project_is_that_of_its_module(self) -> None:
        self.assertEqual(get_package(self.play.PlayProject).__name__, "play")
        self.assertEqual(get_package(PlainProject).__name__, "tests.testing")
