import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for key in ("JWT_SECRET_KEY", "APP_ENV", "DEBUG", "ALLOWED_ORIGINS", "ALLOW_LLM_FALLBACK"):
        monkeypatch.delenv(key, raising=False)


PROD = {"app_env": "production", "debug": False, "jwt_secret_key": "s" * 40}


def make(**overrides) -> Settings:
    return Settings(_env_file=None, **overrides)


def test_local_mode_generates_a_strong_random_jwt_secret(caplog):
    first, second = make(), make()
    assert len(first.jwt_secret_key) >= 48 and first.jwt_secret_key != second.jwt_secret_key


def test_explicit_secret_is_kept():
    assert make(jwt_secret_key="abc").jwt_secret_key == "abc"


def test_production_requires_explicit_strong_secret():
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        make(app_env="production", debug=False, jwt_secret_key=None)
    with pytest.raises(ValidationError, match="at least 32"):
        make(app_env="production", debug=False, jwt_secret_key="short")
    assert make(**PROD).is_production


def test_production_rejects_debug_and_disabled_auth_and_missing_groq_key():
    with pytest.raises(ValidationError, match="DEBUG"):
        make(**{**PROD, "debug": True})
    with pytest.raises(ValidationError, match="AUTH_ENABLED"):
        make(**PROD, auth_enabled=False)
    with pytest.raises(ValidationError, match="GROQ_API_KEY"):
        make(**PROD, llm_provider="groq")


def test_app_env_is_restricted_and_normalised():
    assert make(app_env=" TEST ").app_env == "test"
    with pytest.raises(ValidationError):
        make(app_env="staging")


def test_llm_fallback_defaults_depend_on_environment():
    assert make().allow_llm_fallback is True
    assert make(**PROD).allow_llm_fallback is False
    assert make(**PROD, allow_llm_fallback=True).allow_llm_fallback is True


def test_origins_parse_json_and_csv_and_reject_wildcard():
    assert make(allowed_origins='["https://a.example", "https://b.example"]').allowed_origins == [
        "https://a.example",
        "https://b.example",
    ]
    assert make(allowed_origins="https://a.example, https://b.example").allowed_origins == [
        "https://a.example",
        "https://b.example",
    ]
    with pytest.raises(ValidationError):
        make(allowed_origins="[not json")
    with pytest.raises(ValidationError):
        make(allowed_origins='{"a": 1}')
    with pytest.raises(ValidationError, match="explicit origins"):
        make(allowed_origins="*")


def test_trusted_proxies_parse():
    assert make(trusted_proxies="10.0.0.0/8,127.0.0.1").trusted_proxies == ["10.0.0.0/8", "127.0.0.1"]


def test_debug_aliases():
    assert make(debug="release").debug is False and make(debug="dev").debug is True


def test_score_weights_validation():
    ok = make(score_weights='{"clarity": 0.3, "engagement": 0.15}')
    assert sum(ok.score_weights.values()) == pytest.approx(1.0)
    with pytest.raises(ValidationError, match=r"sum to 1\.0"):
        make(score_weights='{"clarity": 0.9}')
    with pytest.raises(ValidationError, match="Unknown"):
        make(score_weights='{"nonsense": 0.1}')
    with pytest.raises(ValidationError, match="non-negative"):
        make(score_weights='{"clarity": -0.2, "engagement": 0.45}')
    with pytest.raises(ValidationError, match="JSON"):
        make(score_weights="not-json")


def test_numeric_bounds_are_validated():
    with pytest.raises(ValidationError):
        make(judge_blend_weight=1.5)
    with pytest.raises(ValidationError):
        make(job_timeout_seconds=0)
    with pytest.raises(ValidationError):
        make(jwt_algorithm="none")


def test_cookie_security_defaults():
    assert make().cookies_secure is False and make(**PROD).cookies_secure is True
    assert make(**PROD, cookie_secure=False).cookies_secure is False


def test_unexpected_env_files_helper(tmp_path, monkeypatch):
    from app.core import config

    stray = tmp_path / ".env"
    stray.write_text("X=1")
    monkeypatch.setattr(config, "UNEXPECTED_ENV_FILES", [stray, tmp_path / "missing"])
    assert config.find_unexpected_env_files() == [stray]


@pytest.mark.parametrize("name", ["backend/.env.example", ".env.example", "frontend/.env.example"])
def test_env_examples_have_no_comment_read_as_a_value(name):
    from dotenv import dotenv_values

    from app.core.config import BACKEND_ROOT

    path = BACKEND_ROOT.parent / name
    assert path.exists() and [key for key, value in dotenv_values(path).items() if value and "#" in value] == []


def test_a_copied_env_example_starts_with_a_random_secret(monkeypatch):
    from app.core.config import BACKEND_ROOT

    for key in list(Settings.model_fields):
        monkeypatch.delenv(key.upper(), raising=False)
    first, second = (Settings(_env_file=BACKEND_ROOT / ".env.example") for _ in range(2))
    assert first.jwt_secret_key != second.jwt_secret_key  # generated, not text from the file
    assert first.judge_provider is None and first.allow_llm_fallback is True and first.enable_transformers is None
