"""
The runner: its stages, its exit code and the signals stopping it. The runs
that end by killing the process are of a child process, this module its own.
"""

import asyncio
import gc
import os
import pathlib
import signal
import subprocess
import sys
import typing as t
import weakref
from collections.abc import Awaitable, Callable

from ingots.puer import BaseRunner, Project, UserError

from tests import TestCase

type Work = Callable[["WorkRunner"], Awaitable[int]]

LOGGER = "ingots.puer.runner"

# what happened during a run: its project is gone when it returns
EVENTS: list[str] = []


class RecordingProject(Project):
    @t.override
    async def _configure(self) -> None:
        EVENTS.append("configure")

    @t.override
    async def _shut_down(self) -> None:
        EVENTS.append("shut down")


class FailingShutDownProject(RecordingProject):
    @t.override
    async def _shut_down(self) -> None:
        raise RuntimeError("boom")


class WorkRunner(BaseRunner):
    """Runs the function of a test as its workflow, not waiting long for its stop."""

    def __init__(
        self,
        work: Work,
        project_cls: type[Project] = RecordingProject,
        timeout: float = 0.05,
    ) -> None:
        super().__init__(project_cls)
        self.work = work
        self.timeout = timeout

    @t.override
    def _prepare_run(self) -> None:
        self._graceful_timeout = self.timeout

    @t.override
    async def _run_workflow(self) -> int:
        return await self.work(self)


async def exit_0(runner: WorkRunner) -> int:
    EVENTS.append("work")
    return 0


async def exit_3(runner: WorkRunner) -> int:
    return 3


async def fail(runner: WorkRunner) -> int:
    raise RuntimeError("boom")


async def wait_cancelled(name: str) -> None:
    """Waits longer than any signal takes, telling it was cancelled."""
    try:
        await asyncio.sleep(5)
    except asyncio.CancelledError:
        EVENTS.append(f"{name} cancelled")
        raise


def send(*signals: signal.Signals) -> None:
    """Sends the signals to this process, the loop turning between them."""

    async def send_all() -> None:
        for sig in signals:
            os.kill(os.getpid(), sig)
            await asyncio.sleep(0.01)

    asyncio.get_running_loop().create_task(send_all())


async def survive(runner: WorkRunner) -> int:
    """A workflow that does not give in to cancelling, sent three signals."""
    send(*[signal.Signals[sys.argv[1]]] * 3)
    while True:
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            pass


class RunnerTestCase(TestCase):
    @t.override
    def setUp(self) -> None:
        EVENTS.clear()

    def run_logged(self, runner: BaseRunner) -> tuple[int, list[str]]:
        """The exit code of a run and the messages of its warnings and errors."""
        with self.assertLogs(LOGGER, "WARNING") as logs:
            code = runner.run()
        return code, [record.getMessage() for record in logs.records]


class StagesTestCase(RunnerTestCase):
    def test_a_run_configures_works_and_shuts_down(self) -> None:
        self.assertEqual(WorkRunner(exit_0).run(), 0)
        self.assertEqual(EVENTS, ["configure", "work", "shut down"])

    def test_the_workflow_gives_the_exit_code(self) -> None:
        self.assertEqual(WorkRunner(exit_3).run(), 3)

    def test_a_failing_workflow_exits_with_1_and_still_shuts_down(self) -> None:
        with self.assertLogs(LOGGER, "ERROR") as logs:
            self.assertEqual(WorkRunner(fail).run(), 1)
        self.assertEqual(EVENTS, ["configure", "shut down"])
        [record] = logs.records
        self.assertEqual(
            record.getMessage(), "the workflow failed: RuntimeError('boom')"
        )
        self.assertTrue(record.exc_info)

    def test_a_user_error_is_logged_by_its_message_alone(self) -> None:
        async def mistake(runner: WorkRunner) -> int:
            raise UserError("no such file: a.txt")

        with self.assertLogs(LOGGER, "ERROR") as logs:
            self.assertEqual(WorkRunner(mistake).run(), 1)
        [record] = logs.records
        self.assertEqual(
            record.getMessage(), "the workflow failed: no such file: a.txt"
        )
        self.assertIsNone(record.exc_info)

    def test_a_failing_configuring_shuts_down_without_the_workflow(self) -> None:
        class FailingProject(RecordingProject):
            @t.override
            async def _configure(self) -> None:
                raise RuntimeError("boom")

        self.assertEqual(
            self.run_logged(WorkRunner(exit_0, FailingProject)),
            (1, ["configuring failed: RuntimeError('boom')"]),
        )
        self.assertEqual(EVENTS, ["shut down"])

    def test_a_failing_shut_down_turns_the_exit_code_0_alone_into_1(self) -> None:
        for work, code in ((exit_0, 1), (exit_3, 3)):
            with self.subTest(work.__name__):
                self.assertEqual(
                    self.run_logged(WorkRunner(work, FailingShutDownProject)),
                    (code, ["shutting down failed: RuntimeError('boom')"]),
                )

    def test_a_workflow_exiting_the_process_still_shuts_down(self) -> None:
        async def leave(runner: WorkRunner) -> int:
            sys.exit(4)

        with self.assertNoLogs(LOGGER, "WARNING"), self.assertRaises(SystemExit):
            WorkRunner(leave).run()
        self.assertEqual(EVENTS, ["configure", "shut down"])

    def test_a_runner_turns_the_debug_mode_on_before_its_run(self) -> None:
        async def tell(runner: WorkRunner) -> int:
            return int(asyncio.get_running_loop().get_debug())

        class DebugRunner(WorkRunner):
            @t.override
            def _prepare_run(self) -> None:
                self._debug = True

        self.assertEqual(WorkRunner(tell).run(), 0)
        self.assertEqual(DebugRunner(tell).run(), 1)

    def test_the_project_lives_as_long_as_the_run(self) -> None:
        refs: list[weakref.ref[Project]] = []

        async def keep_ref(runner: WorkRunner) -> int:
            refs.append(weakref.ref(runner.project))
            return 0

        runner = WorkRunner(keep_ref)
        gc.disable()  # it dies by its last reference, not by a collection
        try:
            runner.run()
            self.assertIsNone(refs[0](), "something keeps the project alive")
        finally:
            gc.enable()
        with self.assertRaisesRegex(RuntimeError, "WorkRunner: no project is running"):
            runner.project


