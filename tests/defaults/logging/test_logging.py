import asyncio
import contextlib
import io
import logging
import os
import typing as t
from unittest import mock

from ingots.defaults import Project
from ingots.defaults.cli import CommandRunner
from ingots.defaults.logging import LoggingUnit, configure_startup_logging
from ingots.defaults.logging.context import LogContextVar
from ingots.puer import Slot

from tests import TestCase

AUDIT_ID = LogContextVar[str]("test_audit_id")


class AuditLoggingUnit(LoggingUnit):
    """Adds a logger of its own, on the default handler."""

    @t.override
    def build_loggers(self) -> dict[str, dict[str, t.Any]]:
        audit = {"level": "WARNING", "handlers": ["default"], "propagate": False}
        return {**super().build_loggers(), "test_audit": audit}


class LoggingProject(Project):
    env_configs_prefix = "TEST"
    logging = Slot(AuditLoggingUnit)


class LoggingTestCase(TestCase):
    """What the loggers write to the standard error."""

    @t.override
    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, clear=True))
        self.err = io.StringIO()
        self.enterContext(contextlib.redirect_stderr(self.err))

    def test_the_startup_logging_logs_warnings_by_default(self) -> None:
        configure_startup_logging()
        logging.getLogger("test_app").info("dropped")
        logging.getLogger("test_app").warning("kept")
        self.assertRegex(self.err.getvalue(), r"^WARNING ▶ kept ▶ test_app:\d+\n$")

    def test_the_startup_level_is_set_in_place(self) -> None:
        configure_startup_logging(logging.ERROR)
        configure_startup_logging("INFO")  # replaces the first
        logging.getLogger("test_app").info("once")
        self.assertRegex(self.err.getvalue(), r"^INFO ▶ once ▶ test_app:\d+\n$")

    def test_the_ingots_logger_is_configured_the_root_keeps_the_startup(self) -> None:
        configure_startup_logging()
        existing = logging.getLogger("test_existing")
        asyncio.run(LoggingProject()._configure())
        with AUDIT_ID.bind("a1"):
            logging.getLogger("ingots.test").info("handled")
        existing.warning("started")
        ingots_line, startup_line = self.err.getvalue().splitlines()
        self.assertRegex(
            ingots_line,
            r"^◈◈◈ \S+ \S+ ▶ INFO ▶ handled ▶ ingots\.test:\d+ ▶ \S+ "
            r"▶ test_audit_id=a1$",
        )
        self.assertRegex(startup_line, r"^WARNING ▶ started ▶ test_existing:\d+$")

    def test_a_subclass_adds_a_logger_on_the_default_handler(self) -> None:
        asyncio.run(LoggingProject()._configure())
        logging.getLogger("test_audit").info("dropped")
        logging.getLogger("test_audit").warning("audited")
        self.assertRegex(
            self.err.getvalue(),
            r"^\S+ \S+ ▶ WARNING ▶ audited ▶ test_audit:\d+ ▶ \S+ ▶ -\n$",
        )

    def test_the_configs_set_the_levels_and_the_formats(self) -> None:
        os.environ.update(
            {
                "TEST_LOGGING_INGOTS_LEVEL": "warning",
                "TEST_LOGGING_INGOTS_FORMAT": "ingots %(message)s",
                "TEST_LOGGING_ENABLE_ROOT_LOGGER": "on",
                "TEST_LOGGING_ROOT_LOGGER_LEVEL": "debug",
                "TEST_LOGGING_DEFAULT_FORMAT": "root %(message)s",
                "TEST_LOGGING_DISABLE_EXISTING_LOGGERS": "on",
            }
        )
        existing = logging.getLogger("test_existing")
        asyncio.run(LoggingProject()._configure())
        logging.getLogger("ingots.test").info("dropped")
        logging.getLogger("ingots.test").warning("one")
        logging.getLogger("test_new").debug("two")
        existing.error("disabled")
        self.assertEqual(self.err.getvalue(), "ingots one\nroot two\n")

    def test_the_logging_is_left_alone_when_told(self) -> None:
        os.environ["TEST_IS_CONFIGURE_LOGGING"] = "off"
        configure_startup_logging()
        ingots = logging.getLogger("ingots")
        before = (ingots.level, ingots.handlers[:], ingots.propagate)
        asyncio.run(LoggingProject()._configure())
        self.assertEqual((ingots.level, ingots.handlers, ingots.propagate), before)

    def test_the_info_command_prints_the_configuration(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = CommandRunner(LoggingProject, ["logging", "info"]).run()
        self.assertEqual(code, 0)
        printed = out.getvalue()
        self.assertTrue(printed.startswith("Logging:\n    version: 1\n"))
        self.assertIn(
            "\n    loggers:\n        ingots:\n            level: 20\n", printed
        )
        self.assertIn("\n        test_audit:\n", printed)
        self.assertTrue(printed.endswith("\n------------\n"))
