/* =============================================================================
   VoxBooking AI — shared UI kit (assets/js/ui.js)
   Injects the sidebar/topbar chrome, applies the EN/FA i18n layer with RTL,
   and provides toasts, modals, badges and formatting helpers.
============================================================================= */
(function () {
  "use strict";

  var XB = window.XB;

  /* ============================================================== i18n === */
  var I18N = {
    en: {
      "nav.group.main": "Main",
      "nav.group.operations": "Operations",
      "nav.group.intelligence": "Intelligence",
      "nav.dashboard": "Dashboard",
      "nav.assistant": "Assistant Studio",
      "nav.reservations": "Reservations",
      "nav.customers": "Customers CRM",
      "nav.support": "Support Tickets",
      "nav.analytics": "Analytics",
      "nav.settings": "Settings",
      "nav.landing": "Home",
      "brand.tagline": "Voice AI Platform",
      "mode.demo": "Demo Mode — local data",
      "mode.api": "Live API",
      "common.language": "Language",
      "common.save": "Save",
      "common.cancel": "Cancel",
      "common.close": "Close",
      "common.create": "Create",
      "common.edit": "Edit",
      "common.delete": "Delete",
      "common.search": "Search",
      "common.loading": "Loading…",
      "common.demo": "Demo",
      "common.all": "All",
      "common.reset": "Reset demo data",
      "common.confirm": "Confirm",
      "common.back": "Back",
      "common.today": "Today",
      "common.guests": "guests",
      "status.pending": "Pending",
      "status.confirmed": "Confirmed",
      "status.seated": "Seated",
      "status.completed": "Completed",
      "status.cancelled": "Cancelled",
      "status.no_show": "No-show",
      "dash.title": "Dashboard",
      "dash.sub": "Live overview of bookings and voice activity",
      "dash.total": "Total Reservations",
      "dash.today": "Today's Reservations",
      "dash.pending": "Pending Reservations",
      "dash.completed": "Completed Reservations",
      "dash.cancel_rate": "Cancellation Rate",
      "dash.trends": "Booking Trends",
      "dash.distribution": "Reservation Status",
      "dash.activity": "Recent Activity",
      "dash.upcoming": "Upcoming Reservations",
      "dash.conversations": "Recent Conversations",
      "dash.trends_hint": "Last 14 days",
      "res.title": "Reservations",
      "res.sub": "Manage every booking in one place",
      "res.new": "New Reservation",
      "res.search_placeholder": "Search reference, name or phone…",
      "res.filter_status": "Status",
      "res.filter_date": "Date",
      "res.edit_title": "Edit Reservation",
      "res.new_title": "New Reservation",
      "res.details": "Reservation Details",
      "res.history": "Booking History",
      "res.cancel_confirm": "Cancel this reservation?",
      "res.cancel_reason": "Cancellation reason (optional)",
      "res.created": "Reservation created",
      "res.updated": "Reservation updated",
      "res.cancelled": "Reservation cancelled",
      "res.none": "No reservations match these filters",
      "res.col.ref": "Reference",
      "res.col.customer": "Customer",
      "res.col.party": "Party",
      "res.col.when": "Date & Time",
      "res.col.status": "Status",
      "res.col.actions": "Actions",
      "cust.title": "Customers CRM",
      "cust.sub": "Profiles, history and conversations",
      "cust.new": "New Customer",
      "cust.search_placeholder": "Search name, phone or email…",
      "cust.profile": "Customer Profile",
      "cust.reservations": "Reservation History",
      "cust.notes": "Notes",
      "cust.conversations": "Conversations",
      "cust.add_note": "Add a note…",
      "cust.add_note_btn": "Add note",
      "cust.vip": "VIP",
      "cust.none": "No customers match your search",
      "cust.created": "Customer created",
      "cust.updated": "Customer updated",
      "cust.col.name": "Name",
      "cust.col.contact": "Contact",
      "cust.col.lang": "Language",
      "cust.col.bookings": "Bookings",
      "cust.col.created": "Created",
      "an.title": "Conversation Analytics",
      "an.sub": "How the AI assistant performs",
      "an.total_conv": "AI Conversations",
      "an.avg_duration": "Avg. Duration",
      "an.conversion": "Booking Conversion",
      "an.avg_response": "Avg. Response Time",
      "an.volume": "Conversation Volume",
      "an.languages": "Language Distribution",
      "an.requests": "Most Common Requests",
      "an.outcomes": "Conversation Outcomes",
      "an.unsuccessful": "Unsuccessful",
      "set.title": "Settings",
      "set.sub": "Business profile, policies and integrations",
      "set.business": "Business Profile",
      "set.hours": "Opening Hours",
      "set.policies": "Reservation Policies",
      "set.assistant": "AI Assistant",
      "set.integrations": "Integration Status",
      "set.connection": "Backend Connection",
      "set.mode": "Data mode",
      "set.mode.demo": "Demo (browser-local)",
      "set.mode.api": "Live API (backend)",
      "set.api_url": "API base URL",
      "set.test": "Test connection",
      "set.api_ok": "Connected to backend",
      "set.api_fail": "Connection failed",
      "set.saved": "Settings saved",
      "set.reset_confirm": "Reset all demo data to its initial state?",
      "set.reset_done": "Demo data has been reset",
      "set.closed": "Closed",
      "set.min_party": "Min party size",
      "set.max_party": "Max party size",
      "set.notice": "Minimum notice (minutes)",
      "set.days_ahead": "Book up to (days ahead)",
      "set.capacity": "Capacity per slot",
      "set.interval": "Slot interval (minutes)",
      "set.duration": "Default duration (minutes)",
      "set.cancel_cutoff": "Cancellation cutoff (hours)",
      "set.assistant_name": "Assistant name",
      "set.persona": "Assistant persona (optional)",
      "studio.title": "AI Voice Assistant",
      "studio.sub": "Talk to your booking assistant in English or Persian",
      "studio.start": "Start Conversation",
      "studio.end": "End Conversation",
      "studio.mute": "Mute",
      "studio.unmute": "Unmute",
      "studio.tap_to_talk": "Tap to talk",
      "studio.listening": "Listening…",
      "studio.speaking": "Speaking…",
      "studio.processing": "Processing…",
      "studio.idle": "Idle — start a conversation",
      "studio.placeholder": "Type a message… (e.g. \"book a table for 2 tomorrow at 8 pm\")",
      "studio.send": "Send",
      "studio.tools": "Tool Activity",
      "studio.tools_empty": "Tool calls appear here during the conversation",
      "studio.history": "Session Info",
      "studio.demo_note": "Demo Voice Mode — bookings are real demo data in your browser. Connect the backend for live voice.",
      "studio.mic_denied": "Microphone access was denied. You can still type your messages.",
      "studio.mic_unsupported": "Speech recognition is not supported in this browser — use the text input.",
      "studio.ended": "Conversation ended",
      "lang.fa": "فارسی",
      "lang.en": "English"
    },
    fa: {
      "nav.group.main": "اصلی",
      "nav.group.operations": "عملیات",
      "nav.group.intelligence": "هوش مصنوعی",
      "nav.dashboard": "داشبورد",
      "nav.assistant": "استودیوی دستیار",
      "nav.reservations": "رزروها",
      "nav.customers": "مدیریت مشتریان",
      "nav.support": "تیکت‌های پشتیبانی",
      "nav.analytics": "تحلیل مکالمات",
      "nav.settings": "تنظیمات",
      "nav.landing": "خانه",
      "brand.tagline": "پلتفرم هوش صوتی",
      "mode.demo": "حالت نمایشی — داده محلی",
      "mode.api": "اتصال زنده",
      "common.language": "زبان",
      "common.save": "ذخیره",
      "common.cancel": "انصراف",
      "common.close": "بستن",
      "common.create": "ایجاد",
      "common.edit": "ویرایش",
      "common.delete": "حذف",
      "common.search": "جستجو",
      "common.loading": "در حال بارگذاری…",
      "common.demo": "نمایشی",
      "common.all": "همه",
      "common.reset": "بازنشانی داده نمایشی",
      "common.confirm": "تأیید",
      "common.back": "بازگشت",
      "common.today": "امروز",
      "common.guests": "نفر",
      "status.pending": "در انتظار",
      "status.confirmed": "تأیید شده",
      "status.seated": "نشانده شده",
      "status.completed": "انجام شده",
      "status.cancelled": "لغو شده",
      "status.no_show": "غایب",
      "dash.title": "داشبورد",
      "dash.sub": "نمای کلی رزروها و فعالیت صوتی",
      "dash.total": "کل رزروها",
      "dash.today": "رزروهای امروز",
      "dash.pending": "در انتظار تأیید",
      "dash.completed": "رزروهای انجام‌شده",
      "dash.cancel_rate": "نرخ لغو",
      "dash.trends": "روند رزرو",
      "dash.distribution": "وضعیت رزروها",
      "dash.activity": "فعالیت اخیر",
      "dash.upcoming": "رزروهای پیش‌رو",
      "dash.conversations": "مکالمات اخیر",
      "dash.trends_hint": "۱۴ روز اخیر",
      "res.title": "رزروها",
      "res.sub": "مدیریت همه رزروها در یک‌جا",
      "res.new": "رزرو جدید",
      "res.search_placeholder": "جستجوی کد، نام یا شماره…",
      "res.filter_status": "وضعیت",
      "res.filter_date": "تاریخ",
      "res.edit_title": "ویرایش رزرو",
      "res.new_title": "رزرو جدید",
      "res.details": "جزئیات رزرو",
      "res.history": "تاریخچه رزرو",
      "res.cancel_confirm": "این رزرو لغو شود؟",
      "res.cancel_reason": "دلیل لغو (اختیاری)",
      "res.created": "رزرو ایجاد شد",
      "res.updated": "رزرو به‌روزرسانی شد",
      "res.cancelled": "رزرو لغو شد",
      "res.none": "رزروی با این فیلترها یافت نشد",
      "res.col.ref": "کد رزرو",
      "res.col.customer": "مشتری",
      "res.col.party": "نفرات",
      "res.col.when": "تاریخ و ساعت",
      "res.col.status": "وضعیت",
      "res.col.actions": "عملیات",
      "cust.title": "مدیریت مشتریان",
      "cust.sub": "پروفایل، تاریخچه و مکالمات",
      "cust.new": "مشتری جدید",
      "cust.search_placeholder": "جستجوی نام، شماره یا ایمیل…",
      "cust.profile": "پروفایل مشتری",
      "cust.reservations": "تاریخچه رزرو",
      "cust.notes": "یادداشت‌ها",
      "cust.conversations": "مکالمات",
      "cust.add_note": "یادداشت جدید…",
      "cust.add_note_btn": "افزودن",
      "cust.vip": "ویژه",
      "cust.none": "مشتری‌ای یافت نشد",
      "cust.created": "مشتری ایجاد شد",
      "cust.updated": "مشتری به‌روزرسانی شد",
      "cust.col.name": "نام",
      "cust.col.contact": "تماس",
      "cust.col.lang": "زبان",
      "cust.col.bookings": "رزروها",
      "cust.col.created": "ایجاد",
      "an.title": "تحلیل مکالمات",
      "an.sub": "عملکرد دستیار هوش مصنوعی",
      "an.total_conv": "مکالمات هوش مصنوعی",
      "an.avg_duration": "میانگین مدت",
      "an.conversion": "نرخ تبدیل به رزرو",
      "an.avg_response": "میانگین زمان پاسخ",
      "an.volume": "حجم مکالمات",
      "an.languages": "توزیع زبان",
      "an.requests": "درخواست‌های پرتکرار",
      "an.outcomes": "نتیجه مکالمات",
      "an.unsuccessful": "ناموفق",
      "set.title": "تنظیمات",
      "set.sub": "پروفایل کسب‌وکار، قوانین و یکپارچه‌سازی‌ها",
      "set.business": "پروفایل کسب‌وکار",
      "set.hours": "ساعات کاری",
      "set.policies": "قوانین رزرو",
      "set.assistant": "دستیار هوش مصنوعی",
      "set.integrations": "وضعیت یکپارچه‌سازی",
      "set.connection": "اتصال به سرور",
      "set.mode": "حالت داده",
      "set.mode.demo": "نمایشی (داخل مرورگر)",
      "set.mode.api": "اتصال زنده (سرور)",
      "set.api_url": "آدرس پایه API",
      "set.test": "تست اتصال",
      "set.api_ok": "اتصال به سرور برقرار است",
      "set.api_fail": "اتصال ناموفق بود",
      "set.saved": "تنظیمات ذخیره شد",
      "set.reset_confirm": "همه داده‌های نمایشی به حالت اولیه بازگردانده شود؟",
      "set.reset_done": "داده‌های نمایشی بازنشانی شد",
      "set.closed": "تعطیل",
      "set.min_party": "حداقل نفرات",
      "set.max_party": "حداکثر نفرات",
      "set.notice": "حداقل فاصله تا رزرو (دقیقه)",
      "set.days_ahead": "سقف رزرو (روز)",
      "set.capacity": "ظرفیت هر بازه",
      "set.interval": "فاصله بازه‌ها (دقیقه)",
      "set.duration": "مدت پیش‌فرض (دقیقه)",
      "set.cancel_cutoff": "مهلت لغو رایگان (ساعت)",
      "set.assistant_name": "نام دستیار",
      "set.persona": "شخصیت دستیار (اختیاری)",
      "studio.title": "دستیار صوتی هوشمند",
      "studio.sub": "به زبان انگلیسی یا فارسی با دستیار رزرو گفتگو کنید",
      "studio.start": "شروع گفتگو",
      "studio.end": "پایان گفتگو",
      "studio.mute": "بی‌صدا",
      "studio.unmute": "فعال",
      "studio.tap_to_talk": "برای صحبت لمس کنید",
      "studio.listening": "در حال شنیدن…",
      "studio.speaking": "در حال صحبت…",
      "studio.processing": "در حال پردازش…",
      "studio.idle": "آماده — گفتگو را شروع کنید",
      "studio.placeholder": "پیام بنویسید… (مثلاً «برای فردا ساعت ۸ یک میز برای ۲ نفر رزرو کن»)",
      "studio.send": "ارسال",
      "studio.tools": "فعالیت ابزارها",
      "studio.tools_empty": "فراخوانی ابزارها در طول گفتگو اینجا نمایش داده می‌شود",
      "studio.history": "اطلاعات نشست",
      "studio.demo_note": "حالت نمایشی صوتی — رزروها در مرورگر شما ذخیره می‌شوند. برای صدای زنده، سرور را متصل کنید.",
      "studio.mic_denied": "دسترسی به میکروفون رد شد. می‌توانید پیام‌ها را تایپ کنید.",
      "studio.mic_unsupported": "این مرورگر از تشخیص گفتار پشتیبانی نمی‌کند — از ورودی متنی استفاده کنید.",
      "studio.ended": "گفتگو پایان یافت",
      "lang.fa": "فارسی",
      "lang.en": "English"
    }
  };

  XB.t = function (key) {
    var table = I18N[XB.lang] || I18N.en;
    return table[key] || I18N.en[key] || key;
  };

  XB.setLang = function (lang) {
    XB.lang = lang === "fa" ? "fa" : "en";
    localStorage.setItem("voxbooking_lang", XB.lang);
    applyLanguage();
    if (XB.charts) XB.charts.refreshAll();
    document.dispatchEvent(new CustomEvent("xb:lang", { detail: { lang: XB.lang } }));
  };

  function applyLanguage() {
    var fa = XB.lang === "fa";
    document.body.classList.toggle("lang-fa", fa);
    document.body.setAttribute("dir", fa ? "rtl" : "ltr");
    document.documentElement.setAttribute("lang", XB.lang);
    document.querySelectorAll("[data-i18n]").forEach(function (el) {
      el.textContent = XB.t(el.getAttribute("data-i18n"));
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach(function (el) {
      el.setAttribute("placeholder", XB.t(el.getAttribute("data-i18n-placeholder")));
    });
    var button = document.getElementById("lang-toggle");
    if (button) button.textContent = fa ? "EN" : "فا";
  }

  /* ========================================================= formatters == */
  var FA_DIGITS = ["۰", "۱", "۲", "۳", "۴", "۵", "۶", "۷", "۸", "۹"];

  XB.faDigits = function (text) {
    return String(text).replace(/[0-9]/g, function (d) { return FA_DIGITS[+d]; });
  };

  XB.num = function (value) {
    if (value === null || value === undefined) return "—";
    return XB.lang === "fa" ? XB.faDigits(value) : String(value);
  };

  var MONTH_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var MONTH_FA = ["ژانویه", "فوریه", "مارس", "آپریل", "مه", "ژوئن", "ژوئیه", "اوت", "سپتامبر", "اکتبر", "نوامبر", "دسامبر"];
  var DAY_EN = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  var DAY_FA = ["یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه"];

  XB.formatDate = function (iso) {
    if (!iso) return "—";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return iso;
    return XB.lang === "fa"
      ? XB.faDigits(d.getDate()) + " " + MONTH_FA[d.getMonth()]
      : MONTH_EN[d.getMonth()] + " " + d.getDate();
  };

  XB.formatDateFull = function (iso) {
    if (!iso) return "—";
    var d = new Date(iso);
    return XB.lang === "fa"
      ? DAY_FA[d.getDay()] + "، " + XB.faDigits(d.getDate()) + " " + MONTH_FA[d.getMonth()]
      : DAY_EN[d.getDay()] + ", " + MONTH_EN[d.getMonth()] + " " + d.getDate();
  };

  XB.formatTime = function (iso) {
    if (!iso) return "—";
    var d = new Date(iso);
    var hh = pad(d.getHours()), mm = pad(d.getMinutes());
    return XB.lang === "fa" ? XB.faDigits(hh + ":" + mm) : hh + ":" + mm;
  };

  XB.formatDateTime = function (iso) {
    if (!iso) return "—";
    return XB.formatDate(iso) + " · " + XB.formatTime(iso);
  };

  function pad(n) { return n < 10 ? "0" + n : String(n); }

  XB.formatDuration = function (seconds) {
    if (!seconds && seconds !== 0) return "—";
    var m = Math.floor(seconds / 60), s = Math.round(seconds % 60);
    var text = m + "m " + s + "s";
    return XB.lang === "fa" ? XB.faDigits(m) + " دقیقه و " + XB.faDigits(s) + " ثانیه" : text;
  };

  XB.statusBadge = function (status) {
    var label = XB.t("status." + status);
    return '<span class="badge badge-' + status + '">' + label + "</span>";
  };

  XB.relative = function (iso) {
    if (!iso) return "—";
    var diff = (Date.now() - new Date(iso).getTime()) / 1000;
    if (diff < 60) return XB.lang === "fa" ? "همین حالا" : "just now";
    if (diff < 3600) {
      var mins = Math.floor(diff / 60);
      return XB.lang === "fa" ? XB.faDigits(mins) + " دقیقه پیش" : mins + "m ago";
    }
    if (diff < 86400) {
      var hours = Math.floor(diff / 3600);
      return XB.lang === "fa" ? XB.faDigits(hours) + " ساعت پیش" : hours + "h ago";
    }
    var days = Math.floor(diff / 86400);
    return XB.lang === "fa" ? XB.faDigits(days) + " روز پیش" : days + "d ago";
  };

  /* ============================================================== toasts = */
  XB.toast = function (message, type, icon) {
    var stack = document.querySelector(".toast-stack");
    if (!stack) {
      stack = document.createElement("div");
      stack.className = "toast-stack";
      document.body.appendChild(stack);
    }
    var toast = document.createElement("div");
    toast.className = "toast toast-" + (type || "info");
    var iconName = icon || (type === "success" ? "check-circle-2" : type === "error" ? "alert-triangle" : "info");
    toast.innerHTML = '<i data-lucide="' + iconName + '"></i><span></span>';
    toast.querySelector("span").textContent = message;
    stack.appendChild(toast);
    if (window.lucide) window.lucide.createIcons();
    setTimeout(function () {
      toast.style.opacity = "0";
      toast.style.transition = "opacity 0.3s ease";
      setTimeout(function () { toast.remove(); }, 320);
    }, 4200);
  };

  /* ============================================================== modals = */
  XB.modal = {
    open: function (html, options) {
      options = options || {};
      var backdrop = document.createElement("div");
      backdrop.className = "modal-backdrop";
      backdrop.innerHTML = '<div class="modal" role="dialog" aria-modal="true">' + html + "</div>";
      document.body.appendChild(backdrop);
      requestAnimationFrame(function () { backdrop.classList.add("open"); });
      function close() {
        backdrop.classList.remove("open");
        setTimeout(function () { backdrop.remove(); }, 220);
        document.removeEventListener("keydown", onKey);
        if (options.onClose) options.onClose();
      }
      function onKey(event) { if (event.key === "Escape") close(); }
      backdrop.addEventListener("click", function (event) {
        if (event.target === backdrop && !options.static) close();
      });
      backdrop.querySelectorAll("[data-close]").forEach(function (el) {
        el.addEventListener("click", close);
      });
      document.addEventListener("keydown", onKey);
      if (window.lucide) window.lucide.createIcons();
      backdrop.close = close;
      return backdrop;
    }
  };

  XB.esc = function (value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  };

  /* ============================================================== chrome = */
  var NAV_ITEMS = [
    { group: "nav.group.main", href: "dashboard.html", icon: "layout-dashboard", key: "nav.dashboard", page: "dashboard" },
    { group: "nav.group.intelligence", href: "assistant.html", icon: "audio-lines", key: "nav.assistant", page: "assistant" },
    { group: "nav.group.operations", href: "reservations.html", icon: "calendar-check", key: "nav.reservations", page: "reservations" },
    { group: "nav.group.operations", href: "customers.html", icon: "users", key: "nav.customers", page: "customers" },
    { group: "nav.group.operations", href: "support.html", icon: "life-buoy", key: "nav.support", page: "support" },
    { group: "nav.group.intelligence", href: "analytics.html", icon: "chart-column", key: "nav.analytics", page: "analytics" },
    { group: "nav.group.operations", href: "settings.html", icon: "settings", key: "nav.settings", page: "settings" }
  ];

  function pageName() {
    return document.body.getAttribute("data-page") || "";
  }

  function buildChrome() {
    var page = pageName();
    var shell = document.querySelector(".app-shell");
    if (!shell) return;

    var current = NAV_ITEMS.filter(function (item) { return item.page === page; })[0] || NAV_ITEMS[0];

    var sidebar = document.createElement("aside");
    sidebar.className = "sidebar";
    sidebar.id = "sidebar";
    var groups = {};
    NAV_ITEMS.forEach(function (item) {
      (groups[item.group] = groups[item.group] || []).push(item);
    });
    var navHtml = Object.keys(groups).map(function (group) {
      return '<div class="nav-section-title">' + XB.t(group) + "</div>" +
        groups[group].map(function (item) {
          var active = item.page === page ? " active" : "";
          return '<a class="nav-link' + active + '" href="' + XB.base(item.href) + '">' +
            '<i data-lucide="' + item.icon + '"></i><span data-i18n="' + item.key + '">' +
            XB.t(item.key) + "</span></a>";
        }).join("");
    }).join("");

    sidebar.innerHTML =
      '<div class="sidebar-brand">' +
        '<div class="brand-mark">VX</div>' +
        '<div><div class="brand-name">VoxBooking <em>AI</em></div>' +
        '<div class="brand-sub" data-i18n="brand.tagline">' + XB.t("brand.tagline") + "</div></div>" +
      "</div>" + navHtml +
      '<div class="nav-footer">' +
        '<div class="mode-pill"><span class="mode-dot" id="mode-dot"></span><span id="mode-label"></span></div>' +
        '<a class="nav-link" href="' + XB.base("index.html") + '" style="margin-top:8px">' +
          '<i data-lucide="globe"></i><span data-i18n="nav.landing">' + XB.t("nav.landing") + "</span></a>" +
      "</div>";

    var backdrop = document.createElement("div");
    backdrop.className = "nav-backdrop";
    backdrop.id = "nav-backdrop";

    var main = document.createElement("div");
    main.className = "main-area";
    main.innerHTML =
      '<header class="topbar">' +
        '<button class="icon-btn sidebar-toggle" id="sidebar-toggle" aria-label="Toggle navigation">' +
          '<i data-lucide="menu"></i></button>' +
        "<div><div class='topbar-title'>" + XB.t(current.key) + "</div>" +
        "<div class='topbar-sub'>" + (current.sub ? XB.t(current.sub) : "") + "</div></div>" +
        '<div class="topbar-actions">' +
          '<button class="icon-btn" id="lang-toggle" title="Language">' + (XB.lang === "fa" ? "EN" : "فا") + "</button>" +
        "</div>" +
      "</header>" +
      '<main class="content" id="content"></main>';

    // Move the page's existing content into main.
    var existing = document.querySelector("#page-content");
    if (existing) {
      main.querySelector("#content").appendChild(existing);
      existing.classList.remove("hidden");
    }

    shell.innerHTML = "";
    shell.appendChild(sidebar);
    shell.appendChild(backdrop);
    shell.appendChild(main);

    // Mode indicator.
    var modeLabel = main.querySelector("#mode-label");
    var modeDot = main.querySelector("#mode-dot");
    function refreshMode() {
      var demo = XB.api.mode() === "demo";
      if (modeLabel) modeLabel.textContent = demo ? XB.t("mode.demo") : XB.t("mode.api");
      if (modeDot) modeDot.classList.toggle("live", !demo);
    }
    refreshMode();
    document.addEventListener("xb:mode", refreshMode);

    // Language toggle.
    var langButton = main.querySelector("#lang-toggle");
    langButton.addEventListener("click", function () {
      XB.setLang(XB.lang === "fa" ? "en" : "fa");
    });

    // Mobile nav.
    var toggle = main.querySelector("#sidebar-toggle");
    toggle.addEventListener("click", function () {
      sidebar.classList.toggle("open");
      backdrop.classList.toggle("show");
    });
    backdrop.addEventListener("click", function () {
      sidebar.classList.remove("open");
      backdrop.classList.remove("show");
    });

    applyLanguage();
    if (window.lucide) window.lucide.createIcons();
  }

  /* =========================================================== helpers === */
  XB.skeletonRows = function (container, rows) {
    var html = "";
    for (var i = 0; i < (rows || 4); i++) {
      html += '<div class="skeleton skeleton-line" style="width:' + (55 + Math.random() * 40) + '%"></div>';
    }
    if (container) container.innerHTML = html;
    return html;
  };

  XB.emptyState = function (icon, title, body) {
    return '<div class="empty-state"><i data-lucide="' + icon + '"></i>' +
      "<h4>" + title + "</h4><p>" + body + "</p></div>";
  };

  XB.errorState = function (message) {
    return '<div class="error-state"><i data-lucide="alert-triangle"></i><span>' +
      XB.esc(message) + "</span></div>";
  };

  /* ============================================================= boot ==== */
  document.addEventListener("DOMContentLoaded", function () {
    buildChrome();
  });
})();
