"""The errors of the testing."""

__all__ = ("OutsideRunError", "TestsFailedError")

import typing as t

from ingots.puer import UserError


class TestsFailedError(UserError):
    """
    Tests of ``testing run`` failed, or none ran, a slip in a name for one:
    the command exits with 1, the run of unittest told which above. Create
    it with :meth:`for_counts`.
    """

    args: tuple[str, int, int]

    @classmethod
    def for_counts(cls, failed: int, run: int) -> t.Self:
        """The error of ``failed`` tests of ``run``, or of none run."""
        message = f"{failed} of {run} tests failed" if failed else "no test ran"
        return cls(message, failed, run)

    @property
    def failed(self) -> int:
        """The tests failed, errors and unexpected successes included."""
        return self.args[1]

    @property
    def run(self) -> int:
        """The tests run."""
        return self.args[2]

    @t.override
    def __str__(self) -> str:
        return self.args[0]


class OutsideRunError(Exception):
    """
    A fixture of a :class:`~ingots.testing.TestingProject` read outside its
    ``testing run``: its tests run by the command only, configured as it is.
    Create it with :meth:`for_package`.
    """

    args: tuple[str, str]

    @classmethod
    def for_package(cls, package: str) -> t.Self:
        """The error of the tests of ``package``, telling the command."""
        return cls(f"run by: python -m {package} testing run", package)

    @property
    def package(self) -> str:
        """The package of the project, run by ``python -m``."""
        return self.args[1]

    @t.override
    def __str__(self) -> str:
        return self.args[0]