class SignalsTestCase(RunnerTestCase):
    def test_a_signal_asks_the_workflow_to_stop(self) -> None:
        class ServingRunner(WorkRunner):
            stopped: asyncio.Event

            @t.override
            async def _stop_workflow(self) -> None:
                EVENTS.append("stop")
                self.stopped.set()

        for sig in (signal.SIGINT, signal.SIGTERM):

            async def serve(runner: WorkRunner) -> int:
                assert isinstance(runner, ServingRunner)
                runner.stopped = asyncio.Event()
                send(sig)
                await runner.stopped.wait()
                EVENTS.append("served")
                return 0

            with self.subTest(sig.name), self.assertNoLogs(LOGGER, "WARNING"):
                EVENTS.clear()
                self.assertEqual(ServingRunner(serve, timeout=60).run(), 0)
                self.assertEqual(EVENTS, ["configure", "stop", "served", "shut down"])

    def test_a_workflow_not_stopping_is_cancelled_after_the_timeout(self) -> None:
        async def ignore(runner: WorkRunner) -> int:
            send(signal.SIGTERM)
            await wait_cancelled("work")
            return 0

        class BrokenStopRunner(WorkRunner):
            @t.override
            async def _stop_workflow(self) -> None:
                raise RuntimeError("boom")

        late = ["the workflow did not stop in time", "the workflow was cancelled"]
        broken = "stopping the workflow failed: RuntimeError('boom')"
        # a runner runs again, its signals counted from the first
        runner = WorkRunner(ignore)
        for name, each, messages in (
            ("ignoring", runner, late),
            ("again", runner, late),
            ("failing to stop", BrokenStopRunner(ignore), [broken, *late]),
        ):
            with self.subTest(name):
                EVENTS.clear()
                self.assertEqual(self.run_logged(each), (1, messages))
                self.assertEqual(EVENTS, ["configure", "work cancelled", "shut down"])

    def test_a_second_signal_cancels_at_once(self) -> None:
        async def ignore(runner: WorkRunner) -> int:
            send(signal.SIGTERM, signal.SIGINT)
            await wait_cancelled("work")
            return 0

        self.assertEqual(
            self.run_logged(WorkRunner(ignore, timeout=60)),
            (1, ["SIGINT received, cancelling", "the workflow was cancelled"]),
        )
        self.assertEqual(EVENTS, ["configure", "work cancelled", "shut down"])

    def test_a_signal_cancels_configuring_and_the_next_shutting_down(self) -> None:
        class HangingProject(Project):
            @t.override
            async def _configure(self) -> None:
                send(signal.SIGTERM)
                await wait_cancelled("configure")

            @t.override
            async def _shut_down(self) -> None:
                send(signal.SIGTERM)
                await wait_cancelled("shut down")

        self.assertEqual(
            self.run_logged(WorkRunner(exit_0, HangingProject)),
            (
                1,
                [
                    "SIGTERM received, cancelling",
                    "configuring was cancelled",
                    "SIGTERM received, cancelling",
                    "shutting down was cancelled",
                ],
            ),
        )
        self.assertEqual(EVENTS, ["configure cancelled", "shut down cancelled"])

    def test_a_third_signal_kills_the_process_by_it(self) -> None:
        for sig in (signal.SIGINT, signal.SIGTERM):
            with self.subTest(sig.name):
                done = subprocess.run(
                    [sys.executable, "-m", __name__, sig.name],
                    cwd=pathlib.Path(__file__).parents[2],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                self.assertEqual(done.returncode, -sig, done.stderr)
                self.assertIn(f"{sig.name} received a third time", done.stderr)

    def test_the_signals_are_the_process_s_again_after_the_run(self) -> None:
        WorkRunner(exit_0).run()
        self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)
        self.assertEqual(signal.getsignal(signal.SIGTERM), signal.SIG_DFL)


if __name__ == "__main__":
    WorkRunner(survive).run()
