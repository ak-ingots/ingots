"""
The project of a test case: each test here declares a test case, out of the
discovery of the suite, runs it and looks at what its projects went through.
"""

import asyncio
import contextlib
import io
import os
import typing as t
import unittest
from unittest import mock

from ingots.defaults import Project
from ingots.defaults.settings import SettingsUnit
from ingots.defaults.settings.configs import Configs, StrConfig
from ingots.puer import ProjectState, Slot
from ingots.testing import ProjectFixture, ProjectTestCase

from tests import TestCase

# what happened: the tests, the names of the projects configured and shut down
EVENTS: list[str] = []


class CacheConfigs(Configs):
    CACHE_NAME = StrConfig("cache")


class CacheSettingsUnit(SettingsUnit):
    configs = Slot(CacheConfigs)


class CacheProject(Project):
    env_configs_prefix = "TEST"
    settings = Slot(CacheSettingsUnit)

    @t.override
    async def _configure(self) -> None:
        await super()._configure()
        EVENTS.append(f"configure {self.settings.configs.CACHE_NAME}")

    @t.override
    async def _shut_down(self) -> None:
        EVENTS.append(f"shut down {self.settings.configs.CACHE_NAME}")
        await super()._shut_down()


class ServerMixin:
    """A fixture of a mixin, given to a contract as an addon gives its own."""

    server = ProjectFixture(CacheProject, configs={"CACHE_NAME": "server"})

    async def create_project(self) -> CacheProject:
        return self.server


