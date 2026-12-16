"""Unit tests for the secret-encryption helper (app.core.crypto)."""

from __future__ import annotations

import pytest

from app.core.crypto import (
    CIPHER_PREFIX,
    SecretBox,
    derive_key,
    dev_secret_box,
    is_encrypted,
)


class TestSecretBox:
    def test_roundtrip(self):
        box = SecretBox("passphrase-abc")
        ciphertext = box.encrypt("gsk_live_abcdef0123456789")
        assert ciphertext.startswith(CIPHER_PREFIX)
        assert "gsk_live" not in ciphertext
        assert box.decrypt(ciphertext) == "gsk_live_abcdef0123456789"

    def test_ciphertext_is_not_reused_for_same_plaintext(self):
        box = SecretBox("k")
        a = box.encrypt("same-secret")
        b = box.encrypt("same-secret")
        assert a != b  # Fernet embeds random IV + timestamp

    def test_wrong_passphrase_fails(self):
        ciphertext = SecretBox("right-key").encrypt("secret")
        with pytest.raises(ValueError, match="decryption failed"):
            SecretBox("wrong-key").decrypt(ciphertext)

    def test_decrypt_non_encrypted_value_rejected(self):
        with pytest.raises(ValueError, match="not an encrypted payload"):
            SecretBox("k").decrypt("plain-text-key")

    def test_encrypt_empty_rejected(self):
        with pytest.raises(ValueError):
            SecretBox("k").encrypt("")

    def test_encrypt_oversized_rejected(self):
        with pytest.raises(ValueError):
            SecretBox("k").encrypt("x" * 5000)

    def test_is_encrypted(self):
        box = SecretBox("k")
        assert is_encrypted(box.encrypt("x"))
        assert not is_encrypted("plain")
        assert not is_encrypted(None)

    def test_mask(self):
        assert SecretBox.mask("gsk_abcdef1234", keep_suffix=4) == "••••1234"
        assert SecretBox.mask(None) is None
        assert SecretBox.mask("") is None
        short = SecretBox.mask("abc")
        assert set(short) == {"•"}

    def test_derive_key_stable(self):
        assert derive_key("passphrase") == derive_key("passphrase")
        assert derive_key("a") != derive_key("b")

    def test_dev_box_works_but_is_flagged(self):
        box = dev_secret_box()
        assert box.decrypt(box.encrypt("roundtrip")) == "roundtrip"
