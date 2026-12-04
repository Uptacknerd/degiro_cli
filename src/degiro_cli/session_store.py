"""Persist CLI sessions in the operating-system keyring."""

from __future__ import annotations

import json
from typing import Any

import keyring

from degiro_api.models import Session

SERVICE_NAME = "degiro"


class SessionStoreError(RuntimeError):
    """Raised when a session cannot be read from or written to the keyring."""


def _payload(session: Session) -> dict[str, Any]:
    return {
        "int_account": session.int_account,
        "session_id": session.session_id,
        "username": session.username,
        "device_id": session.device_id,
        "user_tokens": session.user_tokens,
    }


def save_session(session: Session) -> None:
    payload = json.dumps(_payload(session))
    try:
        keyring.set_password(SERVICE_NAME, session.username, payload)
    except keyring.errors.KeyringError as exc:
        raise SessionStoreError(
            "Could not save the Degiro session to the OS keyring."
        ) from exc


def load_session(username: str) -> Session | None:
    try:
        raw = keyring.get_password(SERVICE_NAME, username)
    except keyring.errors.KeyringError as exc:
        raise SessionStoreError(
            "Could not load the Degiro session from the OS keyring."
        ) from exc
    if raw is None:
        return None
    try:
        data = json.loads(raw)
        return Session(
            int_account=data["int_account"],
            session_id=data["session_id"],
            username=data["username"],
            device_id=data["device_id"],
            user_tokens=data.get("user_tokens", []),
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise SessionStoreError("The stored Degiro session is invalid.") from exc


def delete_session(username: str) -> None:
    try:
        keyring.delete_password(SERVICE_NAME, username)
    except keyring.errors.KeyringError as exc:
        raise SessionStoreError(
            "Could not delete the Degiro session from the OS keyring."
        ) from exc


__all__ = [
    "SERVICE_NAME",
    "SessionStoreError",
    "save_session",
    "load_session",
    "delete_session",
]
