"""Who runs an operation, and the caller of a call that tells no one."""

__all__ = ("ANONYMOUS", "Caller")

from dataclasses import dataclass

from .permissions import Permissions


@dataclass(frozen=True, slots=True, kw_only=True)
class Caller:
    """
    Who runs an operation: a user, a service, a command, with its
    permissions; ``is_root`` runs any operation. Immutable: a caller with
    other permissions is another caller,
    ``dataclasses.replace(caller, permissions=...)``.
    """

    uid: str
    permissions: Permissions = Permissions()
    is_root: bool = False


ANONYMOUS = Caller(uid="anonymous")
"""
The caller of a call that tells no one, a transport's by default: it runs
only the operations that require nothing. A caller with more, what anyone
may in an application, is of the addon that knows it, the auth for one.
"""
