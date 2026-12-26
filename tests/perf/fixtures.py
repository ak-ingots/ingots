"""
The project the scenarios of ``stand/`` share, a client of no server, its
calls a turn of the event loop, and the test case running their commands.
"""

import asyncio
import contextlib
import csv
import io
import os
import pathlib
import tempfile
import typing as t
from unittest import mock

from ingots.defaults.settings import SettingsUnit
from ingots.perf import PerfConfigs, PerfStandProject, run_scenario
from ingots.puer import Entity, Slot

from tests import TestCase

STAND = pathlib.Path(__file__).parent / "stand"
SCENARIOS = STAND / "scenarios"


class EchoClient(Entity):
    """The client of the scenarios: an echo of no server."""

    async def echo(self, text: str) -> str:
        await asyncio.sleep(0)
        return text


class ScenariosSettingsUnit(SettingsUnit):
    configs = Slot(PerfConfigs)


class ScenariosProject(PerfStandProject):
    env_configs_prefix = "PERF_TEST"
    settings: Slot[SettingsUnit] = Slot(ScenariosSettingsUnit)
    echo = Slot(EchoClient)


class PerfTestCase(TestCase):
    """Runs the commands of the scenarios, their files in a directory of its own."""

    @t.override
    def setUp(self) -> None:
        env = {k: v for k, v in os.environ.items() if not k.startswith("PERF_TEST_")}
        self.enterContext(mock.patch.dict(os.environ, env, clear=True))
        self.work = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))

    def run_perf(
        self, scenario: str, *command: str, given: tuple[str, ...] = (), **configs: str
    ) -> tuple[int, str, str]:
        """``perf <command>`` of a scenario: its exit code, its output, its errors."""
        configs = {
            "IS_CONFIGURE_LOGGING": "off",
            "PERF_WORK": str(self.work),
            "PERF_REPORTS": str(self.work / "reports"),
            **configs,
        }
        options = [f"--config={name}={value}" for name, value in configs.items()]
        argv = [*given, *options, "perf", *command]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = run_scenario(SCENARIOS / f"{scenario}.py", argv)
        return code, out.getvalue(), err.getvalue()

    def read_report(self, scenario: str, run: str) -> dict[tuple[str, str], str]:
        """The values of the report of a run of one point, by action and metric."""
        path = self.work / "reports" / scenario / f"{run}.csv"
        with path.open(newline="") as file:
            return {
                (row["action"], row["metric"]): row["value"]
                for row in csv.DictReader(file)
            }
