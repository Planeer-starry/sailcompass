"""M12a 口令哈希与 token 单元测试（hashlib.scrypt 加盐）。"""
import pytest

from app import auth


def test_hash_password_verifies_correct_password():
    stored = auth.hash_password("s3cret-pw")
    assert stored.startswith("scrypt$")
    assert auth.verify_password("s3cret-pw", stored) is True


def test_verify_rejects_wrong_password():
    stored = auth.hash_password("s3cret-pw")
    assert auth.verify_password("wrong-pw", stored) is False


def test_hash_is_salted_and_unique():
    first = auth.hash_password("same-pw")
    second = auth.hash_password("same-pw")
    assert first != second
    assert auth.verify_password("same-pw", first)
    assert auth.verify_password("same-pw", second)


def test_verify_rejects_malformed_or_foreign_hash():
    assert auth.verify_password("pw", "") is False
    assert auth.verify_password("pw", "bcrypt$foo") is False
    assert auth.verify_password("pw", "scrypt$bad") is False


def test_session_token_is_random_and_hash_differs():
    token_a, hash_a = auth.new_session_token()
    token_b, hash_b = auth.new_session_token()
    assert token_a != token_b
    assert hash_a == auth.hash_token(token_a)
    assert hash_a != token_a
    assert len(hash_a) == 64