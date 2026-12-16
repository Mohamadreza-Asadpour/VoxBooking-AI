/* =============================================================================
   VoxBooking AI — Demo conversation brain (assets/js/voice/demo-brain.js)
   Browser-side port of the backend's deterministic bilingual orchestrator.
   It drives the SAME booking engine as the pages do (window.XBDemo): real
   availability checks, duplicate protection, capacity limits and persisted
   reservations — so the demo voice workflow is real, not a canned script.
============================================================================= */
(function () {
  "use strict";

  var FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹";
  function faDigits(text) {
    return String(text).replace(/[0-9]/g, function (d) { return FA_DIGITS[+d]; });
  }
  function enDigits(text) {
    return String(text)
      .replace(/[۰-۹]/g, function (d) { return String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)); })
      .replace(/[٠-٩]/g, function (d) { return String("٠١٢٣٤٥٦٧٨٩".indexOf(d)); });
  }
  function detectLanguage(text) {
    var persian = (text.match(/[\u0600-\u06FF]/g) || []).length;
    var letters = (text.match(/[A-Za-z\u0600-\u06FF]/g) || []).length;
    return letters > 0 && persian / letters >= 0.3 ? "fa" : "en";
  }

  /* ------------------------------------------------------------- templates */
  var T = {
    en: {
      greeting: "Hello, welcome to {business}! I'm {assistant}, your virtual booking assistant. I can check availability, book a table, or update an existing reservation. How can I help?",
      fallback: "I can help with reservations — booking a table, checking availability, changing or cancelling a booking, or telling you our opening hours. Just tell me what you need, or say \"book a table\" to get started.",
      goodbye: "You're welcome! If you need anything else, just say the word. Have a great day!",
      ask_party_size: "Happy to help with that! How many guests will be joining?",
      ask_date: "Wonderful — for which date would you like the reservation?",
      ask_time: "Great! What time would you prefer?",
      ask_name: "May I have your full name for the reservation, please?",
      ask_name_retry: "Could you please tell me your full name so I can hold the table for you?",
      ask_contact: "Thanks! Could I get a phone number or email so we can send your confirmation?",
      ask_contact_retry: "I'll need a phone number or an email address to confirm the booking — which would you like to share?",
      slot_available: "Great news — {time} on {date} is available for a party of {party}. May I have your name?",
      slot_taken_propose: "I'm sorry, {date} at that time is fully booked. I do have these times open: {slots}. Would any of those work?",
      fully_booked_propose: "That time is fully booked. The closest open tables I have are: {slots}. Shall I hold one of those?",
      availability_error: "Something went wrong while checking availability ({error}). Could you try again in a moment?",
      confirm_summary: "Let me confirm: a table for {party} on {date} at {time}, under {name}, contact {contact}. Shall I book it?",
      confirm_denied: "No problem — what would you like to change?",
      booking_confirmed: "Perfect — your reservation is confirmed! Your booking reference is {reference}: {party} guests on {date} at {time}. We look forward to seeing you!",
      booking_failed: "I'm sorry, I couldn't complete the booking right now. Please try again or contact us directly.",
      duplicate: "It looks like you already have a reservation around that time. Anything else I can do?",
      cancelled_flow: "No problem, we can leave it for now. Anything else I can help with?",
      modify_ask_reference: "Of course — could you give me the booking reference (it starts with VX)?",
      modify_ask_reference_retry: "I'll need the booking reference or the name and phone used for the booking, please.",
      reference_not_found: "I couldn't find a reservation with reference {reference}. Could you double-check it?",
      already_cancelled: "Reservation {reference} has already been cancelled. Anything else?",
      modify_found: "I found it: reservation {reference} on {date} at {time} for {party} guests. What would you like to change?",
      modify_what_retry: "Sure — you'd like to change the date, the time, or the party size?",
      modify_confirm_summary: "Let me confirm the change: reservation {reference} moves to {date} at {time} for {party} guests. Shall I apply it?",
      modify_confirmed: "Done! Reservation {reference} is now set for {date} at {time}. Anything else?",
      modify_conflict: "I'm sorry, that new time is fully booked. Would you like to try another time?",
      modify_failed: "I couldn't apply that change right now — please try again or contact us directly.",
      cancel_ask_reference: "I can help with that. What's the booking reference you'd like to cancel?",
      cancel_ask_reference_retry: "Could you give me the booking reference (it starts with VX)?",
      cancel_confirm_summary: "Just to confirm, you'd like to cancel reservation {reference} — {party} guests on {date} at {time}. Is that right?",
      cancel_kept: "Alright, the reservation stays as it is. Anything else I can help with?",
      cancel_confirmed: "Your reservation {reference} has been cancelled. We hope to see you another time!",
      cancel_failed: "I couldn't cancel that reservation right now — please try again or contact us.",
      hours_intro: "Here are our opening hours (browser-local time):",
      closed_label: "closed",
      policy_intro: "Here's a summary of our booking policy:",
      day_names: "Monday,Tuesday,Wednesday,Thursday,Friday,Saturday,Sunday",
      weeks: ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
    },
    fa: {
      greeting: "سلام، به {business} خوش آمدید! من {assistant} هستم، دستیار رزرو شما. می‌توانم ظرفیت را بررسی کنم، میز رزرو کنم یا رزرو شما را تغییر دهم. چه کاری می‌توانم انجام دهم؟",
      fallback: "می‌توانم در رزرو میز، بررسی ظرفیت، تغییر یا لغو رزرو و اعلام ساعت کاری کمکتان کنم. کافیست بگویید چه می‌خواهید، یا بنویسید «رزرو میز» تا شروع کنیم.",
      goodbye: "خواهش می‌کنم! اگر کار دیگری داشتید در خدمتم. روز خوبی داشته باشید!",
      ask_party_size: "خوشحال می‌شوم کمکتان کنم! چند نفر تشریف می‌آورید؟",
      ask_date: "عالی! برای چه تاریخی رزرو کنیم؟",
      ask_time: "بسیار خوب! چه ساعتی را ترجیح می‌دهید؟",
      ask_name: "برای ثبت رزرو، لطفاً نام کاملتان را بفرمایید.",
      ask_name_retry: "لطفاً نام کاملتان را بگویید تا میز را برایتان نگه دارم.",
      ask_contact: "ممنون! برای ارسال تأییدیه، لطفاً شماره تماس یا ایمیلتان را بفرمایید.",
      ask_contact_retry: "برای تأیید رزرو به شماره تماس یا ایمیل نیاز دارم — کدام را می‌پسندید؟",
      slot_available: "خبر خوب — {time} روز {date} برای {party} نفر ظرفیت داریم. لطفاً نامتان را بفرمایید.",
      slot_taken_propose: "متأسفم، {date} در آن ساعت تکمیل است. این ساعتها آزاد است: {slots}. کدام برایتان مناسب است؟",
      fully_booked_propose: "آن ساعت تکمیل است. نزدیک‌ترین میزهای آزاد: {slots}. یکی را نگه دارم؟",
      availability_error: "در بررسی ظرفیت مشکلی پیش آمد ({error}). لطفاً چند لحظه بعد دوباره امتحان کنید.",
      confirm_summary: "تأیید می‌کنم: میزی برای {party} نفر، {date} ساعت {time}، به نام {name}، تماس {contact}. رزرو کنم؟",
      confirm_denied: "موردی نیست — چه چیزی را می‌خواهید تغییر دهید؟",
      booking_confirmed: "انجام شد! رزرو شما تأیید شد. کد رزرو شما {reference} است: {party} نفر، {date} ساعت {time}. منتظر دیدارتان هستیم!",
      booking_failed: "متأسفانه رزرو در این لحظه انجام نشد. لطفاً دوباره تلاش کنید یا مستقیم تماس بگیرید.",
      duplicate: "به نظر می‌رسد در همان زمان یک رزرو دیگر دارید. کار دیگری می‌توانم انجام دهم؟",
      cancelled_flow: "موردی نیست، فعلاً بی‌خیال. کار دیگری هست؟",
      modify_ask_reference: "حتماً — لطفاً کد رزرو را بگویید (با VX شروع می‌شود).",
      modify_ask_reference_retry: "لطفاً کد رزرو یا نام و شماره‌ای که با آن رزرو شده را بفرمایید.",
      reference_not_found: "رزروی با کد {reference} پیدا نکردم. لطفاً کد را بررسی کنید.",
      already_cancelled: "رزرو {reference} قبلاً لغو شده است. کار دیگری هست؟",
      modify_found: "پیدا کردم: رزرو {reference} در {date} ساعت {time} برای {party} نفر. چه چیزی را می‌خواهید تغییر دهید؟",
      modify_what_retry: "حتماً — تاریخ، ساعت یا تعداد نفرات را می‌خواهید تغییر دهید؟",
      modify_confirm_summary: "تأیید تغییر: رزرو {reference} به {date} ساعت {time} برای {party} نفر منتقل می‌شود. اعمال کنم؟",
      modify_confirmed: "انجام شد! رزرو {reference} حالا برای {date} ساعت {time} ثبت است. کار دیگری؟",
      modify_conflict: "متأسفانه آن ساعت تکمیل است. ساعت دیگری امتحان کنیم؟",
      modify_failed: "در این لحظه تغییر اعمال نشد — لطفاً دوباره تلاش کنید یا تماس بگیرید.",
      cancel_ask_reference: "کمکتان می‌کنم. کد رزروی را که می‌خواهید لغو کنید بفرمایید.",
      cancel_ask_reference_retry: "لطفاً کد رزرو را بگویید (با VX شروع می‌شود).",
      cancel_confirm_summary: "تأیید می‌کنید که رزرو {reference} — {party} نفر، {date} ساعت {time} — لغو شود؟",
      cancel_kept: "بسیار خوب، رزرو به قوت خودش باقی است. کار دیگری هست؟",
      cancel_confirmed: "رزرو {reference} لغو شد. امیدواریم دفعه بعد ببینیمتان!",
      cancel_failed: "در این لحظه لغو انجام نشد — لطفاً دوباره تلاش کنید یا تماس بگیرید.",
      hours_intro: "ساعات کاری ما به وقت (زبان مرورگر):",
      closed_label: "تعطیل",
      policy_intro: "خلاصه قوانین رزرو:",
      policy_party: "تعداد نفرات",
      policy_notice: "حداقل فاصله تا رزرو",
      policy_horizon: "سقف رزرو",
      policy_cancel: "لغو رایگان تا",
      day_names: "دوشنبه,سه‌شنبه,چهارشنبه,پنجشنبه,جمعه,شنبه,یکشنبه",
      weeks: ["یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه"]
    }
  };

  /* --------------------------------------------------------------- parsing */
  var EN_NUMBERS = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12 };
  var FA_NUMBERS = { "یک": 1, "دو": 2, "سه": 3, "چهار": 4, "پنج": 5, "شش": 6, "شیش": 6, "هفت": 7, "هشت": 8, "نه": 9, "ده": 10, "یه": 1 };
  var EN_MONTHS = { january: 1, jan: 1, february: 2, feb: 2, march: 3, mar: 3, april: 4, apr: 4, may: 5, june: 6, jun: 6, july: 7, jul: 7, august: 8, aug: 8, september: 9, sep: 9, october: 10, oct: 10, november: 11, nov: 11, december: 12, dec: 12 };

  var INTENTS_EN = {
    cancel: ["cancel", "cancellation"], modify: ["change", "reschedule", "move my", "modify"],
    booking: ["book", "booking", "reserve", "reservation", "table for", "a table"],
    hours: ["opening hours", "what time do you open", "what time do you close", "hours", "when are you open"],
    policy: ["policy", "policies", "deposit"], availability: ["available", "availability", "any slots", "free table"],
    goodbye: ["bye", "goodbye", "thank you", "thanks", "that's all"]
  };
  var INTENTS_FA = {
    cancel: ["لغو", "کنسل"], modify: ["تغییر", "جابجا", "عقب"],
    booking: ["رزرو", "میخوام میز", "یک میز", "یه میز", "میز برای", "نوبت"],
    hours: ["ساعت کاری", "چه ساعتی", "باز است", "باز هست", "باز", "بسته"],
    policy: ["قوانین", "قانون", "شرایط"], availability: ["ظرفیت", "خالی", "آزاد", "جای خالی"],
    goodbye: ["ممنون", "متشکر", "خداحافظ", "کافیه"]
  };

  function normalize(text) {
    var out = enDigits(text.toLowerCase());
    Object.keys(FA_NUMBERS).forEach(function (word) {
      out = out.replace(new RegExp(word, "g"), " " + FA_NUMBERS[word] + " ");
    });
    Object.keys(EN_NUMBERS).forEach(function (word) {
      out = out.replace(new RegExp("\\b" + word + "\\b", "g"), String(EN_NUMBERS[word]));
    });
    return out.replace(/\s+/g, " ").trim();
  }

  function detectIntent(text, lang) {
    var lowered = normalize(text);
    var table = lang === "fa" ? INTENTS_FA : INTENTS_EN;
    var order = ["cancel", "modify", "booking", "hours", "policy", "availability", "goodbye"];
    for (var i = 0; i < order.length; i++) {
      if (table[order[i]].some(function (kw) { return lowered.indexOf(kw) !== -1; })) return order[i];
    }
    return null;
  }

  function parsePartySize(text) {
    var cleaned = normalize(text);
    var patterns = [
      /(?:table|booking|reservation)\s+for\s+(\d{1,2})/, /party\s+of\s+(\d{1,2})/,
      /(\d{1,2})\s*(?:people|persons|guests|pax|seats)/, /for\s+(\d{1,2})\b/,
      /(\d{1,2})\s*(?:نفر|مهمان|نفره)/, /برای\s+(\d{1,2})/
    ];
    for (var i = 0; i < patterns.length; i++) {
      var match = cleaned.match(patterns[i]);
      if (match) {
        var value = +match[1];
        if (value >= 1 && value <= 40) return value;
      }
    }
    return null;
  }

  function parseDate(text) {
    var cleaned = normalize(text);
    var now = new Date();
    var day = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    if (/day after tomorrow|پس‌فردا|پس فردا/.test(cleaned)) day.setDate(day.getDate() + 2);
    else if (/tomorrow|فردا/.test(cleaned)) day.setDate(day.getDate() + 1);
    else if (/\b(today|tonight)\b|امروز|امشب/.test(cleaned)) { /* today */ }
    else {
      var iso = cleaned.match(/\b(\d{4})-(\d{2})-(\d{2})\b/);
      if (iso) return iso[1] + "-" + iso[2] + "-" + iso[3];
      var monthDay = cleaned.match(/\b([a-z]+)\s+(\d{1,2})\b/);
      var dayMonth = cleaned.match(/\b(\d{1,2})\s+(?:of\s+)?([a-z]+)\b/);
      var match = monthDay || dayMonth;
      if (match) {
        var monthToken = monthDay ? match[1] : match[2];
        var dayToken = +(monthDay ? match[2] : match[1]);
        var month = EN_MONTHS[monthToken];
        if (month && dayToken >= 1 && dayToken <= 31) {
          var candidate = new Date(now.getFullYear(), month - 1, dayToken);
          if (candidate < day) candidate.setFullYear(candidate.getFullYear() + 1);
          return fmtDateKey(candidate);
        }
      }
      var enWeekday = cleaned.match(/\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b/);
      var faWeekdays = [["شنبه", 6], ["یکشنبه", 0], ["دوشنبه", 1], ["سه‌شنبه", 2], ["سه شنبه", 2], ["چهارشنبه", 3], ["پنجشنبه", 4], ["جمعه", 5]];
      var weekday = null;
      if (enWeekday) weekday = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"].indexOf(enWeekday[1]);
      if (weekday === null) {
        for (var i = 0; i < faWeekdays.length; i++) {
          if (cleaned.indexOf(faWeekdays[i][0]) !== -1) { weekday = faWeekdays[i][1]; break; }
        }
      }
      if (weekday !== null) {
        var delta = (weekday - day.getDay() + 7) % 7 || 7;
        day.setDate(day.getDate() + delta);
      } else return null;
    }
    return fmtDateKey(day);
  }

  function fmtDateKey(d) {
    function pad(n) { return n < 10 ? "0" + n : String(n); }
    return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
  }

  function parseTime(text) {
    var cleaned = normalize(text);
    var ampm = cleaned.match(/(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)/);
    if (ampm) {
      var hour = +ampm[1], minute = +(ampm[2] || 0);
      var pm = ampm[3].replace(/\./g, "") === "pm";
      if (hour === 12) hour = pm ? 12 : 0; else if (pm) hour += 12;
      if (hour >= 0 && hour <= 23) return pad(hour) + ":" + pad(minute);
    }
    var faPart = cleaned.match(/(\d{1,2})(?::(\d{2}))?\s*(صبح|ظهر|عصر|شب)/);
    if (faPart) {
      var h = +faPart[1], m = +(faPart[2] || 0);
      if (faPart[3] === "صبح" && h === 12) h = 0;
      else if ((faPart[3] === "عصر" || faPart[3] === "شب") && h < 12) h += 12;
      return pad(h) + ":" + pad(m);
    }
    var enPart = cleaned.match(/(\d{1,2})(?::(\d{2}))?\s*(?:o'?clock\s*)?(?:in the\s*)?(morning|afternoon|evening|night)/);
    if (enPart) {
      var hh = +enPart[1], mm = +(enPart[2] || 0);
      if (enPart[3] === "morning" && hh === 12) hh = 0;
      else if (enPart[3] !== "morning" && hh <= 12) hh = hh === 12 ? 12 : hh + 12;
      return pad(hh) + ":" + pad(mm);
    }
    var iso = cleaned.match(/\b([01]?\d|2[0-3]):([0-5]\d)\b/);
    if (iso) return pad(+iso[1]) + ":" + pad(+iso[2]);
    var bare = cleaned.match(/(?:^|\s)(?:at\s+|ساعت\s+)?(\d{1,2})(?::(\d{2}))?\s*(?:$|[,.،])/);
    if (bare) {
      var b = +bare[1];
      if (b >= 0 && b <= 23) return pad(b) + ":" + pad(+(bare[2] || 0));
    }
    return null;
  }

  function pad(n) { return n < 10 ? "0" + n : String(n); }

  var NAME_BREAK = /\s*(?:,|،|;)\s*|\s+(?:and|with|و)\s+|\s+(?:my\s+)?(?:phone|number|mobile|email|cell|تلفن|شماره|موبایل|ایمیل)\b/i;

  function parseName(text) {
    var cleaned = enDigits(text.trim()).replace(/[!.,?؟،]+$/, "").trim();
    var patterns = [/my name(?:'s| is)\s+(.{2,60})/i, /(?:this is|i am|i'm|it's)\s+(.{2,60})/i, /name\s*[:\-]\s*(.{2,60})/i];
    for (var i = 0; i < patterns.length; i++) {
      var match = cleaned.match(patterns[i]);
      if (match) return trimName(match[1]);
    }
    var faPatterns = [/(?:اسمم|اسمن|نامم|نام من)\s+(.{2,60})/];
    for (var j = 0; j < faPatterns.length; j++) {
      var m2 = cleaned.match(faPatterns[j]);
      if (m2) return trimName(m2[1]);
    }
    // Name + contact in one breath ("Ali Rezaei, 0912 345 6789"): drop the
    // phone-like tail so the plain-name fallback still resolves.
    var plain = cleaned.replace(/[,،\s]+\+?\d[\d\s()\-.,]{6,}$/, "").replace(/[,،\s]+$/, "").trim();
    if (plain && plain !== cleaned) {
      var sw = plain.split(/\s+/);
      if (sw.length >= 1 && sw.length <= 3 &&
          sw.every(function (w) { return /^[\u0600-\u06FF]+$/.test(w) || (/^[A-Za-z]+$/.test(w) && w.length > 1); })) {
        return titleCase(plain);
      }
    }
    var words = cleaned.split(/\s+/);
    if (words.length >= 1 && words.length <= 3 &&
        words.every(function (w) { return /^[\u0600-\u06FF]+$/.test(w) || (/^[A-Za-z]+$/.test(w) && w.length > 1); })) {
      return titleCase(cleaned);
    }
    return null;
  }
  function trimName(raw) {
    var candidate = (raw.split(NAME_BREAK)[0] || "").replace(/[!.,?؟،]+$/, "").trim();
    if (!candidate || /\d/.test(candidate) || candidate.indexOf("@") !== -1) return null;
    return titleCase(candidate);
  }
  function titleCase(value) {
    return value.split(/\s+/).map(function (word) {
      return /^[\u0600-\u06FF]+$/.test(word) ? word : word.charAt(0).toUpperCase() + word.slice(1).toLowerCase();
    }).join(" ");
  }

  function parseContact(text) {
    var email = (text.match(/[\w.+-]+@[\w-]+\.[\w.-]+/) || [null])[0];
    var cleaned = enDigits(text);
    var phone = null;
    var patterns = [
      /(?:phone(?:\s+number)?|number|mobile|cell|call me (?:on|at)|reach me (?:at|on)|تلفن|شماره|موبایل)\s*(?:is|are|:|=|-)?\s*(\+?\d[\d ()\-.]{6,}\d)/i,
      /(\+\d{1,3}[\d ()\-.]{7,}\d)/
    ];
    for (var i = 0; i < patterns.length; i++) {
      var match = cleaned.match(patterns[i]);
      if (match) { phone = match[1].replace(/[ ()\-.]/g, ""); break; }
    }
    if (!phone && !email) {
      var bare = cleaned.match(/(^|[^\w@.])(\+?\d[\d\s]{6,14}\d)(?![\w@.])/);
      if (bare) phone = bare[2].replace(/\s/g, "");
    }
    return { phone: phone, email: email };
  }

  function tokens(text) {
    return String(text).split(/[\s،؛,.!?؟:;()\[\]"'،]+/).map(function (token) {
      return token.replace(/\u200c/g, "").toLowerCase();
    }).filter(function (token) { return token.length > 0; });
  }
  var FA_CONFIRM = ["بله", "بلی", "آره", "اره", "درسته", "درست", "تایید", "تأیید", "باشه", "همین", "اوکی", "ثبت"];
  var FA_DENY = ["نه", "نخیر", "اشتباه", "غلط", "نمیخوام", "بیخیال"];
  var EN_CONFIRM = ["yes", "yeah", "yep", "correct", "confirmed", "confirm", "sure", "ok", "okay", "perfect", "please"];
  var EN_CONFIRM_PHRASES = ["sounds good", "that's right", "thats right", "book it", "go ahead", "do it"];
  var EN_DENY = ["no", "nope", "nah", "wrong", "incorrect", "don't", "dont"];
  var EN_DENY_PHRASES = ["not right", "don't book", "dont book"];

  function isConfirmed(text, lang) {
    var lowered = normalize(text);
    var words = tokens(text);
    if (lang === "fa") return words.some(function (w) { return FA_CONFIRM.indexOf(w) !== -1; });
    if (EN_CONFIRM_PHRASES.some(function (p) { return lowered.indexOf(p) !== -1; })) return true;
    return words.some(function (w) { return EN_CONFIRM.indexOf(w) !== -1; });
  }
  function isDenied(text, lang) {
    var lowered = normalize(text);
    var words = tokens(text);
    if (lang === "fa") return words.some(function (w) { return FA_DENY.indexOf(w) !== -1; });
    if (EN_DENY_PHRASES.some(function (p) { return lowered.indexOf(p) !== -1; })) return true;
    return words.some(function (w) { return EN_DENY.indexOf(w) !== -1; });
  }

  /* ------------------------------------------------------------ formatting */
  var MONTH_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  var MONTH_FA = ["ژانویه", "فوریه", "مارس", "آپریل", "مه", "ژوئن", "ژوئیه", "اوت", "سپتامبر", "اکتبر", "نوامبر", "دسامبر"];
  var DAY_EN = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  var DAY_FA = ["یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه"];

  function fmtTime(hhmm, lang) {
    if (lang === "fa") return faDigits(hhmm);
    var parts = hhmm.split(":");
    var hour = +parts[0], minute = +parts[1];
    var suffix = hour < 12 ? "AM" : "PM";
    var display = ((hour + 11) % 12) + 1;
    return minute ? display + ":" + pad(minute) + " " + suffix : display + ":00 " + suffix;
  }
  function fmtDate(dateKey, lang) {
    var d = new Date(dateKey + "T12:00:00");
    return lang === "fa"
      ? DAY_FA[d.getDay()] + " " + faDigits(d.getDate()) + " " + MONTH_FA[d.getMonth()]
      : DAY_EN[d.getDay()] + ", " + MONTH_EN[d.getMonth()] + " " + d.getDate();
  }
  function fmtSlots(times, lang) {
    var list = times.slice(0, 6);
    return lang === "fa" ? list.map(function (t) { return faDigits(t); }).join("، ") : list.join(", ");
  }

  /* ------------------------------------------------------------ the brain */
  function create(session) {
    var lang = session.language === "fa" ? "fa" : "en";
    var state = { stage: "idle", booking: {}, proposedSlots: [], modifying: {}, cancelling: {}, lastReference: null };
    var t = function (key) {
      var template = T[lang][key] || T.en[key] || key;
      var args = Array.prototype.slice.call(arguments, 1);
      return template.replace(/\{(\w+)\}/g, function (m, field) {
        return args.reduce(function (acc, item) {
          return item && item[field] !== undefined ? item[field] : acc;
        }, m);
      }).replace(/\{(\w+)\}/g, function (m, field) { return "{" + field + "}"; });
    };
    function fill(template, values) {
      return template.replace(/\{(\w+)\}/g, function (m, field) {
        return values[field] !== undefined ? values[field] : m;
      });
    }

    function tool(name, args, fn) {
      var event = { tool: name, arguments: args, ok: true, result: null };
      try {
        event.result = fn();
      } catch (e) {
        event.ok = false;
        event.result = { ok: false, error: { code: e.code || "error", message: e.message } };
      }
      return event;
    }

    function missingFields(booking) {
      var missing = [];
      if (!booking.party_size) missing.push("party_size");
      if (!booking.date) missing.push("date");
      if (!booking.time) missing.push("time");
      return missing;
    }

    function extractDetails(text) {
      return {
        party_size: parsePartySize(text),
        date: parseDate(text),
        time: parseTime(text),
        name: parseName(text),
        contact: parseContact(text)
      };
    }

    function checkAndContinue(text, details) {
      var booking = state.booking;
      ["party_size", "date", "time"].forEach(function (key) {
        if (details && details[key] !== null && details[key] !== undefined) booking[key] = details[key];
      });
      var missing = missingFields(booking);
      if (missing.length) return turn(T[lang][missing[0] === "party_size" ? "ask_party_size" : missing[0] === "date" ? "ask_date" : "ask_time"]);

      var dateIso = booking.date + "T" + booking.time + ":00";
      var event = tool("check_availability", { date: booking.date, time: booking.time, party_size: booking.party_size }, function () {
        return window.XBDemo.availability(booking.date, booking.party_size);
      });
      var result = event.result;
      var matched = result.slots ? result.slots.filter(function (s) { return s.local_time === booking.time; })[0] : null;
      if (!result.slots || result.slots.length === 0) {
        return turn(fill(T[lang].availability_error, { error: "closed" }), [event]);
      }
      if (matched && matched.available) {
        state.stage = "booking_collect";
        return turn(fill(T[lang].slot_available, {
          time: fmtTime(booking.time, lang), date: fmtDate(booking.date, lang),
          party: lang === "fa" ? faDigits(booking.party_size) : booking.party_size
        }), [event]);
      }
      var alternatives = result.slots.filter(function (s) { return s.available; }).slice(0, 6);
      if (alternatives.length) {
        state.stage = "booking_alternatives";
        state.proposedSlots = alternatives;
        return turn(fill(T[lang].slot_taken_propose, {
          date: fmtDate(booking.date, lang), slots: fmtSlots(alternatives.map(function (s) { return s.local_time; }), lang)
        }), [event]);
      }
      state.stage = "idle";
      return turn(fill(T[lang].availability_error, { error: "fully booked" }), [event]);
    }

    function presentSummary() {
      var booking = state.booking;
      state.stage = "booking_confirm";
      var contact = booking.phone || booking.email;
      return turn(fill(T[lang].confirm_summary, {
        party: lang === "fa" ? faDigits(booking.party_size) : booking.party_size,
        date: fmtDate(booking.date, lang), time: fmtTime(booking.time, lang),
        name: booking.name, contact: contact
      }));
    }

    function confirmBooking() {
      var booking = state.booking;
      var event = tool("create_reservation", {
        date: booking.date, time: booking.time, party_size: booking.party_size,
        name: booking.name, phone: booking.phone, email: booking.email, confirmed: true
      }, function () {
        return window.XBDemo.createReservation({
          party_size: booking.party_size,
          reserved_at: booking.date + "T" + booking.time + ":00",
          customer: { name: booking.name, phone: booking.phone || null, email: booking.email || null },
          source: "voice_ai"
        });
      });
      state.stage = "idle";
      if (!event.ok) {
        if (event.result.code === "slot_unavailable") return checkAndContinue(null, null);
        if (event.result.code === "duplicate_booking") return turn(T[lang].duplicate, [event]);
        return turn(T[lang].booking_failed, [event]);
      }
      state.lastReference = event.result.reference;
      return turn(fill(T[lang].booking_confirmed, {
        reference: event.result.reference,
        party: lang === "fa" ? faDigits(booking.party_size) : booking.party_size,
        date: fmtDate(booking.date, lang), time: fmtTime(booking.time, lang)
      }), [event], { reference: event.result.reference, status: event.result.status, action: "created" }, "booking_created",
        { name: booking.name, phone: booking.phone, email: booking.email, language: lang });
    }

    function answerHours() {
      var event = tool("get_business_hours", {}, function () {
        return window.XBDemo.businessSettings();
      });
      var hours = event.result.settings.openingHours;
      var names = T[lang].day_names.split(",");
      var order = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
      var lines = order.map(function (key, index) {
        var info = hours[key];
        if (!info || info.closed) return "• " + names[index] + ": " + T[lang].closed_label;
        var range = info.open + "–" + info.close;
        return "• " + names[index] + ": " + (lang === "fa" ? faDigits(range) : range);
      });
      return turn(T[lang].hours_intro + "\n" + lines.join("\n"), [event]);
    }

    function answerPolicy() {
      var event = tool("get_booking_policy", {}, function () {
        return window.XBDemo.businessSettings();
      });
      var p = event.result.settings;
      if (lang === "fa") {
        return turn(T[lang].policy_intro + "\n" +
          "• " + T[lang].policy_party + ": " + faDigits(p.minPartySize) + "–" + faDigits(p.maxPartySize) + " نفر\n" +
          "• " + T[lang].policy_notice + ": " + faDigits(p.minNoticeMinutes) + " دقیقه\n" +
          "• " + T[lang].policy_horizon + ": " + faDigits(p.maxDaysAhead) + " روز\n" +
          "• " + T[lang].policy_cancel + ": " + faDigits(p.cancellationCutoffHours) + " ساعت", [event]);
      }
      return turn(T[lang].policy_intro + "\n" +
        "• Party size: " + p.minPartySize + "–" + p.maxPartySize + " guests\n" +
        "• Notice required: " + p.minNoticeMinutes + " minutes\n" +
        "• Book up to: " + p.maxDaysAhead + " days ahead\n" +
        "• Free cancellation: up to " + p.cancellationCutoffHours + " hours before", [event]);
    }

    function turn(text, toolEvents, bookingUpdate, outcomeHint, customerUpdates) {
      return {
        text: text, language: lang,
        tool_events: toolEvents || [],
        booking_update: bookingUpdate || null,
        outcome_hint: outcomeHint || null,
        customer_updates: customerUpdates || null,
        state: state.stage
      };
    }

    /* ------------------------------------------------------------- states */
    var handlers = {

      idle: function (text) {
        var intent = detectIntent(text, lang);
        var details = extractDetails(text);
        if (intent === "booking" || (details.party_size && (details.date || details.time))) {
          state.stage = "booking_collect";
          state.booking = {};
          if (details.party_size) state.booking.party_size = details.party_size;
          if (details.date) state.booking.date = details.date;
          if (details.time) state.booking.time = details.time;
          var missing = missingFields(state.booking);
          if (!missing.length) return checkAndContinue(text, null);
          return turn(T[lang][missing[0] === "party_size" ? "ask_party_size" : missing[0] === "date" ? "ask_date" : "ask_time"]);
        }
        if (intent === "modify") { state.stage = "modify_find"; return turn(T[lang].modify_ask_reference); }
        if (intent === "cancel") { state.stage = "cancel_find"; return turn(T[lang].cancel_ask_reference); }
        if (intent === "hours") return answerHours();
        if (intent === "policy") return answerPolicy();
        if (intent === "availability" && details.party_size && details.date) {
          state.stage = "booking_collect";
          state.booking = { party_size: details.party_size, date: details.date, time: details.time };
          return checkAndContinue(text, null);
        }
        if (intent === "availability") {
          state.stage = "booking_collect";
          state.booking = {};
          return turn(details.party_size ? T[lang].ask_date : T[lang].ask_party_size);
        }
        if (intent === "goodbye") { state.stage = "idle"; return turn(T[lang].goodbye); }
        if (/^(hi|hello|hey|سلام|درود)\b/i.test(text.trim())) return turn(fill(T[lang].greeting, sessionLabels));
        return turn(fill(T[lang].fallback, session));
      },

      booking_collect: function (text) {
        var intent = detectIntent(text, lang);
        if (intent === "cancel" || intent === "modify") { state.stage = "idle"; return handlers.idle(text); }
        var details = extractDetails(text);
        var booking = state.booking;

        if (!booking.name) {
          var name = details.name || parseName(text);
          if (name) {
            booking.name = name;
            if (details.contact && details.contact.phone) booking.phone = details.contact.phone;
            if (details.contact && details.contact.email) booking.email = details.contact.email;
            if (booking.phone || booking.email) return presentSummary();
            return turn(T[lang].ask_contact);
          }
          if (isDenied(text, lang) || isConfirmed(text, lang)) return turn(T[lang].ask_name_retry);
          return turn(T[lang].ask_name_retry);
        }
        if (!booking.phone && !booking.email) {
          var contact = details.contact && (details.contact.phone || details.contact.email)
            ? details.contact : parseContact(text);
          if (contact.phone || contact.email) {
            if (contact.phone) booking.phone = contact.phone;
            if (contact.email) booking.email = contact.email;
            return presentSummary();
          }
          return turn(T[lang].ask_contact_retry);
        }
        return checkAndContinue(text, details);
      },

      booking_alternatives: function (text) {
        if (isDenied(text, lang) && !parseTime(text)) { state.stage = "idle"; return turn(T[lang].cancelled_flow); }
        var wall = parseTime(text);
        if (!wall) {
          var day = parseDate(text);
          if (day) state.booking.date = day;
          return turn(T[lang].ask_time);
        }
        state.booking.time = wall;
        return checkAndContinue(text, { time: wall });
      },

      booking_confirm: function (text) {
        var booking = state.booking;
        if (isDenied(text, lang)) { state.stage = "booking_collect"; return turn(T[lang].confirm_denied); }
        if (!isConfirmed(text, lang)) {
          var wall = parseTime(text);
          if (wall) booking.time = wall;
          var party = parsePartySize(text);
          if (party) booking.party_size = party;
          return presentSummary();
        }
        return confirmBooking();
      },

      modify_find: function (text) {
        var reference = (text.toUpperCase().match(/VX[-\s]?([2-9A-Z]{6})/) || [null, null])[1];
        if (!reference) return turn(T[lang].modify_ask_reference_retry);
        var fullRef = "VX-" + reference;
        var event = tool("get_reservation", { reference: fullRef }, function () {
          return window.XBDemo.getReservation(fullRef);
        });
        if (!event.ok) return turn(fill(T[lang].reference_not_found, { reference: fullRef }), [event]);
        var reservation = event.result;
        if (reservation.status === "cancelled") {
          return turn(fill(T[lang].already_cancelled, { reference: fullRef }), [event]);
        }
        state.modifying = { reference: fullRef, reservation: reservation, changes: {} };
        state.stage = "modify_collect";
        return turn(fill(T[lang].modify_found, {
          reference: fullRef, date: fmtDate(reservation.reserved_at.slice(0, 10), lang),
          time: fmtTime(reservation.reserved_at.slice(11, 16), lang),
          party: lang === "fa" ? faDigits(reservation.party_size) : reservation.party_size
        }), [event]);
      },

      modify_collect: function (text) {
        var details = extractDetails(text);
        var changes = state.modifying.changes;
        var got = false;
        if (details.time) { changes.time = details.time; got = true; }
        if (details.party_size) { changes.party_size = details.party_size; got = true; }
        if (details.date) { changes.date = details.date; got = true; }
        if (!got) return turn(T[lang].modify_what_retry);
        state.stage = "modify_confirm";
        var reservation = state.modifying.reservation;
        var newTime = changes.time || reservation.reserved_at.slice(11, 16);
        var newParty = changes.party_size || reservation.party_size;
        var newDate = changes.date || reservation.reserved_at.slice(0, 10);
        return turn(fill(T[lang].modify_confirm_summary, {
          reference: state.modifying.reference, date: fmtDate(newDate, lang),
          time: fmtTime(newTime, lang),
          party: lang === "fa" ? faDigits(newParty) : newParty
        }));
      },

      modify_confirm: function (text) {
        if (isDenied(text, lang)) { state.stage = "modify_collect"; return turn(T[lang].confirm_denied); }
        if (!isConfirmed(text, lang)) return handlers.modify_collect(text);
        var changes = state.modifying.changes;
        var reservation = state.modifying.reservation;
        var payload = { confirmed: true };
        if (changes.party_size) payload.party_size = changes.party_size;
        if (changes.date || changes.time) {
          payload.reserved_at = (changes.date || reservation.reserved_at.slice(0, 10)) + "T" +
            (changes.time || reservation.reserved_at.slice(11, 16)) + ":00";
        }
        var event = tool("update_reservation", payload, function () {
          return window.XBDemo.updateReservation(state.modifying.reference, payload);
        });
        state.stage = "idle";
        if (!event.ok) {
          return turn(event.result.code === "slot_unavailable" ? T[lang].modify_conflict : T[lang].modify_failed, [event]);
        }
        return turn(fill(T[lang].modify_confirmed, {
          reference: event.result.reference, date: fmtDate(event.result.reserved_at.slice(0, 10), lang),
          time: fmtTime(event.result.reserved_at.slice(11, 16), lang)
        }), [event], { reference: event.result.reference, status: event.result.status, action: "updated" }, "booking_modified");
      },

      cancel_find: function (text) {
        var reference = (text.toUpperCase().match(/VX[-\s]?([2-9A-Z]{6})/) || [null, null])[1];
        if (!reference) return turn(T[lang].cancel_ask_reference_retry);
        var fullRef = "VX-" + reference;
        var event = tool("get_reservation", { reference: fullRef }, function () {
          return window.XBDemo.getReservation(fullRef);
        });
        if (!event.ok) return turn(fill(T[lang].reference_not_found, { reference: fullRef }), [event]);
        var reservation = event.result;
        if (reservation.status === "cancelled") {
          return turn(fill(T[lang].already_cancelled, { reference: fullRef }), [event]);
        }
        state.cancelling = { reference: fullRef, reservation: reservation };
        state.stage = "cancel_confirm";
        return turn(fill(T[lang].cancel_confirm_summary, {
          reference: fullRef, date: fmtDate(reservation.reserved_at.slice(0, 10), lang),
          time: fmtTime(reservation.reserved_at.slice(11, 16), lang),
          party: lang === "fa" ? faDigits(reservation.party_size) : reservation.party_size
        }), [event]);
      },

      cancel_confirm: function (text) {
        var cancelling = state.cancelling;
        if (isDenied(text, lang)) { state.stage = "idle"; return turn(T[lang].cancel_kept); }
        if (!isConfirmed(text, lang)) {
          var r = cancelling.reservation;
          return turn(fill(T[lang].cancel_confirm_summary, {
            reference: cancelling.reference, date: fmtDate(r.reserved_at.slice(0, 10), lang),
            time: fmtTime(r.reserved_at.slice(11, 16), lang),
            party: lang === "fa" ? faDigits(r.party_size) : r.party_size
          }));
        }
        var event = tool("cancel_reservation", { reference: cancelling.reference, confirmed: true }, function () {
          return window.XBDemo.cancelReservation(cancelling.reference, "cancelled via AI assistant");
        });
        state.stage = "idle";
        if (!event.ok) return turn(T[lang].cancel_failed, [event]);
        return turn(fill(T[lang].cancel_confirmed, { reference: event.result.reference }), [event],
          { reference: event.result.reference, status: "cancelled", action: "cancelled" }, "booking_cancelled");
      }
    };

    function route(text) {
      // Language mirroring: re-detect per turn, like the backend orchestrator.
      var detected = detectLanguage(text);
      if (detected !== lang && /[\u0600-\u06FFA-Za-z]/.test(text)) {
        lang = detected;
      }
      var handler = handlers[state.stage] || handlers.idle;
      return handler(text);
    }

    var sessionLabels = { business: session.business_name || "VoxBooking", assistant: session.assistant_name || "Nova" };

    return {
      language: function () { return lang; },
      greeting: function () {
        return turn(fill(T[lang].greeting, sessionLabels));
      },
      handle: function (text) { return route(text); },
      state: function () { return state.stage; }
    };
  }

  window.XBDemoBrain = { create: create };
})();
