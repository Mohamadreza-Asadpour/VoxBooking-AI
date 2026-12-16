/* =============================================================================
   VoxBooking AI — Floating customer-support chatbot widget (chatbot/widget.js)
   Real conversations against the FastAPI backend (mode "api") or the browser
   demo brain (mode "demo" — GitHub Pages). Registration (first/last name,
   mobile, email) is required before chatting. No secrets ever touch this file;
   the chat session id acts as the per-tab bearer credential (sessionStorage).
   Usage on any public page:
     <link rel="stylesheet" href="assets/css/chatbot.css">
     <script src="assets/js/api/client.js"></script>
     <script src="assets/js/voice/demo-brain.js"></script>   (demo mode only)
     <script src="assets/js/chatbot/widget.js"></script>
============================================================================= */
(function () {
  "use strict";

  var XB = window.XB;
  var STR = {
    en: {
      title: "Customer Support",
      subtitleOnline: "Online — we reply instantly",
      subtitleOffline: "Offline mode — limited help, still useful",
      subtitleError: "Connection problem",
      welcome: "Hi! How can I help you today?",
      regTitle: "May I know who you are?",
      regSub: "One-time registration so we can follow up on your requests.",
      firstName: "First name",
      lastName: "Last name",
      mobile: "Mobile number",
      email: "Email address",
      startChat: "Start chat",
      errRequired: "This field is required.",
      errEmail: "Please enter a valid email address.",
      errPhone: "Please enter a valid mobile number.",
      errServer: "Sorry — the service is unreachable right now. Please try again in a moment.",
      placeholder: "Type your message…",
      send: "Send",
      inputLabel: "Chat message",
      close: "Close chat",
      open: "Open customer support chat",
      minimize: "Minimize",
      badge: { online: "AI", backup: "Backup AI", offline: "Offline" }
    },
    fa: {
      title: "پشتیبانی مشتریان",
      subtitleOnline: "آنلاین — پاسخ فوری",
      subtitleOffline: "حالت آفلاین — پاسخ محدود",
      subtitleError: "مشکل اتصال",
      welcome: "سلام! چطور می‌تونم کمکتون کنم؟",
      regTitle: "لطفاً خودتان را معرفی کنید",
      regSub: "ثبت یک‌باره تا بتوانیم درخواست‌هایتان را پیگیری کنیم.",
      firstName: "نام",
      lastName: "نام خانوادگی",
      mobile: "شماره موبایل",
      email: "رایانامه",
      startChat: "شروع گفت‌وگو",
      errRequired: "این فیلد لازم است.",
      errEmail: "لطفاً یک رایانامه معتبر وارد کنید.",
      errPhone: "لطفاً شماره موبایل معتبری وارد کنید.",
      errServer: "متأسفانه سرویس در دسترس نیست. لطفاً چند لحظه بعد دوباره تلاش کنید.",
      placeholder: "پیام خود را بنویسید…",
      send: "ارسال",
      inputLabel: "متن پیام",
      close: "بستن گفت‌وگو",
      open: "باز کردن پشتیبانی مشتریان",
      minimize: "کوچک‌کردن",
      badge: { online: "هوش مصنوعی", backup: "هوش مصنوعی (پشتیبان)", offline: "آفلاین" }
    }
  };

  var state = {
    root: null,
    body: null,
    input: null,
    sendBtn: null,
    statusInd: null,
    subtitle: null,
    panel: null,
    open: false,
    minimized: false,
    sessionId: null,
    customerName: null,
    lang: (XB && XB.lang === "fa") ? "fa" : "en",
    config: null,
    demoBrain: null,
    demoHistory: [],
    busy: false
  };

  /* ------------------------------------------------------------ helpers */
  function t(key) { return STR[state.lang][key] || STR.en[key]; }

  function el(tag, cls, html) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (html !== undefined) node.innerHTML = html;
    return node;
  }

  function now() {
    try {
      return new Date().toLocaleTimeString(state.lang === "fa" ? "fa-IR" : "en-US",
        { hour: "2-digit", minute: "2-digit" });
    } catch (e) { return ""; }
  }

  function normalisePhone(value) {
    var mapped = String(value)
      .replace(/[۰-۹]/g, function (d) { return String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)); })
      .replace(/[٠-٩]/g, function (d) { return String("٠١٢٣٤٥٦٧٨٩".indexOf(d)); });
    return mapped.trim();
  }

  function validPhone(value) {
    var digits = normalisePhone(value).replace(/[^\d+]/g, "");
    return /^\+?\d{7,15}$/.test(digits);
  }

  function validEmail(value) {
    return /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(String(value).trim());
  }

  function apiUrl(path) {
    var base = (XB.config.apiBaseUrl || "").replace(/\/$/, "");
    return base + "/api/v1" + path;
  }

  function http(method, path, body) {
    return fetch(apiUrl(path), {
      method: method,
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body)
    }).then(function (response) {
      return response.text().then(function (text) {
        var payload = null;
        try { payload = text ? JSON.parse(text) : null; } catch (e) { payload = null; }
        if (!response.ok) {
          var err = new Error((payload && payload.error && payload.error.message) || ("HTTP " + response.status));
          err.code = payload && payload.error ? payload.error.code : "http_error";
          err.status = response.status;
          throw err;
        }
        return payload;
      });
    });
  }

  /* ------------------------------------------------------------- DOM */
  var ICON_CHAT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>';
  var ICON_CLOSE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>';
  var ICON_MIN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="5" y1="12" x2="19" y2="12"/></svg>';
  var ICON_SEND = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>';

  function buildRoot() {
    state.root = el("div", "xb-chat-root");
    state.root.innerHTML =
      '<button class="xb-chat-launcher" aria-label="' + t("open") + '" aria-expanded="false">' +
      '  <span class="xb-chat-launcher-icon">' + ICON_CHAT + "</span>" +
      '  <span class="xb-chat-launcher-close">' + ICON_CLOSE + "</span>" +
      '  <span class="xb-chat-dot" aria-hidden="true"></span>' +
      "</button>" +
      '<section class="xb-chat-panel" role="dialog" aria-label="' + t("title") + '" hidden>' +
      '  <header class="xb-chat-head">' +
      '    <div class="xb-chat-head-ava">AI</div>' +
      '    <div><div class="xb-chat-head-title">' + t("title") + "</div>" +
      '      <div class="xb-chat-head-sub"><span class="xb-chat-status-ind"></span><span class="xb-chat-sub-text"></span></div></div>' +
      '    <div class="xb-chat-head-actions">' +
      '      <button type="button" class="xb-chat-min" aria-label="' + t("minimize") + '">' + ICON_MIN + "</button>" +
      '      <button type="button" class="xb-chat-close" aria-label="' + t("close") + '">' + ICON_CLOSE + "</button>" +
      "    </div>" +
      "  </header>" +
      '  <div class="xb-chat-body"></div>' +
      '  <form class="xb-chat-input-row">' +
      '    <input type="text" maxlength="2000" aria-label="' + t("inputLabel") + '" placeholder="' + t("placeholder") + '" autocomplete="off">' +
      '    <button type="submit" aria-label="' + t("send") + '">' + ICON_SEND + "</button>" +
      "  </form>" +
      "</section>";
    document.body.appendChild(state.root);

    state.panel = state.root.querySelector(".xb-chat-panel");
    state.body = state.root.querySelector(".xb-chat-body");
    state.input = state.root.querySelector(".xb-chat-input-row input");
    state.sendBtn = state.root.querySelector(".xb-chat-input-row button");
    state.statusInd = state.root.querySelector(".xb-chat-status-ind");
    state.subtitle = state.root.querySelector(".xb-chat-sub-text");
    state.dot = state.root.querySelector(".xb-chat-dot");
    state.launcher = state.root.querySelector(".xb-chat-launcher");

    state.root.querySelector(".xb-chat-launcher").addEventListener("click", toggle);
    state.root.querySelector(".xb-chat-close").addEventListener("click", toggle);
    state.root.querySelector(".xb-chat-min").addEventListener("click", function () {
      setOpen(false);
      state.minimized = true;
    });
    state.root.querySelector(".xb-chat-input-row").addEventListener("submit", onSubmit);
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && state.open) setOpen(false);
    });
    applyStatus("offline", true);
  }

  function setOpen(next) {
    state.open = next;
    state.root.classList.toggle("open", next);
    state.launcher.setAttribute("aria-expanded", String(next));
    if (next) {
      state.panel.hidden = false;
      state.minimized = false;
      ensureSession();
      setTimeout(function () { state.input.focus(); }, 240);
    }
  }

  function toggle() { setOpen(!state.open); }

  /* ------------------------------------------------------- rendering */
  function modeBadge(mode) {
    if (!mode || !t("badge")[mode]) return "";
    return '<span class="xb-chat-mode-tag ' + mode + '">' + t("badge")[mode] + "</span>";
  }

  function addMessage(kind, text, options) {
    options = options || {};
    var bubble = el("div", "xb-chat-msg " + kind);
    bubble.textContent = text;
    if (options.mode) {
      bubble.insertAdjacentHTML("afterbegin", modeBadge(options.mode) + " ");
    }
    var meta = el("span", "xb-chat-meta", now());
    bubble.appendChild(meta);
    state.body.appendChild(bubble);
    state.body.scrollTop = state.body.scrollHeight;
    return bubble;
  }

  function showTyping(next) {
    var indicator = state.body.querySelector(".xb-chat-typing");
    if (next && !indicator) {
      indicator = el("div", "xb-chat-typing show", "<i></i><i></i><i></i>");
      state.body.appendChild(indicator);
      state.body.scrollTop = state.body.scrollHeight;
    } else if (!next && indicator) {
      indicator.remove();
    }
  }

  function applyStatus(status, silent) {
    if (state.statusInd) state.statusInd.className = "xb-chat-status-ind " + (status || "offline");
    if (state.dot) state.dot.className = "xb-chat-dot " + (status === "online" ? "" : status || "offline");
    if (state.subtitle) {
      state.subtitle.textContent = status === "online" ? t("subtitleOnline")
        : status === "error" ? t("subtitleError") : t("subtitleOffline");
    }
    if (!silent) {
      var launcherDot = state.dot;
      if (launcherDot) launcherDot.className = "xb-chat-dot " + (status || "offline");
    }
  }

  /* --------------------------------------------------------- registration */
  function renderRegistration() {
    var form = el("form", "xb-chat-register");
    form.innerHTML =
      "<h4>" + t("regTitle") + "</h4><p>" + t("regSub") + "</p>" +
      field("first", t("firstName"), "text", "given-name") +
      field("last", t("lastName"), "text", "family-name") +
      field("phone", t("mobile"), "tel", "tel") +
      field("email", t("email"), "email", "email") +
      '<button type="submit" class="xb-chat-submit">' + t("startChat") + "</button>";

    function field(key, label, type, autoComplete) {
      return '<div class="xb-chat-field" data-field="' + key + '">' +
        '<label for="xb-chat-' + key + '">' + label + "</label>" +
        '<input id="xb-chat-' + key + '" name="' + key + '" type="' + type + '" autocomplete="' + autoComplete + '">' +
        '<span class="xb-chat-field-error"></span></div>';
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var first = form.querySelector('[name="first"]').value.trim();
      var last = form.querySelector('[name="last"]').value.trim();
      var phone = normalisePhone(form.querySelector('[name="phone"]').value);
      var email = form.querySelector('[name="email"]').value.trim();

      var ok = true;
      ok = mark(form, "first", first ? "" : t("errRequired")) && ok;
      ok = mark(form, "last", last ? "" : t("errRequired")) && ok;
      ok = mark(form, "phone", validPhone(phone) ? "" : t("errPhone")) && ok;
      ok = mark(form, "email", validEmail(email) ? "" : t("errEmail")) && ok;
      if (!ok) return;

      var submit = form.querySelector(".xb-chat-submit");
      submit.disabled = true;
      registerCustomer({ first_name: first, last_name: last, phone: phone, email: email })
        .then(function (result) {
          form.remove();
          state.sessionId = result.session_id;
          state.customerName = result.customer_name;
          if (result.language === "fa") state.lang = "fa";
          try {
            sessionStorage.setItem("voxbooking_chat", JSON.stringify({ session_id: result.session_id }));
          } catch (e) { /* private mode — session lives in memory only */ }
          addMessage("bot", result.greeting, { mode: result.mode === "offline" ? "offline" : "online" });
          applyStatus(result.mode === "offline" ? "offline" : "online");
          state.input.focus();
        })
        .catch(function () {
          submit.disabled = false;
          addMessage("error", t("errServer"));
          applyStatus("error");
        });
    });

    function mark(formEl, key, error) {
      var wrap = formEl.querySelector('[data-field="' + key + '"]');
      var input = formEl.querySelector('[name="' + key + '"]');
      if (error) {
        wrap.classList.add("invalid");
        wrap.querySelector(".xb-chat-field-error").textContent = error;
        input.setAttribute("aria-invalid", "true");
        return false;
      }
      wrap.classList.remove("invalid");
      input.removeAttribute("aria-invalid");
      return true;
    }
    state.body.appendChild(form);
  }

  function registerCustomer(profile) {
    if (apiMode()) {
      return http("POST", "/chat/sessions", {
        first_name: profile.first_name,
        last_name: profile.last_name,
        phone: profile.phone,
        email: profile.email,
        language: state.lang
      });
    }
    // Demo mode (GitHub Pages): the same deterministic brain, in-browser.
    return new Promise(function (resolve) {
      setTimeout(function () {
        var brain = window.XBDemoBrain.create({ language: state.lang });
        state.demoBrain = brain;
        state.demoHistory = [];
        var greeting = brain.greeting();
        applyDemoStatus();
        resolve({
          session_id: "demo-" + Date.now(),
          customer_name: profile.first_name,
          language: state.lang,
          greeting: greeting.text,
          mode: "offline"
        });
      }, 350);
    });
  }

  /* ------------------------------------------------------------- session */
  function apiMode() {
    return !!(XB && XB.config && XB.config.mode === "api" && XB.config.apiBaseUrl);
  }

  function ensureSession() {
    if (state.sessionId || state.body.querySelector(".xb-chat-register")) return;
    var saved = null;
    try { saved = JSON.parse(sessionStorage.getItem("voxbooking_chat") || "null"); } catch (e) { saved = null; }
    if (apiMode() && saved && saved.session_id) {
      state.sessionId = saved.session_id;
      http("GET", "/chat/sessions/" + encodeURIComponent(state.sessionId) + "/messages")
        .then(function (data) {
          (data.messages || []).forEach(function (m) {
            addMessage(m.role === "user" ? "user" : "bot", m.content || "");
          });
          if (!state.body.querySelector(".xb-chat-msg")) addMessage("bot", t("welcome"));
          applyStatus("online");
        })
        .catch(function () {
          state.sessionId = null;
          try { sessionStorage.removeItem("voxbooking_chat"); } catch (e) { /* ignore */ }
          addMessage("bot", t("welcome"));
          renderRegistration();
        });
      return;
    }
    addMessage("bot", t("welcome"));
    renderRegistration();
  }

  /* --------------------------------------------------------------- sending */
  function onSubmit(event) {
    event.preventDefault();
    var text = state.input.value.trim();
    if (!text || state.busy) return;
    state.input.value = "";
    addMessage("user", text);
    sendMessage(text);
  }

  function sendMessage(text) {
    state.busy = true;
    state.sendBtn.disabled = true;
    showTyping(true);
    var promise = apiMode() && state.sessionId
      ? http("POST", "/chat/sessions/" + encodeURIComponent(state.sessionId) + "/messages", { text: text })
      : demoSend(text);
    promise
      .then(function (data) {
        showTyping(false);
        state.busy = false;
        state.sendBtn.disabled = false;
        var mode = data.mode === "online" ? "online" : data.mode === "backup" ? "backup" : "offline";
        addMessage("bot", data.reply || data.text || "", { mode: mode });
        applyStatus(mode);
        state.input.focus();
      })
      .catch(function (error) {
        showTyping(false);
        state.busy = false;
        state.sendBtn.disabled = false;
        addMessage("error", t("errServer"));
        applyStatus("error");
        if (window.console) console.warn("chat error", error);
      });
  }

  function demoSend(text) {
    return new Promise(function (resolve) {
      setTimeout(function () {
        if (!state.demoBrain) {
          var brain = window.XBDemoBrain.create({ language: state.lang });
          state.demoBrain = brain;
          brain.greeting();
        }
        var result = state.demoBrain.handle(text);
        state.demoHistory.push({ role: "user", content: text });
        state.demoHistory.push({ role: "assistant", content: result.text });
        resolve({ reply: result.text, mode: "offline", language: result.language });
      }, 420);
    });
  }

  function applyDemoStatus() {
    applyStatus("offline", true);
  }

  /* ------------------------------------------------------------ boot */
  function boot() {
    buildRoot();
    if (apiMode()) {
      http("GET", "/chat/config")
        .then(function (config) {
          state.config = config;
          if (config.language === "fa" && (XB.lang !== "fa")) {
            // backend default language does not override the visitor's UI choice
          }
          if (config.enabled === false) {
            state.root.remove();
            state.root = null;
            return;
          }
          applyStatus(config.operating_mode === "online" ? "online" : "offline", true);
        })
        .catch(function () { applyStatus("offline", true); });
    } else {
      applyStatus("offline", true);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }

  window.XBChat = {
    open: function () { setOpen(true); },
    close: function () { setOpen(false); },
    isOpen: function () { return state.open; }
  };
})();
