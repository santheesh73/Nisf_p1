"""Idempotency-Key support: replay the first response for a repeated request."""

import json
import re
from collections.abc import Callable
from typing import Any

from app.core.exceptions import ConflictError, NISFError
from app.repositories.idempotency import IdempotencyRepository
from app.utils.hash_utils import stable_hash

KEY_PATTERN = re.compile(r"^[A-Za-z0-9._:\-]{1,128}$")


class InvalidIdempotencyKeyError(NISFError):
    status_code = 422
    code = "invalid_idempotency_key"


class IdempotencyService:
    def __init__(self, repository: IdempotencyRepository | None = None) -> None:
        self.repo = repository or IdempotencyRepository()

    @staticmethod
    def validate_key(key: str) -> str:
        if not KEY_PATTERN.match(key):
            raise InvalidIdempotencyKeyError(
                "Idempotency-Key must be 1-128 characters: letters, digits, '.', '_', ':' or '-'."
            )
        return key

    def run(
        self,
        user_id: str | None,
        endpoint: str,
        key: str,
        payload: dict[str, Any],
        operation: Callable[[], dict[str, Any]],
    ) -> tuple[dict[str, Any], bool]:
        """Return ``(response, replayed)``. ``operation`` runs at most once per (user, endpoint, key)."""
        key = self.validate_key(key)
        request_hash = stable_hash(json.dumps(payload, sort_keys=True, default=str))
        existing = self.repo.reserve(user_id, endpoint, key, request_hash)
        if existing is not None:
            if existing["request_hash"] != request_hash:
                raise ConflictError("This Idempotency-Key was already used with a different request body.")
            if existing.get("response") is None:
                raise ConflictError("A request with this Idempotency-Key is still being processed.")
            return existing["response"], True
        try:
            response = operation()
        except Exception:
            self.repo.release(user_id, endpoint, key)  # let the client retry after a failure
            raise
        self.repo.complete(user_id, endpoint, key, response)
        return response, False
