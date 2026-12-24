"""A component, an entity holding a resource, in a module."""

__all__ = ("DESCRIPTION", "NEXT_STEPS", "Params")

from ingots.py_bootstrap import Params

DESCRIPTION = "A component, the class of a resource a project shuts down, and a test"

NEXT_STEPS = """
Put it in a slot of the unit that owns it:

    @PYTHON_NAME@ = Slot(@CLASS_NAME@)

A new package `@PARENT@` needs an `__init__.py` too.

Each new folder of tests up to `tests/` needs an `__init__.py`, or
`unittest discover` does not find the test.
"""
