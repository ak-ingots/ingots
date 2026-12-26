"""A scenario of mistakes, that of ``FAILING_BY``."""

import asyncio
import typing as t

from ingots.defaults.settings.configs import StrConfig
from ingots.perf import LoadClient, LoadGroup, PerfConfigs, PerfUnit
from ingots.puer import Slot

from tests.perf.fixtures import ScenariosProject, ScenariosSettingsUnit


class FailingConfigs(PerfConfigs):
    FAILING_BY = StrConfig("an error")


class FailingSettings(ScenariosSettingsUnit):
    configs = Slot(FailingConfigs)


class Failing(LoadClient["PerfProject", "FailingGroup"]):
    @t.override
    async def run(self) -> None:
        match self.project.settings.configs.FAILING_BY:
            case "an error":
                async with self.measure("fail"):
                    raise LookupError("no such player")
                async with self.measure("work"):  # the client goes on
                    await asyncio.sleep(0)
            case "a crash":
                raise RuntimeError("a mistake of the scenario")
            case "a timeout":
                raise TimeoutError("no answer of the login")
            case "chatter":  # more than a pipe holds
                print("x" * 200_000, flush=True)
                async with self.measure("chat"):
                    await asyncio.sleep(0.01)
            case "silence":
                await asyncio.sleep(0)
            case "hanging":
                await asyncio.sleep(5)


class FailingGroup(LoadGroup[None]):
    clients = (Failing,)


class FailingPerf(PerfUnit[None]):
    group = FailingGroup


class PerfProject(ScenariosProject):
    settings = Slot(FailingSettings)
    perf = Slot(FailingPerf)
