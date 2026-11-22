from app.repositories.users import DuplicateEmailError, UserRepository

__all__ = ["DuplicateEmailError", "UserService"]


class UserService:
    """User CRUD with public response shaping."""

    def __init__(self, repository: UserRepository | None = None) -> None:
        self.repo = repository or UserRepository()

    def create_user(self, *, email: str, password_hash: str, name: str) -> dict:
        return self.repo.create(email=email, password_hash=password_hash, name=name)

    def get_by_email(self, email: str) -> dict | None:
        return self.repo.get_by_email(email)

    def get_by_id(self, user_id: str) -> dict | None:
        return self.repo.get_by_id(user_id)

    def update_password_hash(self, user_id: str, password_hash: str) -> None:
        self.repo.set_password_hash(user_id, password_hash)

    def public_user(self, user: dict) -> dict:
        return {
            "id": user["_id"],
            "email": user["email"],
            "name": user.get("name") or user["email"],
        }
