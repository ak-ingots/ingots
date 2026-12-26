"""The configs of a project: their defaults, applied once, joined, printed."""

import contextlib
import io
import os
import typing as t
from unittest import mock

from ingots.defaults.cli import CommandRunner
from ingots.defaults.settings.configs import (
    BoolConfig,
    Configs,
    IntConfig,
    get_config,
)

from .settings_fixtures import AppProject, DbConfigs, Mode
from tests import TestCase


class ApplyTestCase(TestCase):
    def test_applying_sets_the_values_of_this_project_only(self) -> None:
        project, other = AppProject(), AppProject()
        project.settings.configs.apply({"HTTP_PORT": 9090})
        self.assertEqual(project.settings.configs.HTTP_PORT, 9090)
        self.assertEqual(project.settings.configs.DB_MODE, Mode.SAFE)
        self.assertEqual(other.settings.configs.HTTP_PORT, 8080)

    def test_the_values_are_applied_once(self) -> None:
        project = AppProject()
        configs = project.settings.configs
        configs.apply({})
        with self.assertRaisesRegex(RuntimeError, "the values are applied"):
            configs.apply({"HTTP_PORT": 9090})
        self.assertEqual(configs.HTTP_PORT, 8080)

    def test_applying_checks_every_value_first(self) -> None:
        project = AppProject()
        configs = project.settings.configs
        with self.assertRaisesRegex(KeyError, "no config 'HTTP_PROT'"):
            configs.apply({"HTTP_PORT": 9090, "HTTP_PROT": 9090})
        with self.assertRaisesRegex(TypeError, "DB_NAME: 1 is not a str"):
            configs.apply({"HTTP_PORT": 9090, "DB_NAME": 1})
        self.assertEqual(configs.HTTP_PORT, 8080)
        configs.apply({"HTTP_PORT": 9090})
        self.assertEqual(configs.HTTP_PORT, 9090)

    def test_a_config_cannot_be_assigned(self) -> None:
        project = AppProject()
        with self.assertRaisesRegex(AttributeError, "HTTP_PORT is read-only"):
            project.settings.configs.HTTP_PORT = 9090  # type: ignore[assignment]


class JoinedConfigsTestCase(TestCase):
    def test_unrelated_configs_of_one_name_clash(self) -> None:
        class OneConfigs(Configs):
            TIMEOUT = IntConfig(1)

        class OtherConfigs(Configs):
            TIMEOUT = IntConfig(2)

        with self.assertRaisesRegex(
            TypeError,
            r"BothConfigs: \S*OneConfigs.TIMEOUT and \S*OtherConfigs.TIMEOUT are "
            r"different configs: rename one, or declare \S*BothConfigs.TIMEOUT$",
        ):

            class BothConfigs(OneConfigs, OtherConfigs):
                pass

        class ResolvedConfigs(OneConfigs, OtherConfigs):
            TIMEOUT = IntConfig(3)

        class LaterConfigs(ResolvedConfigs, DbConfigs):
            pass

        self.assertEqual(get_config(LaterConfigs, "TIMEOUT").default, 3)

    def test_an_override_of_a_common_ancestor_wins(self) -> None:
        class LoudConfigs(Configs):
            IS_PRINT_CONFIGS = BoolConfig(True)

        class JoinedConfigs(DbConfigs, LoudConfigs):
            pass

        self.assertTrue(get_config(JoinedConfigs, "IS_PRINT_CONFIGS").default)

    def test_two_overrides_of_one_config_clash(self) -> None:
        class QuietConfigs(Configs):
            IS_PRINT_CONFIGS = BoolConfig(False)

        class LoudConfigs(Configs):
            IS_PRINT_CONFIGS = BoolConfig(True)

        with self.assertRaisesRegex(TypeError, "QuietConfigs.IS_PRINT_CONFIGS"):

            class JoinedConfigs(QuietConfigs, LoudConfigs):
                pass


class PrintTestCase(TestCase):
    @t.override
    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, clear=True))

    def list_configs(self, *argv: str) -> tuple[str, str]:
        """What ``settings list`` prints, and what is told on the way."""
        with (
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            code = CommandRunner(AppProject, [*argv, "settings", "list"]).run()
        self.assertEqual(code, 0)
        return out.getvalue(), err.getvalue()

    def test_the_configs_are_printed_on_demand_the_secrets_masked(self) -> None:
        out, err = self.list_configs()
        self.assertEqual(out, PRINTED)
        self.assertNotIn("Configs:", err)

    def test_the_configs_are_printed_on_configuring_when_asked(self) -> None:
        options = ("--config", "IS_PRINT_CONFIGS=on", "--config", "DB_MODE=FAST")
        out, err = self.list_configs(*options)
        printed = PRINTED.replace("Mode.SAFE", "Mode.FAST").replace(
            "IS_PRINT_CONFIGS = False", "IS_PRINT_CONFIGS = True"
        )
        self.assertEqual(out, printed)
        # a diagnostic, the logs of the run after it
        self.assertTrue(err.startswith(printed), err)


PRINTED = f"""\
Configs:
DB_MODE = Mode.SAFE
DB_NAME = app
HTTP_BIND = ('localhost', 8080)
HTTP_PORT = 8080
HTTP_TOKEN = ***
IS_CONFIGURE_LOGGING = True
IS_PRINT_CONFIGS = False
IS_STRICT_CONFIGS = False
LOGGING_DEFAULT_FORMAT = {Configs.LOGGING_DEFAULT_FORMAT.default}
LOGGING_DISABLE_EXISTING_LOGGERS = False
LOGGING_ENABLE_ROOT_LOGGER = False
LOGGING_INGOTS_FORMAT = {Configs.LOGGING_INGOTS_FORMAT.default}
LOGGING_INGOTS_LEVEL = INFO
LOGGING_ROOT_LOGGER_LEVEL = INFO
------------
"""
