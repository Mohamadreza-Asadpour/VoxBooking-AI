"""Bilingual response templates for the Demo orchestrator.

English keys live in ``EN_TEXT``, Persian in ``FA_TEXT``. Persian strings use
proper Persian script and Persian digits; both languages stay strictly
monolingual per response, as required by the language-mirroring rule.
"""

from __future__ import annotations

EN_TEXT: dict[str, str] = {
    "greeting": (
        "Hello, welcome to {business}! I'm {assistant}, your virtual booking assistant. "
        "I can check availability, book a table, or update an existing reservation. How can I help?"
    ),
    "fallback": (
        "I can help with reservations — booking a table, checking availability, changing or "
        "cancelling a booking, or telling you our opening hours. Just tell me what you need, "
        'or say "book a table" to get started.'
    ),
    "goodbye": "You're welcome! If you need anything else, just say the word. Have a great day!",
    "ask_party_size": "Happy to help with that! How many guests will be joining?",
    "ask_date": "Wonderful — for which date would you like the reservation?",
    "ask_time": "Great! What time would you prefer?",
    "ask_name": "May I have your full name for the reservation, please?",
    "ask_name_again": "Sorry, I didn't quite catch a name there. Could you tell me your name?",
    "ask_name_retry": "Could you please tell me your full name so I can hold the table for you?",
    "ask_contact": "Thanks! Could I get a phone number or email so we can send your confirmation?",
    "ask_contact_retry": (
        "I'll need a phone number or an email address to confirm the booking — which would you like to share?"
    ),
    "slot_available": ("Great news — {time} on {date} is available for a party of {party}. May I have your name?"),
    "slot_taken_propose": (
        "I'm sorry, {date} at that time is already fully booked. "
        "I do have these times open: {slots}. Would any of those work for you?"
    ),
    "fully_booked": "Unfortunately we're fully booked around then. Is another date an option?",
    "fully_booked_propose": (
        "That time is fully booked. The closest open tables I have are: {slots}. Shall I hold one of those?"
    ),
    "availability_error": (
        "Something went wrong while checking availability ({error}). Could you try again in a moment?"
    ),
    "confirm_summary": (
        "Let me confirm: a table for {party} on {date} at {time}, under {name}, contact {contact}. Shall I book it?"
    ),
    "confirm_denied": "No problem — what would you like to change?",
    "booking_confirmed": (
        "Perfect — your reservation is confirmed! Your booking reference is {reference}: "
        "{party} guests on {date} at {time}. We look forward to seeing you!"
    ),
    "booking_failed": (
        "I'm sorry, I couldn't complete the booking right now. Please try again or contact us directly."
    ),
    "duplicate": "It looks like you already have a reservation around that time. Anything else I can do?",
    "cancelled_flow": "No problem, we can leave it for now. Anything else I can help with?",
    "modify_ask_reference": "Of course — could you give me the booking reference (it starts with VX)?",
    "modify_ask_reference_retry": (
        "I'll need the booking reference or the name and phone number used for the booking, please."
    ),
    "modify_need_reference": "To keep it secure, could you confirm the booking reference for that reservation?",
    "reference_not_found": "I couldn't find a reservation with reference {reference}. Could you double-check it?",
    "already_cancelled": "Reservation {reference} has already been cancelled. Anything else?",
    "modify_found": (
        "I found it: reservation {reference} on {date} at {time} for {party} guests. What would you like to change?"
    ),
    "modify_what_retry": "Sure — you'd like to change the date, the time, or the party size?",
    "modify_confirm_summary": (
        "Let me confirm the change: reservation {reference} moves to {date} at {time} "
        "for {party} guests. Shall I apply it?"
    ),
    "modify_confirmed": "Done! Reservation {reference} is now set for {date} at {time}. Anything else?",
    "modify_conflict": "I'm sorry, that new time is fully booked. Would you like to try another time?",
    "modify_failed": "I couldn't apply that change right now — please try again or contact us directly.",
    "cancel_ask_reference": "I can help with that. What's the booking reference you'd like to cancel?",
    "cancel_ask_reference_retry": "Could you give me the booking reference (it starts with VX)?",
    "cancel_confirm_summary": (
        "Just to confirm, you'd like to cancel reservation {reference} — {party} guests "
        "on {date} at {time}. Is that right?"
    ),
    "cancel_kept": "Alright, the reservation stays as it is. Anything else I can help with?",
    "cancel_confirmed": "Your reservation {reference} has been cancelled. We hope to see you another time!",
    "cancel_failed": "I couldn't cancel that reservation right now — please try again or contact us.",
    "hours_intro": "Here are our opening hours ({tz} time):",
    "closed_label": "closed",
    "policy_intro": "Here's a summary of our booking policy:",
    "policy_party": "Party size",
    "policy_notice": "Notice required",
    "policy_horizon": "Advance booking",
    "policy_cancel": "Free cancellation up to",
    "day_names": "Monday,Tuesday,Wednesday,Thursday,Friday,Saturday,Sunday",
    # --- support tickets & honest unknowns (offline + shared) ---
    "support_ask": (
        "I'm sorry — I don't have reliable information about that right now. "
        "I can send your question to our support team for review. Shall I do that?"
    ),
    "support_confirm": ("Got it. I'll create a ticket with this message: \"{message}\". Shall I send it?"),
    "support_confirmed": (
        "Your request has been sent to our support team.\n"
        "Tracking number: {tracking_code}\n"
        "The team will review your request — please keep this number for follow-up. Anything else?"
    ),
    "support_denied": "No problem, we'll leave it for now. Is there anything else I can help with?",
    "support_failed": ("I couldn't create the ticket right now — please try again in a moment or contact us directly."),
    "ticket_ask_reference": "I can look that up. What's the ticket tracking number (it starts with SUP)?",
    "ticket_not_found": "I couldn't find a ticket with number {tracking_code}. Could you double-check it?",
    "ticket_status": "Ticket {tracking_code} is currently \"{status}\". Anything else you'd like to know?",
    "ask_human": "Sure — connecting you with our team. Could you briefly describe what you need help with?",
}

