from app.core.exceptions import ApplicationError
from app.core.security import hash_password, verify_password


def test_argon2_password_storage_and_wrong_password_rejection() -> None:
    encoded = hash_password("stage10-correct-password")

    assert encoded.startswith("$argon2id$")
    assert verify_password("stage10-correct-password", encoded)
    assert not verify_password("stage10-wrong-password", encoded)


def test_missing_jwt_configuration_is_structured(monkeypatch) -> None:
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.setenv("JWT_SECRET_KEY", "")
    monkeypatch.setenv("ENVIRONMENT", "production")
    from app.core.config import get_settings
    from app.core.security import decode_access_token

    get_settings.cache_clear()
    try:
        decode_access_token("invalid.token.value")
        assert False, "missing JWT key should fail closed"
    except ApplicationError as exc:
        assert exc.status_code == 503
        assert exc.code == "auth_not_configured"
    finally:
        get_settings.cache_clear()


def test_missing_adzuna_credentials_is_structured() -> None:
    from app.core.config import Settings
    from app.services.jobs import get_job_provider

    settings = Settings(
        _env_file=None,
        adzuna_api_enabled=True,
        adzuna_app_id=None,
        adzuna_api_key=None,
        demo_data_enabled=True,
    )

    try:
        get_job_provider(settings)
        assert False, "missing Adzuna credentials should fail closed"
    except ApplicationError as exc:
        assert exc.status_code == 503
        assert exc.code == "adzuna_credentials_missing"


def test_missing_gemini_credentials_are_structured() -> None:
    from app.assistant.llm import GeminiLLMService

    try:
        GeminiLLMService(api_key="")
        assert False, "missing Gemini key should fail closed"
    except ApplicationError as exc:
        assert exc.status_code == 503
        assert exc.code == "gemini_not_configured"
