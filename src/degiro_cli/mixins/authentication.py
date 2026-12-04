"""Authentication and two-factor login flows for the CLI."""

from __future__ import annotations

import sys

from degiro_api import DegiroClient, DegiroError, Session
from degiro_api.exceptions import (
    AccountBlockedError,
    InAppTotpRequiredError,
    SmsRequiredError,
    TotpRequiredError,
)


class AuthenticationMixin:
    @staticmethod
    def _prompt_six_digit_code(prompt: str) -> str:
        while True:
            code = input(prompt).strip()
            if len(code) == 6 and code.isdigit():
                return code
            print("Enter exactly 6 digits.", file=sys.stderr)

    async def _complete_login_2fa(
        self,
        client: DegiroClient,
        exc: DegiroError,
        *,
        save_device: bool,
    ) -> None:
        if isinstance(exc, TotpRequiredError):
            code = self._prompt_six_digit_code(
                "Authenticator app 6-digit code: "
            )
            await client.login_totp(code, save_device=save_device)
            return

        if isinstance(exc, SmsRequiredError):
            await client.request_sms_code()
            print("SMS verification code sent.")
            code = self._prompt_six_digit_code("SMS 6-digit code: ")
            await client.login_sms(code, save_device=save_device)
            return

        if isinstance(exc, InAppTotpRequiredError):
            await client.request_in_app_token()
            print(
                "Approve the login in the Degiro app "
                "(polling every 5 seconds)."
            )
            await client.login_in_app()
            return

        if (
            isinstance(exc, AccountBlockedError)
            and exc.status_text == "accountBlockedPassCode"
        ):
            code = self._prompt_six_digit_code("Device pass-code (6 digits): ")
            await client.login_device(code)
            return

        raise exc

    async def _login(
        self,
        client: DegiroClient,
        username: str,
        password: str,
        *,
        save_device: bool,
    ) -> Session:
        try:
            await client.login(
                username,
                password,
                save_device=save_device,
            )
        except DegiroError as exc:
            await self._complete_login_2fa(
                client,
                exc,
                save_device=save_device,
            )
        if client.session is None:
            raise DegiroError("Login completed without an active session.")
        return client.session
