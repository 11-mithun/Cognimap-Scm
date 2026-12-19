"""APP_ENV=production must not start with the development JWT secret or an .env.example placeholder."""
import pytest

from config import Settings

DEV = "dev-only-secret-change-me-dev-only-secret"
EXAMPLE = "change-me-generate-with-openssl-rand-hex-32"


@pytest.mark.parametrize("secret", [DEV, EXAMPLE, "short", "x" * 31])
def test_production_refuses_weak_or_placeholder_secrets(secret):
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(app_env="production", jwt_secret=secret)


def test_production_accepts_a_strong_secret():
    s = Settings(app_env="production", jwt_secret="a1b2c3d4" * 8)
    assert s.is_prod and s.cookie_secure


def test_development_may_keep_the_dev_secret():
    assert Settings(app_env="development", jwt_secret=DEV).jwt_secret == DEV
