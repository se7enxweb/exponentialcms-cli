"""Errors and the exit codes the commands end with."""

from __future__ import annotations

# Exit codes. Scripts may rely on them; they are documented in docs/exit-codes.md.
OK = 0
FAILURE = 1  # anything not covered below
USAGE = 2  # a command line that could not be read
NOT_FOUND = 3  # a path, location, class or profile that is not there
AUTH = 4  # refused: not signed in, a credential refused, or not allowed
NETWORK = 5  # the site could not be reached, or answered with a server error
UNSUPPORTED = 6  # the site's contract has no operation for this (yet)
CONFLICT = 7  # someone else changed the content in between
INTERRUPTED = 130


class CLIError(Exception):
    """An error the user sees as one line on standard error, with an exit code."""

    def __init__(self, message: str, code: int = FAILURE, hint: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.hint = hint


class NotFound(CLIError):
    def __init__(self, message: str, hint: str | None = None) -> None:
        super().__init__(message, NOT_FOUND, hint)


class CredentialRefused(CLIError):
    """The site refused the credential itself (401), as opposed to refusing an action (403)."""

    def __init__(self, message: str, hint: str | None = None) -> None:
        super().__init__(message, AUTH, hint)


class Unsupported(CLIError):
    """The operation is not in the contract this site serves. Never emulated."""

    def __init__(self, operation: str, needs: str) -> None:
        super().__init__(
            f"{operation} is not supported by this site's API contract yet",
            UNSUPPORTED,
            f"it needs {needs}; see `exp help capabilities`",
        )
