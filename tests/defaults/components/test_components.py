import asyncio
import contextlib
import io
import os
import signal
import threading
import typing as t
from unittest import mock

from ingots.defaults import Project
from ingots.defaults.cli import CommandRunner
from ingots.puer import Component, Slot, Unit

from tests import TestCase

EVENTS: list[str] = []


class Server(Component):
    """Listens, then sends SIGINT to the process: the run stops."""

    SHUTDOWN_ORDER = 2

    @t.override
    async def _configure(self) -> None:
        EVENTS.append("listening")
        asyncio.get_running_loop().call_soon(os.kill, os.getpid(), signal.SIGINT)

    @t.override
    async def _shut_down(self) -> None:
        EVENTS.append("closed")


class Client(Component):
    SHUTDOWN_ORDER = 8

    @t.override
    async def _configure(self) -> None:
        EVENTS.append("connected")

    @t.override
    async def _shut_down(self) -> None:
        EVENTS.append("disconnected")


class HttpUnit(Unit):
    server = Slot(Server)
    client = Slot(Client)


class ComponentsProject(Project):
    env_configs_prefix = "TEST"
    http = Slot(HttpUnit)
    admin = Slot(Server)


class ComponentsTestCase(TestCase):
    @t.override
    def setUp(self) -> None:
        EVENTS.clear()
        # the logging is not under test: keep the handlers of assertLogs
        self.enterContext(
            mock.patch.dict(os.environ, {"TEST_IS_CONFIGURE_LOGGING": "off"})
        )
        # a run nothing stops fails, it does not hang
        timer = threading.Timer(5, os.kill, (os.getpid(), signal.SIGINT))
        timer.start()
        self.addCleanup(timer.cancel)

    def test_the_list_prints_every_component(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = CommandRunner(ComponentsProject, ["components", "list"]).run()
        self.assertEqual(code, 0)
        self.assertEqual(
            out.getvalue(),
            "Components:\n"
            "http.server: Server, shutdown order 2\n"
            "http.client: Client, shutdown order 8\n"
            "admin: Server, shutdown order 2\n"
            "------------\n",
        )

    def test_run_forever_runs_the_components_given_until_stopped(self) -> None:
        paths = ("--component", "http.server", "--component", "http.client")
        argv = ["components", "run-forever", *paths]
        with self.assertLogs("ingots.defaults.cli", "INFO") as logs:
            code = CommandRunner(ComponentsProject, argv).run()
        self.assertEqual(code, 0)
        self.assertEqual(EVENTS, ["listening", "connected", "closed", "disconnected"])
        self.assertIn("running http.server, http.client until stopped", logs.output[-1])

    def test_run_forever_takes_component_paths_only(self) -> None:
        argv = ["components", "run-forever", "--component", "http"]
        with self.assertLogs("ingots.puer.runner", "ERROR") as logs:
            self.assertEqual(CommandRunner(ComponentsProject, argv).run(), 1)
        self.assertIn("LookupError: no slot of Component at 'http'", logs.output[0])

    def test_run_forever_requires_a_component(self) -> None:
        with (
            contextlib.redirect_stderr(io.StringIO()) as err,
            self.assertRaises(SystemExit) as exit,
        ):
            CommandRunner(ComponentsProject, ["components", "run-forever"]).run()
        self.assertEqual(exit.exception.code, 2)
        self.assertIn("arguments are required: --component", err.getvalue())
