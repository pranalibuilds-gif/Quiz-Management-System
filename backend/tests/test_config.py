from app.core.config import Settings


def test_settings_load_admin_provisioning_values_from_env_file(tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=postgresql+asyncpg://user:pass@localhost/db\n"
        "JWT_SECRET_KEY=a-test-secret-that-is-long-enough-for-validation\n"
        "ADMIN_NAME=Test Admin\n"
        "ADMIN_EMAIL=admin@example.invalid\n"
        "ADMIN_PASSWORD=a-test-admin-password\n",
        encoding="utf-8",
    )

    settings = Settings(_env_file=env_file)

    assert settings.admin_name == "Test Admin"
    assert settings.admin_email == "admin@example.invalid"
    assert settings.admin_password is not None
    assert settings.admin_password.get_secret_value() == "a-test-admin-password"
