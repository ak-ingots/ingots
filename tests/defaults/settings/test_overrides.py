"""The overrides: which source wins, what is wrong, the strict mode."""

import contextlib
import io
import os
import pathlib
import pickle
import tempfile
import typing as t
from unittest import mock

from ingots.defaults.cli import CommandRunner
from ingots.defaults.settings import ConfigsError
from ingots.defaults.settings.loaders import Overrides

from .settings_fixtures import AppProject, Mode, StrictProject
from tests import TestCase

LOGGER = "ingots.defaults.settings"


class ConvertOverridesTestCase(TestCase):
    def test_the_overrides_are_converted_the_later_winning(self) -> None:
        project = AppProject()
        self.assertEqual(
            project.settings.convert_overrides(
                [
                    Overrides("a", {"HTTP_PORT": "1", "DB_MODE": "FAST"}),
                    Overrides("b", {"HTTP_PORT": 2}),
                ]
            ),
            {"HTTP_PORT": 2, "DB_MODE": Mode.FAST},
        )

    def test_wrong_overrides_are_logged_and_ignored_by_default(self) -> None:
        project = AppProject()
        with self.assertLogs(LOGGER, "WARNING") as logs:
            values = project.settings.convert_overrides(
                [
                    Overrides("a", {"HTTP_PORT": "x", "apply": "1"}, ("a: broken",)),
                    Overrides("b", {"HTTP_TOKEN": 12345, "DB_NAME": "shop"}),
                ]
            )
        self.assertEqual(values, {"DB_NAME": "shop"})
        self.assertEqual(
            [(record.levelname, record.getMessage()) for record in logs.records],
            [
                ("WARNING", "a: broken; ignored"),
                ("WARNING", "a: HTTP_PORT: 'x' is not an int; ignored"),
                ("WARNING", "a: no config apply; ignored"),
                ("WARNING", "b: HTTP_TOKEN: cannot convert int '***'; ignored"),
            ],
        )

    def test_wrong_overrides_fail_together_in_the_strict_mode(self) -> None:
        project = StrictProject()
        with (
            self.assertLogs(LOGGER, "ERROR") as logs,
            self.assertRaises(ConfigsError) as raised,
        ):
            project.settings.convert_overrides(
                [Overrides("a", {"HTTP_PORT": "x", "HTTP_PROT": "1"}, ("a: broken",))]
            )
        problems = (
            "a: broken",
            "a: HTTP_PORT: 'x' is not an int",
            "a: no config HTTP_PROT",
        )
        self.assertEqual(raised.exception.problems, problems)
        self.assertEqual([record.getMessage() for record in logs.records], [*problems])

    def test_the_mode_is_read_from_the_overrides_the_later_winning(self) -> None:
        on = Overrides("a", {"IS_STRICT_CONFIGS": "on", "HTTP_PROT": "1"})
        off = Overrides("b", {"IS_STRICT_CONFIGS": "off", "HTTP_PROT": "1"})
        for project_cls in (AppProject, StrictProject):
            with self.subTest(project_cls.__name__):
                project = project_cls()
                self.assertEqual(
                    project.settings.convert_overrides([on, off]),
                    {"IS_STRICT_CONFIGS": False},
                )
                with self.assertRaises(ConfigsError):
                    project.settings.convert_overrides([off, on])

    def test_a_mode_that_does_not_convert_is_strict(self) -> None:
        project = AppProject()
        with self.assertRaises(ConfigsError) as raised:
            project.settings.convert_overrides(
                [Overrides("a", {"IS_STRICT_CONFIGS": "maybe"})]
            )
        self.assertEqual(
            raised.exception.problems, ("a: IS_STRICT_CONFIGS: 'maybe' is not a bool",)
        )

    def test_the_error_survives_pickling(self) -> None:
        for problems, message in [
            (("a: broken",), "1 wrong override of the configs"),
            (("a: broken", "b: broken"), "2 wrong overrides of the configs"),
        ]:
            with self.subTest(message):
                error = ConfigsError.from_problems(problems)
                copy = pickle.loads(pickle.dumps(error))
                self.assertEqual((str(copy), copy.problems), (message, problems))


class CommandLineTestCase(TestCase):
    """The overrides of a run, from its options to its configs."""

    @t.override
    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, clear=True))
        self.tmp = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_the_command_line_wins_over_the_environment_over_files(self) -> None:
        path = self.tmp / "app.ini"
        path.write_text("HTTP_PORT = 1\nDB_NAME = file\nDB_MODE = fast\n")
        os.environ.update({"TEST_HTTP_PORT": "2", "TEST_DB_NAME": "env"})
        argv = ["--config", "HTTP_PORT=3", "--configs-file", str(path)]
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = CommandRunner(AppProject, [*argv, "settings", "list"]).run()
        self.assertEqual(code, 0)
        self.assertIn("HTTP_PORT = 3\n", out.getvalue())
        self.assertIn("DB_NAME = env\n", out.getvalue())
        self.assertIn("DB_MODE = Mode.FAST\n", out.getvalue())

    def test_a_value_may_hold_an_equals(self) -> None:
        argv = ["--config", "DB_NAME=x=y=", "settings", "list"]
        with contextlib.redirect_stdout(io.StringIO()) as out:
            CommandRunner(AppProject, argv).run()
        self.assertIn("DB_NAME = x=y=\n", out.getvalue())

    def test_a_strict_configuration_fails_the_run_without_traceback(self) -> None:
        os.environ["TEST_IS_STRICT_CONFIGS"] = "1"
        argv = ["--config", "HTTP_PORT=x", "settings", "list"]
        with self.assertLogs(level="ERROR") as logs:
            self.assertEqual(CommandRunner(AppProject, argv).run(), 1)
        self.assertEqual(
            [(record.getMessage(), record.exc_info) for record in logs.records],
            [
                ("the command line: HTTP_PORT: 'x' is not an int", None),
                ("configuring failed: 1 wrong override of the configs", None),
            ],
        )

    def test_wrong_options_exit_with_2(self) -> None:
        for option, message in [
            ("--config=HTTP_PORT", "'HTTP_PORT' is not NAME=value"),
            ("--config==1", "'=1' is not NAME=value"),
            (f"--configs-file={self.tmp}", f"{str(self.tmp)!r} is not a file"),
        ]:
            with (
                self.subTest(option),
                contextlib.redirect_stderr(io.StringIO()) as err,
                self.assertRaises(SystemExit) as exit,
            ):
                CommandRunner(AppProject, [option, "settings", "list"]).run()
            self.assertEqual(exit.exception.code, 2)
            self.assertIn(message, err.getvalue())
