import pytest

from krishinetra_api.security.phone_numbers import PhoneNumberError, normalize_phone_number


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("+91 98765-43210", "+919876543210"),
        ("9876543210", "+919876543210"),
        ("09876543210", "+919876543210"),
        ("+44 20 8366 1177", "+442083661177"),
    ],
)
def test_normalizes_e164_and_indian_national_numbers(value: str, expected: str) -> None:
    assert normalize_phone_number(value) == expected


@pytest.mark.parametrize(
    "value",
    ["", "   ", "12345", "1111111111", "00442083661177", "+91 98765", "+91 98765 43210 ext 4"],
)
def test_rejects_invalid_or_ambiguous_phone_numbers(value: str) -> None:
    with pytest.raises(PhoneNumberError) as error:
        normalize_phone_number(value)
    assert str(error.value) == "Enter a valid E.164 or Indian national-format phone number."
    assert not value.strip() or value.strip() not in str(error.value)


def test_rejects_non_string_without_echoing_input() -> None:
    with pytest.raises(PhoneNumberError):
        normalize_phone_number(object())  # type: ignore[arg-type]
