"""Unit tests: bilingual NLU parsing (English + Persian)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.ai import nlu

TZ = ZoneInfo("UTC")


def now() -> datetime:
    return datetime(2026, 12, 15, 12, 0, tzinfo=TZ)  # a Tuesday


class TestLanguageDetection:
    def test_english(self):
        assert nlu.detect_language("I would like to book a table") == "en"

    def test_persian(self):
        assert nlu.detect_language("می‌خواهم یک میز رزرو کنم") == "fa"

    def test_persian_dominant_mixed(self):
        assert nlu.detect_language("سلام، رزرو میز برای 4 نفر") == "fa"

    def test_digits_only(self):
        assert nlu.detect_language("12345") == "en"


class TestPartySize:
    def test_digit_words(self):
        assert nlu.parse_party_size("a table for four people") == 4

    def test_digits(self):
        assert nlu.parse_party_size("party of 6") == 6
        assert nlu.parse_party_size("booking for 2 guests") == 2

    def test_persian_digits_and_words(self):
        assert nlu.parse_party_size("برای ۴ نفر") == 4
        assert nlu.parse_party_size("میز برای شش نفر") == 6

    def test_none_when_absent(self):
        assert nlu.parse_party_size("I want to book tomorrow") is None


class TestDateParsing:
    def test_tomorrow(self):
        assert nlu.parse_date_reference("book for tomorrow", tz=TZ, now=now()) == now().date() + timedelta(days=1)

    def test_today(self):
        assert nlu.parse_date_reference("tonight please", tz=TZ, now=now()) == now().date()

    def test_persian_farda(self):
        assert nlu.parse_date_reference("فردا ساعت ۷", tz=TZ, now=now()) == now().date() + timedelta(days=1)

    def test_weekday(self):
        result = nlu.parse_date_reference("this Friday", tz=TZ, now=now())
        assert result is not None and result.weekday() == 4

    def test_persian_weekday(self):
        result = nlu.parse_date_reference("شنبه میخوام میز", tz=TZ, now=now())
        assert result is not None and result.weekday() == 5

    def test_iso_and_month_day(self):
        assert nlu.parse_date_reference("2026-12-20", tz=TZ, now=now()).isoformat() == "2026-12-20"
        assert nlu.parse_date_reference("December 20", tz=TZ, now=now()).month == 12


class TestTimeParsing:
    def test_ampm(self):
        assert nlu.parse_time_reference("7 PM").hour == 19
        assert nlu.parse_time_reference("at 9 am").hour == 9

    def test_iso24h(self):
        assert nlu.parse_time_reference("19:30") == __import__("datetime").time(19, 30)

    def test_persian_digits_daypart(self):
        parsed = nlu.parse_time_reference("ساعت ۸ شب")
        assert parsed.hour == 20

    def test_english_daypart_words(self):
        assert nlu.parse_time_reference("eight in the evening").hour == 20

    def test_none(self):
        assert nlu.parse_time_reference("just a table please") is None


class TestNameAndContact:
    def test_english_name(self):
        assert nlu.parse_name("My name is Sara Mousavi") == "Sara Mousavi"

    def test_name_with_contact_attached(self):
        assert nlu.parse_name("My name is James Carter and my number is +15551234567") == "James Carter"

    def test_persian_name(self):
        assert nlu.parse_name("اسمم نیلوفر احمدی") is not None

    def test_contact(self):
        phone, _email = nlu.parse_contact("call me at +1 555 987 6543")
        assert phone == "+15559876543"
        _phone2, email2 = nlu.parse_contact("email me at sara@example.com")
        assert email2 == "sara@example.com"


class TestConfirmationWords:
    def test_english(self):
        assert nlu.is_confirmed_word("yes please book it", "en")
        assert nlu.is_denied_word("no, that's wrong", "en")

    def test_persian(self):
        assert nlu.is_confirmed_word("بله، تأیید می‌کنم", "fa")
        assert nlu.is_denied_word("نه، اشتباه است", "fa")

    def test_intent(self):
        assert nlu.detect_intent("I want to book a table", "en") == "booking"
        assert nlu.detect_intent("می‌خوام رزرو کنم", "fa") == "booking"
        assert nlu.detect_intent("cancel my reservation", "en") == "cancel"
        assert nlu.detect_intent("لغو کن", "fa") == "cancel"
