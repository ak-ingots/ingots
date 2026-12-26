"""An echo: two clients alike, nothing seeded, their text of the stand."""

import typing as t

from ingots.perf import LoadClient, LoadGroup, PerfUnit
from ingots.puer import Slot

from project import TEXT
from tests.perf.fixtures import ScenariosProject


class Echo(LoadClient["PerfProject", "EchoGroup"]):
    @t.override
    async def run(self) -> None:
        async with self.measure("echo"):
            await self.project.echo.echo(TEXT)


class EchoGroup(LoadGroup[None]):
    clients = (Echo, Echo)


class EchoPerf(PerfUnit[None]):
    group = EchoGroup


class PerfProject(ScenariosProject):
    perf = Slot(EchoPerf)
