"""Fail-closed, no-echo password prompting."""

import os
import sys
from getpass import GetPassWarning, getpass
from warnings import catch_warnings, simplefilter


def _platform_name() -> str:
    return os.name


def _windows_console_getpass(prompt: str) -> str:
    """Read from the Windows console without echo, even when stdin is redirected."""
    try:
        import msvcrt
    except ImportError:
        raise RuntimeError("Secure Windows console input is unavailable.") from None

    # A terminal can leave the command-submitting Enter queued for the child process.
    # Drain input that predates this prompt so it cannot be mistaken for an empty password.
    while msvcrt.kbhit():
        character = msvcrt.getwch()
        if character in ("\x00", "\xe0"):
            msvcrt.getwch()

    sys.stderr.write(prompt)
    sys.stderr.flush()
    password: list[str] = []
    while True:
        character = msvcrt.getwch()
        if character in ("\r", "\n"):
            sys.stderr.write("\n")
            sys.stderr.flush()
            return "".join(password)
        if character == "":
            raise EOFError
        if character == "\x03":
            raise KeyboardInterrupt
        if character in ("\x04", "\x1a"):
            raise EOFError
        if character in ("\x00", "\xe0"):
            # Consume the second code for an extended key; neither character is input.
            msvcrt.getwch()
            continue
        if character in ("\b", "\x7f"):
            if password:
                password.pop()
            continue
        password.append(character)


def secure_getpass(prompt: str) -> str:
    """Prompt without echo using the native no-echo console reader on Windows."""
    if _platform_name() == "nt":
        password = _windows_console_getpass(prompt)
    else:
        with catch_warnings():
            simplefilter("error", GetPassWarning)
            password = getpass(prompt)
    if not password:
        raise ValueError("Password prompt returned no input; refusing database connection.")
    return password
