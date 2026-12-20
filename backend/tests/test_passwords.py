from app.auth.passwords import hash_password, verify_password


def test_hash_is_argon2id_and_never_the_password() -> None:
    hashed = hash_password("correct-horse-battery")

    assert hashed.startswith("$argon2id$")
    assert "correct-horse-battery" not in hashed


def test_hashes_are_salted() -> None:
    assert hash_password("correct-horse-battery") != hash_password("correct-horse-battery")


def test_verify_accepts_the_right_password() -> None:
    assert verify_password(hash_password("correct-horse-battery"), "correct-horse-battery")


def test_verify_rejects_a_wrong_password() -> None:
    assert not verify_password(hash_password("correct-horse-battery"), "wrong-horse-battery")


def test_verify_rejects_a_malformed_hash() -> None:
    assert not verify_password("not-a-hash", "correct-horse-battery")
