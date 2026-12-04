"""Normalize user-supplied phone numbers to canonical E.164 form."""

import re

import phonenumbers
from phonenumbers import NumberParseException, PhoneNumberFormat


class PhoneNumberError(ValueError):
    """Raised when input is not a valid supported phone-number format."""


_ALLOWED_INPUT = re.compile(r"\+?[0-9 ()-]+\Z")
_SAFE_ERROR = "Enter a valid E.164 or Indian national-format phone number."


def normalize_phone_number(value: str) -> str:
    """Accept valid E.164 or India-region national input and return E.164."""
    if not isinstance(value, str):
        raise PhoneNumberError(_SAFE_ERROR)

    candidate = value.strip()
    if not candidate or not _ALLOWED_INPUT.fullmatch(candidate):
        raise PhoneNumberError(_SAFE_ERROR)

    is_international = candidate.startswith("+")
    if not is_international and candidate.startswith("00"):
        # International dialing prefixes are not E.164 or national-format input.
        raise PhoneNumberError(_SAFE_ERROR)

    try:
        parsed = phonenumbers.parse(candidate, None if is_international else "IN")
    except NumberParseException:
        raise PhoneNumberError(_SAFE_ERROR) from None

    if parsed.extension or not phonenumbers.is_possible_number(parsed):
        raise PhoneNumberError(_SAFE_ERROR)
    if not phonenumbers.is_valid_number(parsed):
        raise PhoneNumberError(_SAFE_ERROR)
    if not is_international and phonenumbers.region_code_for_number(parsed) != "IN":
        raise PhoneNumberError(_SAFE_ERROR)

    return phonenumbers.format_number(parsed, PhoneNumberFormat.E164)
