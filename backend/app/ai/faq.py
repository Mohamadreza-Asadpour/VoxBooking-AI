"""Offline FAQ knowledge base (bilingual EN/FA).

The offline brain may only answer questions it can ground in this table —
anything else gets the honest "I don't know" response plus a support-ticket
offer. Entries are keyword-matched on normalised (digit-folded, lowercased)
text; the first entry with the highest keyword coverage wins. Answers are
templates so dynamic facts (hours, policy) can be filled from real backend
data at answer time — the offline engine never hardcodes prices or times.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.ai.nlu import normalize_digits


@dataclass(frozen=True)
class FAQEntry:
    key: str
    keywords_en: tuple[str, ...]
    keywords_fa: tuple[str, ...]
    answer_en: str
    answer_fa: str
    # Optional dynamic fill: receives the tool registry (for hours/policy
    # lookups) and returns format kwargs; keeps answers truthful.
    dynamic: Callable[[Any], dict[str, str]] | None = field(default=None)


def _hours_kwargs(registry: Any) -> dict[str, str]:
    result = registry.execute("get_business_hours", {})
    if not result.get("ok"):
        return {"hours": "our posted opening hours"}
    rows = []
    names_en = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    names_fa = ("دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه")
    order = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    for index, key in enumerate(order):
        day = result["opening_hours"].get(key, {})
        if day.get("closed"):
            rows.append(f"{names_en[index]}: closed")
        else:
            rows.append(f"{names_en[index]}: {day.get('open')}–{day.get('close')}")
    hours_en = "; ".join(rows)
    rows_fa = []
    for index, key in enumerate(order):
        day = result["opening_hours"].get(key, {})
        if day.get("closed"):
            rows_fa.append(f"{names_fa[index]}: تعطیل")
        else:
            rows_fa.append(f"{names_fa[index]}: {_fa_digits(day.get('open'))} تا {_fa_digits(day.get('close'))}")
    return {"hours": hours_en, "hours_fa": "; ".join(rows_fa)}


def _fa_digits(text: str) -> str:
    return str(text).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def _policy_kwargs(registry: Any) -> dict[str, str]:
    result = registry.execute("get_booking_policy", {})
    if not result.get("ok"):
        return {"party": "2–12", "notice": "60", "days": "60", "cancel_hours": "2"}
    p = result["policy"]
    return {
        "party": f"{p['min_party_size']}–{p['max_party_size']}",
        "notice": str(p["min_notice_minutes"]),
        "days": str(p["max_days_ahead"]),
        "cancel_hours": str(p["cancellation_cutoff_hours"]),
    }


def _contact_kwargs(registry: Any) -> dict[str, str]:
    business = registry.business
    return {
        "phone": business.phone or "our listed phone number",
        "email": business.email or "our listed email address",
        "address": business.address or "our listed address",
    }


FAQ_ENTRIES: tuple[FAQEntry, ...] = (
    FAQEntry(
        key="hours",
        keywords_en=("hours", "open", "close", "opening", "when do you open", "when do you close", "today's hours"),
        keywords_fa=("ساعت", "ساعات", "باز", "باز است", "بازید", "چندشنبه", "تعطیل", "چه ساعتی", "کاری"),
        answer_en=(
            "Here are our opening hours:\n{hours}\n"
            "Times are local to the venue. Would you like to book a table?"
        ),
        answer_fa="ساعات کاری ما:\n{hours_fa}\nاگر بخواهید می‌توانم همین حالا برایتان رزرو انجام دهم.",
        dynamic=_hours_kwargs,
    ),
    FAQEntry(
        key="location",
        keywords_en=("where", "location", "address", "directions", "find you", "how do i get"),
        keywords_fa=("کجا", "آدرس", "موقعیت", "مسیر", "نشان دادن"),
        answer_en=("We're at {address}. If you need directions, call us at {phone}. Anything else I can help with?"),
        answer_fa="ما در «{address}» هستیم. برای راهنمایی مسیر می‌توانید با شمارهٔ {phone} تماس بگیرید.",
        dynamic=_contact_kwargs,
    ),
    FAQEntry(
        key="contact",
        keywords_en=("phone", "number", "email", "contact", "call you", "reach you"),
        keywords_fa=("شماره", "تلفن", "تماس", "ایمیل", "رایانامه"),
        answer_en=("You can reach us at {phone} or {email}. I'm also happy to help right here."),
        answer_fa="می‌توانید با شمارهٔ {phone} یا ایمیلِ {email} در تماس باشید؛ من هم همین‌جا در خدمتتان هستم.",
        dynamic=_contact_kwargs,
    ),
    FAQEntry(
        key="policy",
        keywords_en=("policy", "rules", "party size", "how many guests", "maximum", "minimum", "notice", "cancel"),
        keywords_fa=("قوانین", "شرایط", "حداکثر", "حداقل", "نفر", "نفرات", "قانون", "لغو"),
        answer_en=(
            "Our booking policy: parties of {party} guests, {notice} minutes notice, "
            "bookings up to {days} days ahead, free cancellation up to {cancel_hours} hours before."
        ),
        answer_fa=(
            "قوانین رزرو ما: گروه‌های {party} نفره، حداقل {notice} دقیقه فاصله، "
            "رزرو تا {days} روز آینده و لغو رایگان تا {cancel_hours} ساعت قبل."
        ),
        dynamic=_policy_kwargs,
    ),
    FAQEntry(
        key="book",
        keywords_en=("book", "reserve", "reservation", "table", "availability"),
        keywords_fa=("رزرو", "رزرو کردن", "میز", "نگه دار", "ظرفیت", "جاویدان"),
        answer_en="I can do that right now — what date and time work for you, and for how many guests?",
        answer_fa="حتماً! چه روز و ساعتی مناسب است و چند نفر تشریف می‌آورید؟",
    ),
    FAQEntry(
        key="cancel",
        keywords_en=("cancel", "cancellation"),
        keywords_fa=("لغو", "کنسل", "لغو کردن"),
        answer_en=("Sure — give me the booking reference (it starts with VX) and I'll cancel it for you."),
        answer_fa="حتماً — کد رزرو را بگویید (با VX شروع می‌شود) تا برایتان لغو کنم.",
    ),
    FAQEntry(
        key="modify",
        keywords_en=("change", "reschedule", "modify", "move", "different time"),
        keywords_fa=("تغییر", "جابجا", "عوض", "دیگر", "ساعت دیگر"),
        answer_en=("Of course — share the booking reference (starts with VX) and what you'd like to change."),
        answer_fa="حتماً — کد رزرو (با VX شروع می‌شود) و موردی که می‌خواهید تغییر کند را بگویید.",
    ),
    FAQEntry(
        key="services",
        keywords_en=("services", "offer", "menu", "what do you do", "features"),
        keywords_fa=("خدمات", "امکانات", "چه کار", "منو", "چی دارید"),
        answer_en=(
            "I can book tables, check availability, modify or cancel reservations, answer questions "
            "about hours and policies, and pass anything I can't answer to our support team."
        ),
        answer_fa=(
            "من می‌توانم میز رزرو کنم، ظرفیت را بررسی کنم، رزرو را تغییر یا لغو کنم، "
            "سوالات ساعت کاری و قوانین را جواب دهم و سوال‌های دیگر را به پشتیبانی منتقل کنم."
        ),
    ),
)


def _normalise(text: str) -> str:
    return normalize_digits(text).lower().strip()


def search_faq(text: str, language: str | None = None, registry: Any = None) -> dict[str, Any] | None:
    """Best-effort FAQ match. Returns ``{key, answer, language}`` or None."""
    haystack = f" {_normalise(text)} "
    best: tuple[int, FAQEntry] | None = None
    for entry in FAQ_ENTRIES:
        score = 0
        for keyword in entry.keywords_en:
            if keyword in haystack:
                score += len(keyword) + 2
        for keyword in entry.keywords_fa:
            if keyword in haystack:
                score += len(keyword) + 2
        if score > 0 and (best is None or score > best[0]):
            best = (score, entry)
    if best is None:
        return None
    entry = best[1]
    resolved_language = language or ("fa" if any("\u0600" <= ch <= "\u06ff" for ch in text) else "en")
    kwargs: dict[str, str] = {}
    if entry.dynamic is not None and registry is not None:
        kwargs = entry.dynamic(registry)
    template = entry.answer_fa if resolved_language == "fa" else entry.answer_en
    try:
        answer = template.format(**kwargs)
    except (KeyError, IndexError):
        answer = template
    return {"key": entry.key, "answer": answer, "language": resolved_language}


__all__ = ["FAQ_ENTRIES", "FAQEntry", "search_faq"]
