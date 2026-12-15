from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "PaySplit"
    ADMIN_USER_IDS: str = ""
    APP_ENV: str = "development"
    DEBUG: bool = False
    DATABASE_URL: str
    KORA_SANDBOX_ENABLED: bool = False
    KORA_PRIMARY_ENABLED: bool = False
    KORA_PAYOUTS_ENABLED: bool = False
    KORA_SECRET_KEY: str = ""
    KORA_DEMO_USER_ID: str = ""
    KORA_ACCOUNT_REFERENCE: str = ""
    MONNIFY_SANDBOX_ENABLED: bool = False
    MONNIFY_CONTRACT_CODE: str = ""
    MONNIFY_DEMO_USER_ID: str = ""
    MONNIFY_API_KEY: str = ""
    MONNIFY_SECRET_KEY: str = ""
    HEPAID_TEST_WEBHOOK_SECRET: str = ""
    WALLET_RETURN_PROVIDER: str = ""  # Only for approved, immediate internal postings.
    HEPAID_BASE_URL: str = ""
    HEPAID_SECRET_KEY: str = ""
    SUPABASE_URL: str = ""
    SUPABASE_PUBLISHABLE_KEY: str = ""
    DOJAH_APP_ID: str = ""
    DOJAH_WIDGET_ID: str = ""
    DOJAH_SECRET_KEY: str = ""
    DOJAH_WEBHOOK_SECRET: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
