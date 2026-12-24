"""An operation, a brick of the business logic with its parameters, in a module."""

__all__ = ("DESCRIPTION", "NEXT_STEPS", "Params")

from ingots.py_bootstrap import Params

DESCRIPTION = "An operation, its parameters and a test"

NEXT_STEPS = """
Declare it in the unit that owns the operations of its domain:

    op_@PYTHON_NAME@ = Factory(@CLASS_NAME@Operation)

If `_get_permissions` asks for a flag, the unit of its test binds the same
flags, and the case of a caller with no permissions becomes a refusal.

A new package `@PARENT@` needs an `__init__.py` too.

Each new folder of tests up to `tests/` needs an `__init__.py`, or
`unittest discover` does not find the test.
"""
