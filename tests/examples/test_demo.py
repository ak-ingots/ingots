import pathlib
import signal
import subprocess
import sys
import threading

from tests import TestCase
from tests.defaults.cli.completion_fixtures import complete

DEMO = pathlib.Path(__file__).parents[2] / "examples" / "demo"


class DemoTestCase(TestCase):
    def run_demo(self, *argv: str) -> str:
        """The standard output of ``python manage.py``."""
        done = subprocess.run(
            [sys.executable, "manage.py", *argv],
            capture_output=True,
            text=True,
            cwd=DEMO,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_a_command_greets_by_its_options(self) -> None:
        self.assertEqual(self.run_demo("demo", "greet", "--name=Ann"), "Hello, Ann!\n")
        self.assertEqual(
            self.run_demo(
                "--config=DEMO_GREETING=Hi", "demo", "greet", "--tone=formal"
            ),
            "Hi, world.\n",
        )

    def test_its_completion_knows_what_is_its_own(self) -> None:
        script = self.run_demo("completion", "bash")
        for line, offered in (
            ("de", ["demo"]),
            ("demo greet --tone=", ["casual", "formal"]),
            ("--config=DEMO_", ["DEMO_GREETING=", "DEMO_TICK="]),
            ("components run-forever --component ", ["greetings.clock"]),
        ):
            with self.subTest(line):
                self.assertEqual(
                    complete([script], f"python manage.py {line}", str(DEMO)), offered
                )

    def test_its_clock_ticks_until_a_signal_stops_it(self) -> None:
        clock = subprocess.Popen(
            [
                *(sys.executable, "manage.py", "--config=DEMO_TICK=0.01"),
                "--config=LOGGING_ENABLE_ROOT_LOGGER=on",
                *("components", "run-forever", "--component=greetings.clock"),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            cwd=DEMO,
        )
        watchdog = threading.Timer(10, clock.kill)
        watchdog.start()
        self.addCleanup(watchdog.cancel)
        with clock:
            assert clock.stderr is not None
            ticks = 0
            for line in clock.stderr:  # to its end, the process gone
                if "tick" in line:
                    ticks += 1
                    if ticks == 2:
                        clock.send_signal(signal.SIGINT)
        self.assertGreaterEqual(ticks, 2)
        self.assertEqual(clock.returncode, 0)