FA_TEXT: dict[str, str] = {
    "greeting": (
        "سلام، به {business} خوش آمدید! من {assistant} هستم، دستیار رزرو شما. "
        "می‌توانم ظرفیت را بررسی کنم، میز رزرو کنم یا رزرو شما را تغییر دهم. چه کاری می‌توانم انجام دهم؟"
    ),
    "fallback": (
        "می‌توانم در رزرو میز، بررسی ظرفیت، تغییر یا لغو رزرو و اعلام ساعت کاری کمکتان کنم. "
        "کافیست بگویید چه می‌خواهید، یا بنویسید «رزرو میز» تا شروع کنیم."
    ),
    "goodbye": "خواهش می‌کنم! اگر کار دیگری داشتید در خدمتم. روز خوبی داشته باشید!",
    "ask_party_size": "خوشحال می‌شوم کمکتان کنم! چند نفر تشریف می‌آورید؟",
    "ask_date": "عالی! برای چه تاریخی رزرو کنیم؟",
    "ask_time": "بسیار خوب! چه ساعتی را ترجیح می‌دهید؟",
    "ask_name": "برای ثبت رزرو، لطفاً نام کاملتان را بفرمایید.",
    "ask_name_again": "ببخشید، نامی شنیدم نکردم. لطفاً نامتان را بگویید.",
    "ask_name_retry": "لطفاً نام کاملتان را بگویید تا میز را برایتان نگه دارم.",
    "ask_contact": "ممنون! برای ارسال تأییدیه، لطفاً شماره تماس یا ایمیلتان را بفرمایید.",
    "ask_contact_retry": "برای تأیید رزرو به شماره تماس یا ایمیل نیاز دارم — کدام را می‌پسندید؟",
    "slot_available": ("خبر خوب — {time} روز {date} برای {party} نفر ظرفیت داریم. لطفاً نامتان را بفرمایید."),
    "slot_taken_propose": (
        "متأسفم، {date} در آن ساعت تکمیل است. این ساعتها آزاد است: {slots}. کدام برایتان مناسب است؟"
    ),
    "fully_booked": "متأسفانه آن بازه تکمیل است. تاریخ دیگری مدنظرتان هست؟",
    "fully_booked_propose": ("آن ساعت تکمیل است. نزدیک‌ترین میزهای آزاد: {slots}. یکی را نگه دارم؟"),
    "availability_error": ("در بررسی ظرفیت مشکلی پیش آمد ({error}). لطفاً چند لحظه بعد دوباره امتحان کنید."),
    "confirm_summary": (
        "تأیید می‌کنم: میزی برای {party} نفر، {date} ساعت {time}، به نام {name}، تماس {contact}. رزرو کنم؟"
    ),
    "confirm_denied": "موردی نیست — چه چیزی را می‌خواهید تغییر دهید؟",
    "booking_confirmed": (
        "انجام شد! رزرو شما تأیید شد. کد رزرو شما {reference} است: {party} نفر، "
        "{date} ساعت {time}. منتظر دیدارتان هستیم!"
    ),
    "booking_failed": "متأسفانه رزرو در این لحظه انجام نشد. لطفاً دوباره تلاش کنید یا مستقیم تماس بگیرید.",
    "duplicate": "به نظر می‌رسد در همان زمان یک رزرو دیگر دارید. کار دیگری می‌توانم انجام دهم؟",
    "cancelled_flow": "موردی نیست، فعلاً بی‌خیال. کار دیگری هست؟",
    "modify_ask_reference": "حتماً — لطفاً کد رزرو را بگویید (با VX شروع می‌شود).",
    "modify_ask_reference_retry": "لطفاً کد رزرو یا نام و شماره‌ای که با آن رزرو شده را بفرمایید.",
    "modify_need_reference": "برای حفظ امنیت، لطفاً کد رزرو را تأیید کنید.",
    "reference_not_found": "رزروی با کد {reference} پیدا نکردم. لطفاً کد را بررسی کنید.",
    "already_cancelled": "رزرو {reference} قبلاً لغو شده است. کار دیگری هست؟",
    "modify_found": (
        "پیدا کردم: رزرو {reference} در {date} ساعت {time} برای {party} نفر. چه چیزی را می‌خواهید تغییر دهید؟"
    ),
    "modify_what_retry": "حتماً — تاریخ، ساعت یا تعداد نفرات را می‌خواهید تغییر دهید؟",
    "modify_confirm_summary": (
        "تأیید تغییر: رزرو {reference} به {date} ساعت {time} برای {party} نفر منتقل می‌شود. اعمال کنم؟"
    ),
    "modify_confirmed": "انجام شد! رزرو {reference} حالا برای {date} ساعت {time} ثبت است. کار دیگری؟",
    "modify_conflict": "متأسفانه آن ساعت تکمیل است. ساعت دیگری امتحان کنیم؟",
    "modify_failed": "در این لحظه تغییر اعمال نشد — لطفاً دوباره تلاش کنید یا تماس بگیرید.",
    "cancel_ask_reference": "کمکتان می‌کنم. کد رزروی را که می‌خواهید لغو کنید بفرمایید.",
    "cancel_ask_reference_retry": "لطفاً کد رزرو را بگویید (با VX شروع می‌شود).",
    "cancel_confirm_summary": ("تأیید می‌کنید که رزرو {reference} — {party} نفر، {date} ساعت {time} — لغو شود؟"),
    "cancel_kept": "بسیار خوب، رزرو به قوت خودش باقی است. کار دیگری هست؟",
    "cancel_confirmed": "رزرو {reference} لغو شد. امیدواریم دفعه بعد ببینیمتان!",
    "cancel_failed": "در این لحظه لغو انجام نشد — لطفاً دوباره تلاش کنید یا تماس بگیرید.",
    "hours_intro": "ساعات کاری ما به وقت ({tz}):",
    "closed_label": "تعطیل",
    "policy_intro": "خلاصه قوانین رزرو:",
    "policy_party": "تعداد نفرات",
    "policy_notice": "حداقل فاصله تا رزرو",
    "policy_horizon": "رزرو تا",
    "policy_cancel": "لغو رایگان تا",
    "day_names": "دوشنبه,سه‌شنبه,چهارشنبه,پنجشنبه,جمعه,شنبه,یکشنبه",
    # --- support tickets & honest unknowns (offline + shared) ---
    "support_ask": (
        "متأسفم، در حال حاضر اطلاعات دقیقی درباره این موضوع ندارم. "
        "می‌تونم درخواستتون رو برای بررسی به پشتیبانی ارسال کنم. انجام بدم؟"
    ),
    "support_confirm": "خیلی خب. این پیام را ثبت می‌کنم: «{message}». برای پشتیبانی بفرستم؟",
    "support_confirmed": (
        "درخواست شما با موفقیت برای پشتیبانی ارسال شد.\n"
        "شماره پیگیری: {tracking_code}\n"
        "تیم پشتیبانی درخواست شما رو بررسی می‌کنه. لطفاً این شماره رو برای پیگیری نگه دارید. کار دیگری هم بود در خدمتم."
    ),
    "support_denied": "موردی نیست، فعلاً بی‌خیال. کار دیگری می‌توانم انجام دهم؟",
    "support_failed": "در این لحظه ثبت تیکت انجام نشد — لطفاً کمی بعد دوباره تلاش کنید یا مستقیم تماس بگیرید.",
    "ticket_ask_reference": "حتماً. شماره پیگیری تیکت را بفرمایید (با SUP شروع می‌شود).",
    "ticket_not_found": "تیکتی با شمارهٔ {tracking_code} پیدا نکردم. لطفاً شماره را بررسی کنید.",
    "ticket_status": "تیکت {tracking_code} در وضعیت «{status}» است. چیز دیگری لازم دارید؟",
    "ask_human": "حتماً — شما را به کارشناسان می‌رسانم. لطفاً کوتاه بگویید چه کمکی لازم دارید؟",
}

__all__ = ["EN_TEXT", "FA_TEXT"]