class ProjectFixtureTestCase(TestCase):
    @t.override
    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, clear=True))
        EVENTS.clear()

    def run_case(self, case: type[unittest.TestCase]) -> unittest.TestResult:
        result = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromTestCase(case).run(result)
        return result

    def assertPasses(self, case: type[unittest.TestCase]) -> None:
        result = self.run_case(case)
        self.assertEqual([*result.errors, *result.failures], [])
        self.assertGreater(result.testsRun, 0)

    def test_each_test_has_a_project_of_its_own_shut_down_after_it(self) -> None:
        seen: list[CacheProject] = []

        class TwoTestCase(ProjectTestCase):
            project = ProjectFixture(CacheProject)

            async def test_first(self) -> None:
                t.assert_type(self.project, CacheProject)
                self.assertIs(self.project, self.project)
                self.assertIs(self.project.state, ProjectState.ACTIVE)
                seen.append(self.project)

            async def test_second(self) -> None:
                await self.test_first()
                raise AssertionError("shut down whatever the test raised")

        self.assertEqual(len(self.run_case(TwoTestCase).failures), 1)
        first, second = seen
        self.assertIsNot(first, second)
        self.assertEqual(EVENTS, ["configure cache", "shut down cache"] * 2)

    def test_the_project_is_configured_in_the_loop_of_the_test(self) -> None:
        class LoopProject(Project):
            loop: asyncio.AbstractEventLoop

            @t.override
            async def _configure(self) -> None:
                await super()._configure()
                self.loop = asyncio.get_running_loop()

        class LoopTestCase(ProjectTestCase):
            project = ProjectFixture(LoopProject)

            async def test_loop(self) -> None:
                self.assertIs(self.project.loop, asyncio.get_running_loop())

        self.assertPasses(LoopTestCase)

    def test_the_configs_win_over_those_of_every_fixture(self) -> None:
        class ConfigsTestCase(ProjectTestCase):
            quiet = ProjectFixture(CacheProject)
            told = ProjectFixture(
                CacheProject, configs={"CACHE_NAME": "told", "IS_PRINT_CONFIGS": "on"}
            )

            async def test_configs(self) -> None:
                self.assertFalse(self.quiet.settings.configs.IS_PRINT_CONFIGS)
                self.assertFalse(self.quiet.settings.configs.IS_CONFIGURE_LOGGING)
                self.assertTrue(self.told.settings.configs.IS_PRINT_CONFIGS)
                self.assertEqual(self.told.settings.configs.CACHE_NAME, "told")

        with (
            contextlib.redirect_stdout(io.StringIO()),
            mock.patch("logging.config.dictConfig") as dict_config,
        ):
            self.assertPasses(ConfigsTestCase)
        dict_config.assert_not_called()

    def test_the_environment_of_its_prefix_alone_is_hidden(self) -> None:
        class EnvProject(CacheProject):
            @t.override
            async def _configure(self) -> None:
                await super()._configure()
                EVENTS.extend(sorted(os.environ))
                if self.settings.configs.CACHE_NAME == "failing":
                    raise RuntimeError("boom")

        class EnvTestCase(ProjectTestCase):
            project = ProjectFixture(EnvProject)

            async def test_env(self) -> None:
                pass

        class FailingTestCase(EnvTestCase):
            project = ProjectFixture(EnvProject, configs={"CACHE_NAME": "failing"})

        env = {"TEST_CACHE_NAME": "shell", "TESTS": "1", "PATH": "/bin"}
        os.environ.update(env)
        for case, name in ((EnvTestCase, "cache"), (FailingTestCase, "failing")):
            with self.subTest(name):
                EVENTS.clear()
                self.run_case(case)
                self.assertEqual(
                    EVENTS,
                    [f"configure {name}", "PATH", "TESTS", f"shut down {name}"],
                )
                self.assertEqual(dict(os.environ), env)  # given back

    def test_the_fixtures_of_the_bases_come_first_and_shut_down_last(self) -> None:
        class PairTestCase(ServerMixin, ProjectTestCase):
            client = ProjectFixture(CacheProject, configs={"CACHE_NAME": "client"})

            async def test_pair(self) -> None:
                EVENTS.append("test")

        class ReplacingTestCase(PairTestCase):
            server = ProjectFixture(CacheProject, configs={"CACHE_NAME": "other"})

        for case, server in ((PairTestCase, "server"), (ReplacingTestCase, "other")):
            with self.subTest(server):
                EVENTS.clear()
                self.assertPasses(case)
                self.assertEqual(
                    EVENTS,
                    [
                        f"configure {server}",
                        "configure client",
                        "test",
                        "shut down client",
                        f"shut down {server}",
                    ],
                )

    def test_a_contract_reads_the_project_in_its_own_setup(self) -> None:
        class Contract(unittest.IsolatedAsyncioTestCase):
            async def create_project(self) -> CacheProject:
                raise NotImplementedError

            @t.override
            async def asyncSetUp(self) -> None:
                self.name = (await self.create_project()).settings.configs.CACHE_NAME
                await super().asyncSetUp()

            async def test_name(self) -> None:
                self.assertEqual(self.name, "server")

        class ContractTestCase(ServerMixin, ProjectTestCase, Contract):
            pass

        self.assertPasses(ContractTestCase)

    def test_a_project_failing_to_configure_is_shut_down(self) -> None:
        class WrongTestCase(ProjectTestCase):
            project = ProjectFixture(
                CacheProject, configs={"CACHE_PORT": "1", "IS_STRICT_CONFIGS": "on"}
            )

            async def test_never_runs(self) -> None:
                EVENTS.append("test")

        with self.assertLogs("ingots.defaults.settings", "ERROR"):
            [(_, error)] = self.run_case(WrongTestCase).errors
        self.assertIn("ConfigsError", error)
        self.assertEqual(EVENTS, ["shut down cache"])

    def test_a_project_is_read_while_a_test_runs_only(self) -> None:
        class OneTestCase(ProjectTestCase):
            project = ProjectFixture(CacheProject)

            async def test_one(self) -> None:
                self.project

        self.assertIsInstance(OneTestCase.project, ProjectFixture)
        case = OneTestCase("test_one")
        told = "OneTestCase: the project .* while a test runs only"
        with self.assertRaisesRegex(RuntimeError, told):
            case.project
        case.run()
        self.assertEqual(EVENTS, ["configure cache", "shut down cache"])
        with self.assertRaisesRegex(RuntimeError, told):
            case.project
