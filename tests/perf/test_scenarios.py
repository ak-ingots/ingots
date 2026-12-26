"""The module of a scenario, its configs, its unit and its seed."""

import contextlib
import io
import shutil
import sys
import typing as t
from unittest import mock

from ingots.defaults import Project
from ingots.perf import (
    CsvSeed,
    LoadGroup,
    PerfUnit,
    ScenarioModuleError,
    load_scenario,
)
from ingots.perf.__main__ import main
from ingots.puer import Slot

from .fixtures import SCENARIOS, STAND, PerfTestCase, ScenariosProject
from tests import TestCase


class LoadScenarioTestCase(PerfTestCase):
    def test_the_project_of_the_module_is_loaded_by_its_path(self) -> None:
        path = self.work / "get-own-profile.py"  # no name of a module
        shutil.copy(SCENARIOS / "echo.py", path)
        project_cls = load_scenario(path)
        self.assertEqual(project_cls.__name__, "PerfProject")
        self.assertTrue(issubclass(project_cls, ScenariosProject))
        project = project_cls()
        self.assertEqual(project.perf._get_scenario(), "get-own-profile")

    def test_the_stand_is_imported_from_after_the_example(self) -> None:
        with mock.patch.object(sys, "path", ["example"]):
            load_scenario(SCENARIOS / "echo.py")
            load_scenario(SCENARIOS / "duel.py")
            self.assertEqual(sys.path, ["example", str(STAND)])

    def test_a_module_giving_no_scenario_is_refused(self) -> None:
        no_project = "no PerfProject, a PerfStandProject"
        cases = (
            ("nothing", "x = 1", no_project),
            ("number", "PerfProject = 1", no_project),
            ("plain", "from ingots.defaults import Project as PerfProject", no_project),
            (
                "bare",
                "from ingots.perf import PerfStandProject as PerfProject",
                "PerfProject gives no PerfUnit of its own in its slot perf",
            ),
            ("missing", None, "no such module"),
        )
        for name, text, reason in cases:
            with self.subTest(name):
                path = self.work / f"{name}.py"
                if text is not None:
                    path.write_text(text)
                with self.assertRaises(ScenarioModuleError) as caught:
                    load_scenario(path)
                self.assertEqual(str(caught.exception), f"{path}: {reason}")
                self.assertEqual(caught.exception.path, str(path))


class PlanTestCase(PerfTestCase):
    def test_the_later_of_the_configs_wins(self) -> None:
        given = self.work / "given.ini"
        given.write_text("PERF_ROUNDS = 7\nPERF_REF = file\n")
        code, out, _ = self.run_perf(
            "duel",
            "plan",
            given=(f"--configs-file={given}",),
            PERF_REF="line",
            PERF_HOST_STATE="boost 0; ide off",
        )
        self.assertEqual(code, 0)
        lines = out.splitlines()
        for line in (
            "PERF_WARMUP=0.05",  # perf.ini of the stand
            "PERF_GROUPS=2",  # duel.ini of the scenario over it
            "PERF_ROUNDS=7",  # the file given over those found
            "PERF_REF=line",  # the command line over the files
            "PERF_HOST_STATE='boost 0; ide off'",  # quoted for the shell
            "PERF_CGROUPS=''",
        ):
            self.assertIn(line, lines)
        # for eval: nothing else is printed, the configs of the start neither
        self.assertEqual([x for x in lines if not x.startswith("PERF_")], [])

    def test_a_list_is_told_its_items_apart_by_spaces(self) -> None:
        _, out, _ = self.run_perf("echo", "plan")
        self.assertIn("PERF_GROUPS='1 3'", out.splitlines())


class SeedTestCase(PerfTestCase):
    def test_the_rows_of_the_largest_point_are_read_back_typed(self) -> None:
        # a copy of the stand, its work/ where a relative path is
        stand = self.work / "stand"
        shutil.copytree(STAND, stand)
        for seed_file, path in (
            ("", "work/seed.csv"),
            ("given/pairs.csv", "given/pairs.csv"),
        ):
            with (
                self.subTest(path),
                mock.patch("tests.perf.fixtures.SCENARIOS", stand / "scenarios"),
            ):
                self.run_perf(
                    *("duel", "seed"),
                    PERF_WORK="work",
                    PERF_SEED_FILE=seed_file,
                    PERF_GROUPS="[3, 1]",
                )
                self.assertEqual(
                    (stand / path).read_text().splitlines(),
                    [
                        "inviter,invitee,rank,is_ranked",
                        "a0,b0,0,True",
                        "a1,b1,1,False",
                        "a2,b2,2,True",
                    ],
                )
        project = load_scenario(stand / "scenarios/duel.py")()
        self.assertEqual(
            [(pair.rank, pair.is_ranked) for pair in project.perf.seed.read()],
            [(0, True), (1, False), (2, True)],
        )

    def test_a_scenario_seeding_nothing_removes_the_rows_of_another(self) -> None:
        stale = self.work / "seed.csv"
        stale.write_text("stale\n")
        self.assertEqual(self.run_perf("echo", "seed")[0], 0)
        self.assertFalse(stale.exists())


class EchoGroup(LoadGroup[None]):
    pass


class EchoPerf(PerfUnit[None]):
    group = EchoGroup


class PerfUnitTestCase(TestCase):
    def test_a_unit_without_its_group_is_refused(self) -> None:
        class NoGroupPerf(PerfUnit[None]):
            pass

        class PerfProject(ScenariosProject):
            perf = Slot(NoGroupPerf)

        project = PerfProject()
        with self.assertRaisesRegex(TypeError, "NoGroupPerf: no group of clients"):
            project.perf

    def test_a_project_without_the_configs_of_a_run_is_refused(self) -> None:
        class PlainProject(Project):
            perf = Slot(EchoPerf)

        project = PlainProject()
        with self.assertRaisesRegex(TypeError, "EchoPerf: .* no PerfConfigs"):
            project.perf

    def test_a_seed_without_the_type_of_its_rows_is_refused(self) -> None:
        class BareSeed(CsvSeed):  # type: ignore[type-arg]
            pass

        class BarePerf(EchoPerf):
            seed = Slot(BareSeed)

        class PerfProject(ScenariosProject):
            perf = Slot(BarePerf)

        project = PerfProject()
        with self.assertRaisesRegex(TypeError, "BareSeed: no type of the rows"):
            project.perf.seed._get_row_type()

    def test_a_run_is_named_by_its_time_and_host_by_default(self) -> None:
        class PerfProject(ScenariosProject):
            perf = Slot(EchoPerf)

        project = PerfProject()
        self.assertRegex(project.perf._get_run(), r"^\d{8}-\d{6}-.")


class MainTestCase(TestCase):
    def test_a_command_of_a_scenario_runs_by_the_path_of_its_module(self) -> None:
        quiet = "--config=IS_CONFIGURE_LOGGING=off"
        for argv, code in (
            ([str(SCENARIOS / "echo.py"), quiet, "perf", "plan"], 0),
            ([str(SCENARIOS / "failing.py"), quiet, "perf", "smoke"], 1),
            ([str(SCENARIOS / "missing.py"), "perf", "plan"], 1),
            (["--help"], 0),
            ([], 2),
        ):
            with (
                self.subTest(argv),
                mock.patch.object(sys, "argv", ["ingots.perf", *argv]),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit) as caught,
            ):
                main()
            self.assertEqual(t.cast(int, caught.exception.code), code)
