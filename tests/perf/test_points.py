"""A point of the load: its processes, its window, its metrics; a dry one."""

import asyncio
import configparser
import io
import os
import pathlib
import signal
import sys
import tempfile
import time
import typing as t
from unittest import mock

from ingots.perf import Call, LoadClient, LoadGroup, Recorder, SmokeFailedError, points
from ingots.perf.commands import run_clients
from ingots.perf.points import PointPart, measure_actions, read_cgroups

from .fixtures import EchoClient, PerfTestCase, ScenariosProject
from tests import TestCase


class PointTestCase(PerfTestCase):
    def test_the_groups_are_spread_over_the_processes(self) -> None:
        self.run_perf("duel", "seed", PERF_GROUPS="[3]")
        code, _, err = self.run_perf(
            "duel", "point", "--groups", "4", PERF_LOAD_PROCS="2", PERF_RUN="r1"
        )
        self.assertEqual(code, 0, err)
        parts = [
            PointPart.load((self.work / f"part-{part}.json").read_text())
            for part in (0, 1)
        ]
        # group 3 takes a row in turn, of the three seeded: the first
        met = "invited-to-accepted"
        self.assertEqual(
            [{call.action for call in part.calls} for part in parts],
            [{"invite-0", "invite-2", met}, {"invite-1", "invite-0", met}],
        )
        report = self.read_report("duel", "r1")
        for action in ("invite-0", "invite-1", "invite-2", met):
            calls = [c for part in parts for c in part.calls if c.action == action]
            self.assertEqual(report[action, "calls"], str(len(calls)))
        load_cpu = sum(part.cpu for part in parts) / 0.1 / len(os.sched_getaffinity(0))
        self.assertAlmostEqual(float(report["point", "load_cpu"]), load_cpu, places=3)

    def test_a_point_has_no_more_processes_than_groups(self) -> None:
        code, _, err = self.run_perf(
            "echo", "point", "--groups", "1", PERF_LOAD_PROCS="3"
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(
            [path.name for path in self.work.glob("part-*.json")], ["part-0.json"]
        )

    def test_the_host_in_the_window_is_told_and_voids_the_point(self) -> None:
        with (
            mock.patch(
                "ingots.perf.commands.read_cgroups",
                side_effect=[{"app": 1.0, "db": 5.0}, {"app": 1.6, "db": 5.3}],
            ),
            mock.patch("ingots.perf.commands.read_swap_in", side_effect=[10, 12]),
        ):
            code, _, err = self.run_perf(
                "failing",
                *("point", "--groups", "1"),
                PERF_RUN="r1",
                PERF_MAX_LOAD_CPU="0",
            )
        self.assertEqual(code, 0, err)
        report = self.read_report("failing", "r1")
        self.assertEqual(report["point", "cpu_cores_app"], "6.0")  # 0.6 s in 0.1 s
        self.assertEqual(report["point", "cpu_cores_db"], "3.0")
        # of the calls that succeeded alone
        self.assertEqual(report["fail", "calls"], "0")
        self.assertAlmostEqual(
            float(report["point", "cpu_ms_per_call"]),
            900 / int(report["work", "calls"]),
            places=2,
        )
        self.assertEqual(report["point", "swap_in"], "2")
        self.assertRegex(report["point", "void"], r"^load-cpu \d\.\d\d; swap-in 2$")

    def test_the_run_its_host_and_its_roles_are_told_beside_the_rows(self) -> None:
        cgroup = self.work / "cgroup"
        cgroup.mkdir()
        (cgroup / "cpu.stat").write_text("usage_usec 2000000\n")
        for role in ("baseline", "candidate"):
            code, _, err = self.run_perf(
                "echo",
                *("point", "--groups", "3"),
                PERF_RUN="r1",
                PERF_ROLE=role,
                PERF_REF=f"ref of {role}",
                PERF_HOST_STATE="boost 0%",
                PERF_CGROUPS=f'["app={cgroup}"]',
            )
            self.assertEqual(code, 0, err)
        report = self.work / "reports/echo/r1.csv"
        rows = report.read_text().splitlines()
        self.assertEqual(rows[0], "role,round,action,groups,metric,value")
        self.assertIn("baseline,1,point,3,cpu_cores_app,0.0", rows)
        self.assertIn("candidate,1,echo,3,void,", rows)
        run = report.with_suffix(".ini").read_text()
        self.assertIn("PERF_GROUPS = 1 3", run.splitlines())
        ini = configparser.ConfigParser(interpolation=None)
        ini.read_string(run)
        self.assertNotIn("PERF_REF", ini["run"])
        self.assertEqual(ini["host"]["state"], "boost 0%")
        self.assertIn("python", ini["host"])
        self.assertEqual(ini["role baseline"]["PERF_REF"], "ref of baseline")
        self.assertEqual(ini["role candidate"]["PERF_REF"], "ref of candidate")

    def test_a_process_failing_fails_the_point(self) -> None:
        # by a file given to the point: its processes are given it too
        given = self.work / "given.ini"
        given.write_text("FAILING_BY = a crash\n")
        code, _, err = self.run_perf(
            "failing", "point", "--groups", "1", given=(f"--configs-file={given}",)
        )
        self.assertEqual(code, 1)
        self.assertIn("a process of the load failed: exit codes [1]", err)

    def test_a_process_failing_before_it_is_ready_fails_the_point(self) -> None:
        (self.work / "seed.csv").write_text("nobody\nx\n")
        code, _, err = self.run_perf("duel", "point", "--groups", "2")
        self.assertEqual(code, 1)
        self.assertIn("a process of the load ended before it was ready: 1", err)


class LoadTestCase(PerfTestCase):
    """A process of the load in the process of the test, as a point runs it."""

    def test_its_clients_start_when_told_and_are_measured_in_the_window(self) -> None:
        begun: list[float] = []

        async def echo(client: EchoClient, text: str) -> str:
            begun.append(time.time())
            await asyncio.sleep(0)
            return text

        out = self.work / "part.json"
        cpu = time.process_time()
        start = time.time() + 0.2
        with (
            mock.patch.object(sys, "stdin", io.StringIO(f"{start}\n")),
            mock.patch.object(EchoClient, "echo", echo),
        ):
            code, told, err = self.run_perf(
                "echo",
                *("load", "--groups", "1", "--part", "0", "--parts", "1"),
                f"--out={out}",
                PERF_WARMUP="0.2",
                PERF_DURATION="0.1",
            )
        self.assertEqual(code, 0, err)
        self.assertIn("ready", told.splitlines())
        self.assertGreaterEqual(begun[0], start)
        self.assertGreaterEqual(time.time(), start + 0.3)
        part = PointPart.load(out.read_text())
        self.assertLess(len(part.calls), len(begun))  # the warmup is not measured
        self.assertEqual({call.action for call in part.calls}, {"echo"})
        self.assertGreater(part.cpu, 0.0)
        self.assertLess(part.cpu, time.process_time() - cpu)

    def test_a_timeout_of_a_client_fails_the_load(self) -> None:
        # not taken for the end of the window
        code, _, err = self.run_perf(
            "failing",
            "point",
            "--groups",
            "1",
            given=("--config=FAILING_BY=a timeout",),
        )
        self.assertEqual(code, 1)
        self.assertIn("a process of the load failed", err)

    def test_clients_printing_a_lot_do_not_block_the_point(self) -> None:
        def give_up(*_: object) -> None:
            for _signal in range(2):  # the second cancels the command
                signal.raise_signal(signal.SIGINT)

        self.addCleanup(signal.signal, signal.SIGALRM, signal.getsignal(signal.SIGALRM))
        signal.signal(signal.SIGALRM, give_up)
        self.addCleanup(signal.alarm, 0)
        signal.alarm(20)
        code, _, err = self.run_perf(
            *("failing", "point", "--groups", "1"),
            given=("--config=FAILING_BY=chatter",),
            PERF_RUN="c1",
        )
        self.assertEqual(code, 0, err)
        self.assertGreater(int(self.read_report("failing", "c1")["chat", "calls"]), 0)

    def test_a_window_over_before_the_clients_start(self) -> None:
        recorder = Recorder(time.time() - 2, time.time() - 1)
        self.assertEqual(asyncio.run(run_clients([], recorder)), 0.0)


class SmokeTestCase(PerfTestCase):
    def test_each_client_of_a_group_runs_once_into_the_dry_report(self) -> None:
        for scenario, calls in (
            ("echo", {"echo": "2"}),  # a class of clients twice
            ("duel", {"invite-0": "1", "invited-to-accepted": "1"}),
        ):
            with self.subTest(scenario):
                code, _, err = self.run_perf(scenario, "smoke", PERF_RUN="d1")
                self.assertEqual(code, 0, err)
                report = self.read_report(f"dry/{scenario}", "d1")
                self.assertEqual(
                    {a: value for (a, m), value in report.items() if m == "calls"},
                    calls,
                )

    def test_an_error_no_call_or_a_client_hanging_fails_it(self) -> None:
        for by, told in (
            ("an error", "failing: fail: LookupError"),
            ("silence", "failing: no action measured"),
            ("hanging", "TimeoutError()"),
        ):
            with self.subTest(by), self.assertLogs("ingots", "ERROR") as logs:
                code, _, _ = self.run_perf("failing", "smoke", FAILING_BY=by)
                self.assertEqual(code, 1)
                [record] = logs.records
                self.assertEqual(record.getMessage(), f"the workflow failed: {told}")

    def test_its_error_tells_its_parts(self) -> None:
        error = SmokeFailedError.for_errors("duel", ("a: KeyError", "b: OSError"))
        self.assertEqual(str(error), "duel: a: KeyError, b: OSError")
        self.assertEqual(error.scenario, "duel")
        self.assertEqual(error.errors, ("a: KeyError", "b: OSError"))


class ClientsTestCase(TestCase):
    def test_a_call_begun_and_done_in_the_window_is_kept(self) -> None:
        recorder = Recorder(10.0, 20.0)
        for begun, done in ((9.0, 11.0), (11.0, 12.5), (19.0, 21.0)):
            recorder.record("a", begun, done)
        self.assertEqual(recorder.calls, [Call("a", 1.5)])

    def test_a_time_is_finished_once_by_its_action_and_key(self) -> None:
        recorder = Recorder(0, float("inf"))
        group = LoadGroup[None](None, recorder)
        group.start("invite", "a")
        for action, key in (("invite", "b"), ("accept", "a")):
            with self.assertRaises(KeyError):
                group.finish(action, key)
        group.finish("invite", "a")
        with self.assertRaises(KeyError):
            group.finish("invite", "a")
        self.assertEqual([call.action for call in recorder.calls], ["invite"])

    def test_a_client_holds_its_project_weakly(self) -> None:
        class Client(LoadClient[ScenariosProject, LoadGroup[None]]):
            @t.override
            async def run(self) -> None:
                pass

        project = ScenariosProject()
        client = Client(project, LoadGroup(None, Recorder(0, 1)))
        self.assertIs(client.project, project)
        del project
        with self.assertRaisesRegex(ReferenceError, "Client: the project is gone"):
            client.project


class MetricsTestCase(TestCase):
    def test_the_percentiles_are_of_the_calls_succeeded_in_ms(self) -> None:
        calls = [Call("echo", n / 1000) for n in range(1, 102)]
        calls += [Call("echo", 9.0, "KeyError"), Call("echo", 9.0, "KeyError")]
        self.assertEqual(
            measure_actions(calls, duration=2.0, min_calls=101),
            {
                "echo": {
                    "calls": "101",
                    "rps": "50.5",
                    "p50_ms": "51.0",
                    "p95_ms": "96.0",
                    "p99_ms": "100.0",
                    "errors_KeyError": "2",
                    "void": "",
                }
            },
        )

    def test_an_action_of_too_few_calls_is_void(self) -> None:
        calls = [Call("one", 0.01), Call("two", 0.01), Call("two", 0.01)]
        measured = measure_actions(calls, duration=1.0, min_calls=2)
        self.assertEqual(
            measured["one"], {"calls": "1", "rps": "1.0", "void": "calls 1"}
        )
        self.assertEqual(measured["two"]["void"], "")
        self.assertEqual(measured["two"]["p50_ms"], "10.0")

    def test_a_part_is_read_back_as_written(self) -> None:
        part = PointPart((Call("echo", 0.5), Call("echo", 0.1, "KeyError")), 1.5)
        self.assertEqual(PointPart.load(part.dump()), part)

    def test_the_host_is_read_from_the_files_of_linux(self) -> None:
        directory = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        (directory / "cpu.stat").write_text("usage_usec 1500000\nuser_usec 7\n")
        self.assertEqual(read_cgroups([f"redis={directory}"]), {"redis": 1.5})

        vmstat = directory / "vmstat"
        with mock.patch.object(points, "VMSTAT", vmstat):
            self.assertIsNone(points.read_swap_in())  # off Linux
            vmstat.write_text("nr_free_pages 1\n")
            self.assertIsNone(points.read_swap_in())
            vmstat.write_text("nr_free_pages 1\npswpin 42\npswpout 7\n")
            self.assertEqual(points.read_swap_in(), 42)
