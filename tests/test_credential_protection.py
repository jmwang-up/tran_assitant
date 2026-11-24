import sys

import pytest

from translation_assistant.credential_protection import CredentialProtectionError, WindowsDPAPIProtector


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI")
def test_dpapi_roundtrip():
    protector = WindowsDPAPIProtector()
    assert protector.available
    value = b"example\x00synthetic"
    cipher = protector.protect(value)
    assert value not in cipher
    assert protector.unprotect(cipher) == value
    with pytest.raises(CredentialProtectionError):
        protector.unprotect(b"invalid sample")


@pytest.mark.skipif(sys.platform == "win32", reason="unsupported-platform behavior")
def test_unavailable_protector():
    protector = WindowsDPAPIProtector()
    assert not protector.available
    for operation in (protector.protect, protector.unprotect):
        with pytest.raises(CredentialProtectionError):
            operation(b"synthetic")
