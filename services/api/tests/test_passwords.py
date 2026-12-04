import logging

import pytest

from krishinetra_api.security.passwords import hash_password, verify_password


def test_hashes_with_argon2id_and_verifies_password() -> None:
    password = "not-a-real-user-password"
    encoded = hash_password(password)

    assert encoded.startswith("$argon2id$")
    assert password not in encoded
    assert verify_password(password, encoded)
    assert not verify_password("incorrect-password", encoded)


def test_missing_or_malformed_hash_fails_closed() -> None:
    assert not verify_password("some-password", None)
    assert not verify_password("some-password", "not-a-valid-hash")


def test_empty_password_is_rejected_without_logging(caplog: pytest.LogCaptureFixture) -> None:
    sensitive = "must-not-be-logged"
    with caplog.at_level(logging.DEBUG), pytest.raises(ValueError) as error:
        hash_password("")

    assert sensitive not in str(error.value)
    assert caplog.text == ""
