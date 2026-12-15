"""BusinessSettingsService — operating configuration with validation."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.booking.policies import WEEKDAY_NAMES, _parse_hhmm
from app.core.security import ValidationError
from app.models import Business, BusinessSettings


class BusinessSettingsService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_or_create(self, business: Business) -> BusinessSettings:
        row = business.settings
        if row is None:
            row = BusinessSettings(business_id=business.id)
            self.db.add(row)
            self.db.flush()
        return row

    def update(self, business: Business, fields: dict) -> BusinessSettings:
        row = self.get_or_create(business)

        if "opening_hours" in fields and fields["opening_hours"] is not None:
            row.opening_hours = self.validate_opening_hours(fields["opening_hours"])

        simple_ints = {
            "slot_interval_minutes": (10, 120),
            "default_duration_minutes": (30, 480),
            "min_party_size": (1, 100),
            "max_party_size": (1, 100),
            "max_days_ahead": (1, 365),
            "min_notice_minutes": (0, 60 * 24 * 7),
            "cancellation_cutoff_hours": (0, 72),
            "capacity_per_slot": (1, 500),
        }
        for key, (low, high) in simple_ints.items():
            if key in fields and fields[key] is not None:
                value = int(fields[key])
                if not low <= value <= high:
                    raise ValidationError(f"{key} must be between {low} and {high}", code="invalid_setting")
                setattr(row, key, value)

        if ("min_party_size" in fields or "max_party_size" in fields) and (row.min_party_size > row.max_party_size):
            raise ValidationError("min_party_size cannot exceed max_party_size", code="invalid_setting")

        if fields.get("default_language"):
            lang = str(fields["default_language"]).strip().lower()
            if lang not in {lang.strip().lower() for lang in row.supported_languages}:
                raise ValidationError(f"language {lang!r} is not in supported_languages", code="invalid_setting")
            row.default_language = lang

        if "supported_languages" in fields and fields["supported_languages"] is not None:
            langs = [str(item).strip().lower() for item in fields["supported_languages"] if item]
            if not langs:
                raise ValidationError("supported_languages cannot be empty", code="invalid_setting")
            row.supported_languages = langs
            if row.default_language not in langs:
                row.default_language = langs[0]

        if fields.get("assistant_name"):
            row.assistant_name = str(fields["assistant_name"]).strip()[:80]
        if "assistant_persona" in fields:
            row.assistant_persona = fields["assistant_persona"]
        if "voice_id" in fields:
            row.voice_id = fields["voice_id"]
        if "ai_config" in fields and isinstance(fields["ai_config"], dict):
            merged = dict(row.ai_config or {})
            merged.update(fields["ai_config"])
            row.ai_config = merged

        self.db.commit()
        self.db.refresh(row)
        return row

    @staticmethod
    def validate_opening_hours(raw: dict) -> dict:
        """Normalise + validate a weekly schedule dict (raises on bad values)."""
        if not isinstance(raw, dict):
            raise ValidationError("opening_hours must be an object", code="invalid_setting")
        validated: dict = {}
        for name in WEEKDAY_NAMES:
            entry = raw.get(name)
            if entry is None:
                continue
            if not isinstance(entry, dict):
                raise ValidationError(f"opening_hours.{name} must be an object")
            closed = bool(entry.get("closed", False))
            open_s = str(entry.get("open", "00:00"))
            close_s = str(entry.get("close", "00:00"))
            _parse_hhmm(open_s), _parse_hhmm(close_s)  # validate format up front
            validated[name] = {
                "open": open_s,
                "close": close_s,
                "closed": closed,
            }
        missing = [name for name in WEEKDAY_NAMES if name not in validated]
        if missing:
            raise ValidationError(
                f"opening_hours is missing weekdays: {', '.join(missing)}",
                code="invalid_setting",
            )
        return validated
