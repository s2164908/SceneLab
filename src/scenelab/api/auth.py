"""Bearer service tokens map to fixed operator-configured caller identities and roles."""

from __future__ import annotations

import hmac
import os
from collections.abc import Mapping

from fastapi import Request

from scenelab.contracts.errors import ApiErrorCode, SceneLabError
from scenelab.contracts.runs import Caller, CallerRole


class TokenAuth:
    def __init__(self, tokens: Mapping[str, Caller]):
        if not tokens or any(len(token) < 16 or not token.isascii() for token in tokens):
            raise ValueError("Configure at least one ASCII service token of at least 16 characters")
        self._tokens = dict(tokens)

    @classmethod
    def from_environment(cls) -> TokenAuth:
        # Separate variables avoid a credential-bearing JSON document in operator commands/logs.
        tokens = {}
        for role in CallerRole:
            token = os.environ.get(f"SCENELAB_{role.value.upper()}_TOKEN")
            if token:
                if token in tokens:
                    raise ValueError("Caller roles require distinct service tokens")
                tokens[token] = Caller(caller_id=role.value, role=role)
        return cls(tokens)

    def authenticate(self, authorization: str | None) -> Caller:
        if not authorization or not authorization.startswith("Bearer "):
            raise SceneLabError(
                "A bearer service token is required", code=ApiErrorCode.UNAUTHENTICATED
            )
        presented = authorization[7:]
        if not presented.isascii():
            raise SceneLabError("Invalid service token", code=ApiErrorCode.UNAUTHENTICATED)
        caller = None
        for token, identity in self._tokens.items():
            if hmac.compare_digest(token, presented):
                caller = identity
        if caller is None:
            raise SceneLabError("Invalid service token", code=ApiErrorCode.UNAUTHENTICATED)
        return caller


def current_caller(request: Request) -> Caller:
    return request.app.state.auth.authenticate(request.headers.get("Authorization"))
