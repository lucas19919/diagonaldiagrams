"""Typed errors. The engine raises them; only the command line decides how a process ends."""


class SpecError(Exception):
    """The input cannot be drawn as given: msg says why, fix says what to change.

    The command line prints both as one line of JSON and exits 1."""

    def __init__(self, msg, fix="", code="spec", at=None):
        super().__init__(msg)
        self.msg, self.fix, self.code, self.at = msg, fix, code, at


class UsageError(SpecError):
    """The command line can't be read as given. Exit code 2."""
