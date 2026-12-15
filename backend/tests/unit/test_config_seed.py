"""Unit tests: configuration safety, demo mode flags, demo seeder."""

from app.core.config import Settings


class TestConfigSafety:
    def test_demo_mode_without_keys(self):
        settings = Settings(environment="local", database_url="sqlite:///x.db")
        assert settings.demo_mode is True
        assert settings.live_voice_available is False
        assert settings.tts_provider_name is None

    def test_live_mode_with_openai(self):
        settings = Settings(environment="local", openai_api_key="k", database_url="sqlite:///x.db")
        assert settings.demo_mode is False
        assert settings.tts_provider_name == "openai"
        assert settings.stt_provider_name == "openai"

    def test_elevenlabs_takes_priority(self):
        settings = Settings(elevenlabs_api_key="e", openai_api_key="o", database_url="sqlite:///x.db")
        assert settings.tts_provider_name == "elevenlabs"

    def test_production_guards(self):
        settings = Settings(environment="production", debug=True, database_url="sqlite:///x.db")
        errors = settings.validate_production_safety()
        assert any("ADMIN_API_TOKEN" in message for message in errors)
        assert any("DEBUG" in message for message in errors)
        assert any("SQLite" in message for message in errors)

    def test_production_clean(self):
        settings = Settings(
            environment="production", debug=False, admin_api_token="t", database_url="postgresql+psycopg://u:p@h:5432/v"
        )
        assert settings.validate_production_safety() == []

    def test_csv_parsing(self):
        settings = Settings(cors_origins="https://a.example, https://b.example", database_url="sqlite:///x.db")
        assert settings.cors_origins == ["https://a.example", "https://b.example"]


class TestDemoSeed:
    def test_seed_creates_real_rows(self, db_manager, settings):
        from app.demo_seed import seed
        from app.models import Conversation, Customer, Reservation

        seed(reset=True)
        with db_manager.session_factory() as db:
            assert db.query(Customer).count() >= 10
            assert db.query(Reservation).count() > 20
            assert db.query(Conversation).count() >= 18
            # Seed rows are tagged for honest dashboard labelling
            assert db.query(Reservation).filter(Reservation.source == "demo_seed").count() > 0

    def test_seed_is_idempotent_without_reset(self, db_manager, settings):
        from app.demo_seed import seed
        from app.models import Reservation

        seed(reset=True)
        with db_manager.session_factory() as db:
            before = db.query(Reservation).count()
        seed(reset=False)
        with db_manager.session_factory() as db:
            after = db.query(Reservation).count()
        assert after == before
