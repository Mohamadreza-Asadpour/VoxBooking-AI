"""Bilingual (English / Persian) natural-language understanding utilities.

Deterministic, dependency-free parsing used by the Demo orchestrator: language
detection, intent classification, and date / time / party-size extraction.
The live LLM orchestrator does its own reasoning but reuses these helpers for
language detection and result formatting.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

PERSIAN_RANGE = ("\u0600", "\u06ff")

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

EN_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "a couple of": 2,
}
FA_NUMBERS = {
    "یک": 1,
    "دو": 2,
    "سه": 3,
    "چهار": 4,
    "پنج": 5,
    "شش": 6,
    "شیش": 6,
    "هفت": 7,
    "هشت": 8,
    "نه": 9,
    "ده": 10,
    "یازده": 11,
    "دوازده": 12,
    "سیزده": 13,
    "چهارده": 14,
    "پانزده": 15,
    "پونزده": 15,
    "شانزده": 16,
    "شونزده": 16,
    "هفده": 17,
    "هجده": 18,
    "نوزده": 19,
    "بیست": 20,
    "یه": 1,
}
EN_WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}
FA_WEEKDAYS = {
    "شنبه": 5,
    "یکشنبه": 6,
    "دوشنبه": 0,
    "سه‌شنبه": 1,
    "سه شنبه": 1,
    "چهارشنبه": 2,
    "پنجشنبه": 3,
    "پنج شنبه": 3,
    "جمعه": 4,
}
EN_MONTHS = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}
FA_MONTHS = {
    "ژانویه": 1,
    "فوریه": 2,
    "مارس": 3,
    "آپریل": 4,
    "مه": 5,
    "مهرماه": 9,
    "می": 5,
    "ژوئن": 6,
    "جون": 6,
    "ژوئیه": 7,
    "جولای": 7,
    "اوت": 8,
    "سپتامبر": 9,
    "اکتبر": 10,
    "نوامبر": 11,
    "دسامبر": 12,
}

_INTENTS_EN = {
    "booking": ("book", "booking", "reserve", "reservation", "table for", "a table", "reservation for"),
    "modify": ("change", "reschedule", "move my", "modify", "shift my"),
    "cancel": ("cancel", "cancellation"),
    "hours": ("opening hours", "what time do you open", "what time do you close", "hours", "when are you open"),
    "policy": ("policy", "policies", "deposit", "notice"),
    "availability": ("available", "availability", "any slots", "free table", "got space", "got a table"),
    "goodbye": ("bye", "goodbye", "thank you", "thanks", "that's all", "thats all"),
    "support": (
        "complaint",
        "complain",
        "problem",
        "issue",
        "support",
        "human",
        "operator",
        "agent",
        "manager",
        "speak to someone",
        "talk to a person",
    ),
    "ticket": ("ticket", "support request", "follow up", "followup"),
}
_INTENTS_FA = {
    "booking": ("رزرو", "رزرو کردن", "میخوام میز", "یک میز", "یه میز", "میز برای", "نوبت", "نگه دارید"),
    "modify": ("تغییر", "جابجا", "عقب", "جلو انداختن", "تغییر دادن"),
    "cancel": ("لغو", "کنسل", "برداشتن رزرو"),
    "hours": ("ساعت کاری", "چه ساعتی", "باز است", "باز هست", "بازید", "باز", "بسته"),
    "policy": ("قوانین", "قانون", "شرایط", "جریمه"),
    "availability": ("ظرفیت", "خالی", "آزاد", "جای خالی", "میزی دارید"),
    "goodbye": ("ممنون", "متشکر", "خداحافظ", "خدافیس", "کافیه", "همین"),
    "support": ("شکایت", "مشکل", "ایراد", "پشتیبانی", "اپراتور", "کارشناس", "انسان", "مدیر", "مسئول"),
    "ticket": ("تیکت", "پیگیری", "درخواست پشتیبانی"),
}


# ---------------------------------------------------------------- language
def detect_language(text: str) -> str:
    """Return 'fa' when Persian/Arabic script dominates, else 'en'."""
    if not text:
        return "en"
    persian = sum(1 for ch in text if PERSIAN_RANGE[0] <= ch <= PERSIAN_RANGE[1])
    letters = sum(1 for ch in text if ch.isalpha())
    if letters == 0:
        return "fa" if persian else "en"
    return "fa" if persian / max(letters, 1) >= 0.3 else "en"


def normalize_digits(text: str) -> str:
    return text.translate(FA_DIGITS)


_FA_CONFIRM_TOKENS = frozenset({
    "بله", "بلی", "آره", "اره", "درسته", "درست", "تایید", "تأیید", "باشه", "همین", "اوکی", "ثبت",
})
_FA_DENY_TOKENS = frozenset({"نه", "نخیر", "اشتباه", "غلط", "نمیخوام", "بیخیال", "بی‌خیال"})
_EN_CONFIRM_TOKENS = frozenset({
    "yes", "yeah", "yep", "yup", "correct", "confirmed", "confirm", "sure", "ok", "okay",
    "perfect", "please", "do", "go",
})
_EN_CONFIRM_PHRASES = ("sounds good", "that's right", "thats right", "book it", "go ahead", "do it")
_EN_DENY_TOKENS = frozenset({"no", "nope", "nah", "wrong", "incorrect", "don't", "dont", "cancel"})
_EN_DENY_PHRASES = ("not right", "don't book", "dont book")


def _tokens(text: str) -> set[str]:
    """Whitespace/punctuation tokens with Persian digits folded — used so a
    confirmation keyword inside another word (“شماره” contains “اره”!) can
    never count as a confirmation."""
    cleaned = normalize_digits(text.lower())
    raw = re.split(r"[\s،؛,.!?؟:;()\[\]\"']+", cleaned)
    return {token.strip("\u200c").strip() for token in raw if token.strip("\u200c").strip()}


def is_confirmed_word(text: str, language: str) -> bool:
    lowered = normalize_digits(text.lower())
    tokens = _tokens(text)
    if language == "fa":
        return bool(tokens & _FA_CONFIRM_TOKENS)
    if any(phrase in lowered for phrase in _EN_CONFIRM_PHRASES):
        return True
    return bool(tokens & _EN_CONFIRM_TOKENS)


def is_denied_word(text: str, language: str) -> bool:
    lowered = normalize_digits(text.lower())
    tokens = _tokens(text)
    if language == "fa":
        return bool(tokens & _FA_DENY_TOKENS)
    if any(phrase in lowered for phrase in _EN_DENY_PHRASES):
        return True
    return bool(tokens & _EN_DENY_TOKENS)


def is_bare_confirmation(text: str, language: str) -> bool:
    """True only when the WHOLE utterance is a short yes/no — so a customer
    message that merely contains "wrong"/"sure" is never mistaken for a
    decline/confirmation."""
    tokens = _tokens(text)
    if len(tokens) > 3:
        return False
    return is_confirmed_word(text, language) or is_denied_word(text, language)


def detect_intent(text: str, language: str) -> str | None:
    lowered = normalize_digits(text.lower())
    table = _INTENTS_FA if language == "fa" else _INTENTS_EN
    for name in ("cancel", "modify", "booking", "support", "ticket", "hours", "policy", "availability", "goodbye"):
        if any(keyword in lowered for keyword in table[name]):
            return name
    return None


# ------------------------------------------------------------------- dates
def parse_date_reference(text: str, *, tz: ZoneInfo, now: datetime | None = None) -> date | None:
    """Extract a booking date from English or Persian text."""
    cleaned = normalize_digits(text.lower())
    now = now or datetime.now(tz)
    today = now.date()

    if any(word in cleaned for word in ("day after tomorrow", "پس‌فردا", "پس فردا")):
        return today + timedelta(days=2)
    if "tomorrow" in cleaned or "فردا" in cleaned:
        return today + timedelta(days=1)
    if re.search(r"\b(today|tonight)\b", cleaned) or "امروز" in cleaned or "امشب" in cleaned:
        return today

    iso = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", cleaned)
    if iso:
        try:
            return date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        except ValueError:
            return None

    day_month = re.compile(r"\b(\d{1,2})\s+(?:of\s+)?([a-z]+)\b")
    month_day = re.compile(r"\b([a-z]+)\s+(\d{1,2})\b")
    candidates: list[tuple[str, int]] = []
    for match in day_month.finditer(cleaned):
        candidates.append((match.group(2), int(match.group(1))))  # (token, number), day-first
    for match in month_day.finditer(cleaned):
        candidates.append((match.group(1), int(match.group(2))))  # month-first
    for token, number in candidates:
        month = EN_MONTHS.get(token) or FA_MONTHS.get(token)
        if month and 1 <= number <= 31:
            return _next_date_for(today, month, number)

    for name, weekday in EN_WEEKDAYS.items():
        if re.search(rf"\b{name}\b", cleaned):
            return _next_weekday(today, weekday)
    for name, weekday in FA_WEEKDAYS.items():
        if name in cleaned:
            return _next_weekday(today, weekday)
    return None


def _next_weekday(today: date, weekday: int) -> date:
    days_ahead = (weekday - today.weekday()) % 7
    return today + timedelta(days=days_ahead or 7)


def _next_date_for(today: date, month: int, day: int) -> date:
    try:
        candidate = date(today.year, month, day)
    except ValueError:
        return today
    if candidate < today:
        candidate = date(today.year + 1, month, day)
    return candidate


# ------------------------------------------------------------------- times
def parse_time_reference(text: str) -> time | None:
    """Extract a wall-clock time; prefers explicit am/pm and day-part words."""
    cleaned = normalize_digits(text.lower())
    for word, number in EN_NUMBERS.items():
        cleaned = re.sub(rf"\b{word}\b", str(number), cleaned)
    for word, number in FA_NUMBERS.items():
        cleaned = re.sub(word, str(number), cleaned)

    ampm = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)", cleaned)
    if ampm:
        hour = int(ampm.group(1))
        minute = int(ampm.group(2) or 0)
        suffix = ampm.group(3).replace(".", "")
        if hour == 12:
            hour = 0 if suffix == "am" else 12
        elif suffix == "pm" and hour < 12:
            hour += 12
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return time(hour, minute)

    fa_daypart = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(صبح|ظهر|عصر|شب|بامداد)", cleaned)
    if fa_daypart:
        hour = int(fa_daypart.group(1))
        minute = int(fa_daypart.group(2) or 0)
        part = fa_daypart.group(3)
        if part == "صبح" and hour == 12:
            hour = 0
        elif part in ("عصر", "شب") and hour < 12:
            hour += 12
        return time(hour, minute)

    en_daypart = re.search(
        r"\b(\d{1,2})(?::(\d{2}))?\s*(?:o'?clock\s*)?(in the\s*)?(morning|afternoon|evening|night)\b",
        cleaned,
    )
    if en_daypart:
        hour = int(en_daypart.group(1))
        minute = int(en_daypart.group(2) or 0)
        part = en_daypart.group(4)
        if part == "morning" and hour == 12:
            hour = 0
        elif part in ("afternoon", "evening", "night") and hour <= 12:
            hour = hour if hour == 12 else hour + 12
        return time(hour, minute)

    if re.search(r"\bnoon\b", cleaned):
        return time(12, 0)
    if re.search(r"\bmidnight\b", cleaned):
        return time(0, 0)

    iso = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", cleaned)
    if iso:
        return time(int(iso.group(1)), int(iso.group(2)))

    bare = re.search(
        r"(?:^|\s)(?:at\s+|ساعت\s+|\u0633\u0627\u0639\u062a\s+)?(\d{1,2})(?::(\d{2}))?\s*(?:$|[,.\u060c])",
        cleaned,
    )
    if bare:
        hour = int(bare.group(1))
        minute = int(bare.group(2) or 0)
        if 0 <= hour <= 23:
            if hour <= 7 and hour >= 1 and "evening" not in cleaned and "شب" not in cleaned:
                pass
            return time(hour, minute)
    return None


# -------------------------------------------------------------- party size
def parse_party_size(text: str) -> int | None:
    cleaned = normalize_digits(text.lower())
    for word, number in EN_NUMBERS.items():
        cleaned = re.sub(rf"\b{word}\b", str(number), cleaned)
    for word, number in FA_NUMBERS.items():
        cleaned = re.sub(word, str(number), cleaned)

    patterns = (
        r"(?:table|booking|reservation)\s+for\s+(\d{1,2})",
        r"party\s+of\s+(\d{1,2})",
        r"(\d{1,2})\s*(?:people|persons|guests|pax|seats)",
        r"for\s+(\d{1,2})\b",
        r"(\d{1,2})\s*(?:نفر|مهمان|نفره)",
        r"برای\s+(\d{1,2})",
    )
    for pattern in patterns:
        match = re.search(pattern, cleaned)
        if match:
            value = int(match.group(1))
            if 1 <= value <= 40:
                return value
    return None


def parse_name(text: str) -> str | None:
    """Extract a person name from a short utterance like “My name is Sara”.

    Persian names keep their original script; English names are title-cased.
    A trailing phone number ("Ali Rezaei, 0912 345 6789") is stripped so a
    name + contact in one breath still resolves to a name.
    """
    cleaned = normalize_digits(text.strip())
    cleaned = re.sub(r"[!.,?؟،]+$", "", cleaned).strip()
    lowered = cleaned.lower()
    en_patterns = (
        r"my name(?:'s| is)\s+(.{2,60})",
        r"(?:this is|i am|i'm|it's)\s+(.{2,60})",
        r"name\s*[:\-]\s*(.{2,60})",
    )
    for pattern in en_patterns:
        match = re.search(pattern, lowered) or re.search(pattern, cleaned.lower())
        if match:
            return _trim_name(match.group(1))
    fa_patterns = (
        r"(?:اسمم|اسمن|نامم|نام من)\s+(.{2,60})",
        r"من\s+(.{2,60})\s+(?:هستم|هست|ام)",
    )
    for pattern in fa_patterns:
        match = re.search(pattern, cleaned)
        if match:
            return _trim_name(match.group(1))
    if (
        detect_language(cleaned) == "fa"
        and 2 <= len(cleaned.split()) <= 4
        and "رزرو" not in cleaned
        and "میز" not in cleaned
    ):
        return cleaned
    # Name + contact in one breath ("Ali Rezaei, 0912 345 6789"): drop the
    # phone-like tail so the plain-name fallback still resolves.
    stripped = re.sub(r"[,،\s]+\+?\d[\d\s()\-.,]{6,}$", "", cleaned).strip(" ,،")
    if stripped != cleaned:
        words = stripped.split()
        if 1 <= len(words) <= 3 and all(w.isalpha() or not w.isascii() for w in words):
            return _titlecase_name(stripped)
    words = cleaned.split()
    if 1 <= len(words) <= 3 and all(w.isalpha() or not w.isascii() for w in words):
        return _titlecase_name(cleaned)
    return None


_NAME_BREAK_RE = re.compile(
    r"\s*(?:,|،|;)\s*|\s+(?:and|with|و)\s+|\s+(?:my\s+)?(?:phone|number|mobile|email|cell|"
    r"تلفن|شماره|موبایل|ایمیل)\b",
    re.IGNORECASE,
)


def _trim_name(raw: str) -> str | None:
    """Cut a matched name at conjunctions / contact fields that follow it."""
    candidate = _NAME_BREAK_RE.split(raw.strip())[0].strip()
    candidate = re.sub(r"[!.,?؟،]+$", "", candidate).strip()
    if not candidate or any(ch.isdigit() for ch in candidate):
        return None
    if "@" in candidate:
        return None
    return _titlecase_name(candidate)


def _titlecase_name(value: str) -> str:
    return " ".join(word.capitalize() if word.isascii() else word for word in value.split())


def parse_contact(text: str) -> tuple[str | None, str | None]:
    """Extract (phone, email) from an utterance."""
    email_match = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)
    email = email_match.group(0) if email_match else None
    cleaned = normalize_digits(text)
    phone_patterns = (
        r"(?:phone(?:\s+number)?|number|mobile|cell|call me on|call me at|reach me (?:at|on)|"
        r"تلفن|شماره|موبایل)\s*(?:is|are|it's|:|=|\-|:\s*)?\s*(\+?\d[\d ()\-.]{6,}\d)",
        r"(\+\d{1,3}[\d ()\-.]{7,}\d)",
    )
    phone = None
    for pattern in phone_patterns:
        match = re.search(pattern, cleaned, re.IGNORECASE)
        if match:
            phone = re.sub(r"[ ()\-.]", "", match.group(1))
            break
    if phone is None:
        bare = re.search(r"(?<![\w@.])(\+?\d[\d\s]{6,14}\d)(?![\w@.])", cleaned)
        if bare and not email:
            phone = re.sub(r"\s", "", bare.group(1))
    return phone, email


__all__ = [
    "detect_intent",
    "detect_language",
    "is_confirmed_word",
    "is_denied_word",
    "normalize_digits",
    "parse_contact",
    "parse_date_reference",
    "parse_name",
    "parse_party_size",
    "parse_time_reference",
]
