"""Fail-closed, no-echo password prompting."""

from getpass import GetPassWarning, getpass
from warnings import catch_warnings, simplefilter


def secure_getpass(prompt: str) -> str:
    """Prompt without echo and abort if getpass would fall back to visible input."""
    with catch_warnings():
        simplefilter("error", GetPassWarning)
        return getpass(prompt)
