"""The report of a run analyzed: the candidate against the baseline."""

from ingots.perf import LoadGroup, PerfUnit, ReportRow
from ingots.puer import Slot

from .fixtures import PerfTestCase, ScenariosProject
from tests import TestCase


class EchoGroup(LoadGroup[None]):
    pass


class EchoPerf(PerfUnit[None]):
    group = EchoGroup


class EchoProject(ScenariosProject):
    perf = Slot(EchoPerf)


def make_rows(
    role: str,
    *values: object,
    metric: str = "rps",
    action: str = "echo",
    groups: int = 8,
) -> list[ReportRow]:
    """The rows of a metric, a round a value."""
    return [
        ReportRow(
            role=role,
            round=number,
            action=action,
            groups=groups,
            metric=metric,
            value=str(value),
        )
        for number, value in enumerate(values, 1)
    ]


class MedianAnalysisTestCase(TestCase):
    def analyze(self, *rows: list[ReportRow]) -> list[str]:
        project = EchoProject()
        return list(
            project.perf.analysis.analyze([row for each in rows for row in each])
        )

    def test_a_change_beyond_the_spread_and_the_noise_is_marked(self) -> None:
        for name, old, new, told in (
            ("up", (100, 110, 180), (200, 210, 400), "110.000 -> 210.000 (+90.9%)*"),
            ("down", (200, 210), (100, 110), "205.000 -> 105.000 (-48.8%)*"),
            ("overlap", (100, 200), (190, 400), "150.000 -> 295.000 (+96.7%)"),
            ("noise", (100, 101), (102, 103), "100.500 -> 102.500 (+2.0%)"),
            ("a round alone", (100,), (200,), "100.000 -> 200.000 (+100.0%)"),
            ("from nothing", (0, 0), (1, 1), "0.000 -> 1.000 (+0.0%)"),
        ):
            with self.subTest(name):
                self.assertEqual(
                    self.analyze(
                        make_rows("baseline", *old), make_rows("candidate", *new)
                    ),
                    [f"echo 8 rps: {told}"],
                )

    def test_a_point_of_one_role_is_told_so(self) -> None:
        self.assertEqual(
            self.analyze(
                make_rows("candidate", 150, groups=16),
                make_rows("baseline", 150),
                make_rows("another", 150),
            ),
            ["echo 8 rps: the baseline alone", "echo 16 rps: the candidate alone"],
        )

    def test_a_void_round_is_told_at_its_point_and_role(self) -> None:
        points = [("echo", 8), ("echo", 16), ("ping", 8)]
        rows = [
            make_rows(role, 100, action=action, groups=groups)
            for role in ("baseline", "candidate")
            for action, groups in points
        ]
        same = "100.000 -> 100.000 (+0.0%)"
        self.assertEqual(
            self.analyze(
                *rows,
                make_rows("candidate", "", "calls 3", metric="void"),
                make_rows("baseline", "", "", metric="void"),
            ),
            [
                f"echo 8 rps: {same} void in candidate",
                f"echo 16 rps: {same}",
                f"ping 8 rps: {same}",
            ],
        )

    def test_the_throughput_the_latency_and_the_cpu_are_compared(self) -> None:
        metrics = ("rps", "p50_ms", "p95_ms", "cpu_ms_per_call", "calls", "load_cpu")
        lines = self.analyze(*(make_rows("baseline", 1, metric=m) for m in metrics))
        self.assertEqual(
            [line.split()[2] for line in lines],
            ["cpu_ms_per_call:", "p50_ms:", "p95_ms:", "rps:"],
        )


class AnalyzeTestCase(PerfTestCase):
    def test_the_report_of_a_run_is_analyzed_by_its_configs(self) -> None:
        project = EchoProject()
        for role, values in (("baseline", (100, 101)), ("candidate", (110, 111))):
            project.perf.report.append(
                self.work / "reports/echo/r9.csv", make_rows(role, *values)
            )
        for least, mark in (("5", "*"), ("50", "")):
            with self.subTest(least):
                code, out, err = self.run_perf(
                    "echo",
                    *("analyze", "r9"),
                    PERF_MIN_CHANGE=least,
                    IS_PRINT_CONFIGS="off",
                )
                self.assertEqual(code, 0, err)
                self.assertEqual(
                    out.splitlines(),
                    [
                        "echo, r9: baseline -> candidate",
                        f"echo 8 rps: 100.500 -> 110.500 (+10.0%){mark}",
                    ],
                )
