"""Thin repository layer: the only code that touches MongoDB collections directly."""

from app.repositories.feedback import FeedbackRepository
from app.repositories.idempotency import IdempotencyRepository
from app.repositories.jobs import JobRepository
from app.repositories.revoked_tokens import RevokedTokenRepository
from app.repositories.templates import TemplateRepository
from app.repositories.users import UserRepository

__all__ = [
    "FeedbackRepository",
    "IdempotencyRepository",
    "JobRepository",
    "RevokedTokenRepository",
    "TemplateRepository",
    "UserRepository",
]
