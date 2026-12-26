"""The logging of the demo: its own loggers beside that of the defaults."""

import typing as t

from ingots.defaults.logging import LoggingUnit


class DemoLoggingUnit(LoggingUnit):
    @t.override
    def build_loggers(self) -> dict[str, dict[str, t.Any]]:
        return {
            **super().build_loggers(),
            "project": {"level": "INFO", "handlers": ["default"], "propagate": False},
        }
