"""Tests for CLI-owned OS-keyring session persistence."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import keyring
import pytest
from keyring.backend import KeyringBackend

from degiro_api.models import Session
from degiro_cli.session_store import (
    SERVICE_NAME,
    SessionStoreError,
    delete_session,
    load_session,
    save_session,
)


class FakeKeyring(KeyringBackend):
    priority = 100

    def __init__(self) -> None:
        self.store: dict[tuple[str, str], str] = {}
        self.fail_get = False
        self.fail_set = False
        self.fail_delete = False

    def get_password(self, service: str, username: str) -> str | None:
        if self.fail_get:
            raise keyring.errors.KeyringError("simulated failure")
        return self.store.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        if self.fail_set:
            raise keyring.errors.PasswordSetError("simulated failure")
        self.store[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        if self.fail_delete:
            raise keyring.errors.PasswordDeleteError("simulated failure")
        self.store.pop((service, username), None)

    def get_credential(self, service: str, username: str) -> None:
        return None

    def set_credential(self, service: str, username: str, credential: Any) -> None:
        pass


@pytest.fixture
def fake_keyring() -> Iterator[FakeKeyring]:
    fake = FakeKeyring()
    previous = keyring.get_keyring()
    keyring.set_keyring(fake)
    try:
        yield fake
    finally:
        keyring.set_keyring(previous)


def _session() -> Session:
    return Session(
        int_account="test-account",
        session_id="test-session-id",
        username="test-user",
        device_id="test-device",
        user_tokens=[{"token": "test-token"}],
        raw={"should": "not persist"},
    )


def test_save_and_load_round_trip_without_raw_payload(
    fake_keyring: FakeKeyring,
) -> None:
    session = _session()

    save_session(session)
    stored = json.loads(fake_keyring.store[(SERVICE_NAME, session.username)])
    loaded = load_session(session.username)

    assert loaded == Session(
        int_account="test-account",
        session_id="test-session-id",
        username="test-user",
        device_id="test-device",
        user_tokens=[{"token": "test-token"}],
    )
    assert "raw" not in stored


def test_load_missing_session_returns_none(fake_keyring: FakeKeyring) -> None:
    assert load_session("missing-user") is None


@pytest.mark.parametrize(
    "raw",
    [
        "{invalid",
        json.dumps({"int_account": "test-account"}),
    ],
)
def test_load_invalid_session_raises_store_error(
    fake_keyring: FakeKeyring,
    raw: str,
) -> None:
    fake_keyring.store[(SERVICE_NAME, "test-user")] = raw

    with pytest.raises(SessionStoreError, match="stored Degiro session is invalid"):
        load_session("test-user")


def test_keyring_failures_are_reported(fake_keyring: FakeKeyring) -> None:
    fake_keyring.fail_get = True
    with pytest.raises(SessionStoreError, match="Could not load"):
        load_session("test-user")

    fake_keyring.fail_get = False
    fake_keyring.fail_set = True
    with pytest.raises(SessionStoreError, match="Could not save"):
        save_session(_session())

    fake_keyring.fail_set = False
    save_session(_session())
    fake_keyring.fail_delete = True
    with pytest.raises(SessionStoreError, match="Could not delete"):
        delete_session("test-user")


def test_delete_removes_session(fake_keyring: FakeKeyring) -> None:
    save_session(_session())

    delete_session("test-user")

    assert load_session("test-user") is None
