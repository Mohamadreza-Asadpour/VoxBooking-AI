/* =============================================================================
   VoxBooking AI — Settings page controller (assets/js/pages/settings.js)
============================================================================= */
(function () {
  "use strict";

  var XB = window.XB;
  var DAYS = [
    ["monday", "Mon"], ["tuesday", "Tue"], ["wednesday", "Wed"], ["thursday", "Thu"],
    ["friday", "Fri"], ["saturday", "Sat"], ["sunday", "Sun"]
  ];
  var DAYS_FA = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"];

  function $(id) { return document.getElementById(id); }

  function load() {
    XB.api.businessSettings().then(function (payload) {
      var business = payload.business;
      var settings = payload.settings;
      $("b-name").value = business.name || "";
      $("b-email").value = business.email || "";
      $("b-phone").value = business.phone || "";
      $("b-address").value = business.address || "";
      $("a-name").value = settings.assistantName || "Nova";
      $("a-persona").value = settings.assistantPersona || "";
      $("s-min-party").value = settings.minPartySize;
      $("s-max-party").value = settings.maxPartySize;
      $("s-notice").value = settings.minNoticeMinutes;
      $("s-days-ahead").value = settings.maxDaysAhead;
      $("s-capacity").value = settings.capacityPerSlot;
      $("s-interval").value = settings.slotIntervalMinutes;
      $("s-duration").value = settings.defaultDurationMinutes;
      $("s-cancel-cutoff").value = settings.cancellationCutoffHours;
      renderHours(settings.openingHours);
    }).catch(function (error) {
      $("hours-grid").innerHTML = XB.errorState(error.message);
    });

    XB.api.integrationsStatus().then(function (payload) {
      var list = $("integrations-list");
      list.innerHTML = payload.integrations.map(function (row) {
        var ok = row.configured;
        return '<div class="integration-row">' +
          '<div class="row-main"><div class="row-title">' + row.name +
          ' <span class="muted small">· ' + row.type + "</span></div></div>" +
          '<span class="int-status ' + (ok ? "ok" : "off") + '">' +
          (ok ? (XB.lang === "fa" ? "پیکربندی شده" : "configured") : (XB.lang === "fa" ? "پیکربندی نشده" : "not configured")) +
          "</span></div>";
      }).join("");
    });

    $("mode-select").value = XB.api.mode();
    $("api-url").value = XB.config.apiBaseUrl || "";
    document.dispatchEvent(new CustomEvent("xb:mode"));
  }

  function renderHours(openingHours) {
    var grid = $("hours-grid");
    var dayNames = DAYS.map(function (day) {
      return XB.lang === "fa" ? DAYS_FA[DAYS.findIndex(function (d) { return d[0] === day[0]; })] : day[1];
    });
    grid.innerHTML = DAYS.map(function (day, index) {
      var info = openingHours[day[0]] || { open: "17:00", close: "23:00", closed: false };
      var dayLabel = dayNames[index] || day[1];
      return '<div class="hours-row' + (info.closed ? " closed" : "") + '" data-day="' + day[0] + '">' +
        '<span class="day">' + dayLabel + "</span>" +
        '<input class="input" type="time" data-field="open" value="' + info.open + '"' + (info.closed ? " disabled" : "") + ">" +
        '<input class="input" type="time" data-field="close" value="' + info.close + '"' + (info.closed ? " disabled" : "") + ">" +
        '<label class="switch"><input type="checkbox" data-field="closed"' + (info.closed ? " checked" : "") + '><span class="track"></span></label>' +
        "</div>";
    }).join("");
    grid.querySelectorAll("[data-day]").forEach(function (row) {
      row.querySelector('[data-field="closed"]').addEventListener("change", function (event) {
        row.classList.toggle("closed", event.target.checked);
        row.querySelectorAll('[data-field="open"],[data-field="close"]').forEach(function (input) {
          input.disabled = event.target.checked;
        });
      });
    });
  }

  function save() {
    var openingHours = {};
    $("hours-grid").querySelectorAll("[data-day]").forEach(function (row) {
      openingHours[row.getAttribute("data-day")] = {
        open: row.querySelector('[data-field="open"]').value,
        close: row.querySelector('[data-field="close"]').value,
        closed: row.querySelector('[data-field="closed"]').checked
      };
    });
    var patch = {
      assistantName: $("a-name").value.trim() || "Nova",
      assistantPersona: $("a-persona").value.trim(),
      minPartySize: +$("s-min-party").value || 1,
      maxPartySize: +$("s-max-party").value || 12,
      minNoticeMinutes: +$("s-notice").value || 60,
      maxDaysAhead: +$("s-days-ahead").value || 60,
      capacityPerSlot: +$("s-capacity").value || 6,
      slotIntervalMinutes: +$("s-interval").value || 30,
      defaultDurationMinutes: +$("s-duration").value || 90,
      cancellationCutoffHours: +$("s-cancel-cutoff").value || 2,
      openingHours: openingHours
    };
    var business = {
      name: $("b-name").value.trim(),
      email: $("b-email").value.trim(),
      phone: $("b-phone").value.trim(),
      address: $("b-address").value.trim()
    };
    Promise.all([
      XB.api.updateBusinessSettings(patch),
      XB.api.mode() === "demo"
        ? new Promise(function (resolve) {
            var data = window.XBDemo.businessSettings();
            Object.assign(data.business, business);
            window.XBDemo.updateBusinessSettings({});
            resolve();
          })
        : Promise.resolve()
    ]).then(function () {
      XB.toast(XB.t("set.saved"), "success");
    }).catch(function (error) {
      XB.toast(error.message, "error");
    });
  }

  function wire() {
    $("save-settings-btn").addEventListener("click", save);

    $("reset-demo-btn").addEventListener("click", function () {
      var modal = XB.modal.open(
        '<div class="modal-head"><i data-lucide="rotate-ccw"></i><h3>' + XB.t("common.reset") + "</h3>" +
          '<button class="icon-btn modal-close"><i data-lucide="x"></i></button></div>' +
        '<div class="modal-body"><p>' + XB.t("set.reset_confirm") + "</p></div>" +
        '<div class="modal-foot"><button class="btn" data-close>' + XB.t("common.cancel") + "</button>" +
          '<button class="btn btn-danger" id="confirm-reset">' + XB.t("common.confirm") + "</button></div>"
      );
      modal.querySelector("#confirm-reset").addEventListener("click", function () {
        window.XBDemo.reset();
        modal.close();
        XB.toast(XB.t("set.reset_done"), "success");
        load();
      });
    });

    $("mode-select").addEventListener("change", function (event) {
      XB.api.setMode(event.target.value, $("api-url").value.trim());
      document.dispatchEvent(new CustomEvent("xb:mode"));
    });
    $("api-url").addEventListener("change", function (event) {
      XB.api.setMode($("mode-select").value, event.target.value.trim());
    });

    $("test-connection-btn").addEventListener("click", function () {
      var result = $("connection-result");
      result.textContent = "…";
      var url = $("api-url").value.trim();
      XB.api.probe(url).then(function (body) {
        result.innerHTML = '<span style="color:var(--green)">✓ ' + XB.t("set.api_ok") +
          " (" + body.mode + ")</span>";
      }).catch(function () {
        result.innerHTML = '<span style="color:var(--red)">✗ ' + XB.t("set.api_fail") + "</span>";
      });
    });

    /* ---------------------------------------------------- new sections -- */
    wireProviders();
    wireSystemSettings();

    load();
    document.addEventListener("xb:lang", load);
  }

  /* ==========================================================================
     AI Providers — three Groq slots with encrypted keys, failover & health
  ========================================================================== */
  var SLOT_LABELS = {
    primary: XB.lang === "fa" ? "کلید اصلی" : "Primary API Key",
    secondary: XB.lang === "fa" ? "کلید دوم" : "Secondary API Key",
    tertiary: XB.lang === "fa" ? "کلید سوم" : "Tertiary API Key"
  };
  var HEALTH_LABELS = {
    healthy: XB.lang === "fa" ? "سالم" : "healthy",
    degraded: XB.lang === "fa" ? "مشکل‌دار" : "degraded",
    failing: XB.lang === "fa" ? "خراب" : "failing",
    disabled: XB.lang === "fa" ? "غیرفعال" : "disabled",
    cooldown: XB.lang === "fa" ? "در حالت انتظار" : "cooling down",
    unknown: XB.lang === "fa" ? "نامشخص" : "unknown"
  };

  function esc(value) {
    return String(value === undefined || value === null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function renderProviders(report) {
    var container = $("provider-slots");
    if (!report.slots || !report.slots.length) {
      container.innerHTML = '<p class="muted small">—</p>';
      return;
    }
    container.innerHTML = report.slots.map(function (slot) {
      var health = HEALTH_LABELS[slot.health_status] || slot.health_status;
      var ok = slot.health_status === "healthy";
      return '<div class="provider-slot" data-slot="' + esc(slot.slot) + '" style="border:1px solid var(--line);border-radius:12px;padding:14px;margin-top:10px">' +
        '<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">' +
        '<b>' + (SLOT_LABELS[slot.slot] || slot.slot) + "</b>" +
        '<span class="int-status ' + (ok ? "ok" : slot.health_status === "unknown" ? "off" : "off") + '">' + health + "</span>" +
        (slot.has_key ? '<span class="muted small mono">' + esc(slot.masked_key || "••••") + "</span>" : '<span class="muted small">no key</span>') +
        '<span class="muted small mono">' + esc(slot.model) + "</span>" +
        (slot.last_error_code ? '<span class="muted small" style="color:var(--red)">last error: ' + esc(slot.last_error_code) + "</span>" : "") +
        (slot.last_success_at ? '<span class="muted small">last OK: ' + XB.relative(slot.last_success_at) + "</span>" : "") +
        "</div>" +
        '<div class="form-row mt-1" style="align-items:flex-end">' +
        '<div class="field" style="flex:2"><label>' + (XB.lang === "fa" ? "کلید جدید (فقط ارسال می‌شود، هرگز ذخیره/نمایش نمی‌شود)" : "New key (sent once — never displayed or logged)") + "</label>" +
        '<input class="input provider-key" type="password" placeholder="gsk_…" autocomplete="off"></div>' +
        '<div class="field" style="flex:1"><label>' + (XB.lang === "fa" ? "مدل" : "Model") + "</label>" +
        '<input class="input provider-model" value="' + esc(slot.model) + '"></div>' +
        "</div>" +
        '<div class="flex" style="gap:8px;flex-wrap:wrap">' +
        '<button class="btn btn-sm prov-save"><i data-lucide="save"></i>' + (XB.lang === "fa" ? "ذخیره" : "Save") + "</button>" +
        '<button class="btn btn-sm prov-test"><i data-lucide="radio"></i>' + (XB.lang === "fa" ? "تست اتصال" : "Test connection") + "</button>" +
        '<button class="btn btn-sm prov-toggle">' + (slot.enabled
          ? (XB.lang === "fa" ? "غیرفعال‌سازی" : "Disable")
          : (XB.lang === "fa" ? "فعال‌سازی" : "Enable")) + "</button>" +
        (slot.has_stored_key ? '<button class="btn btn-sm btn-danger prov-delete"><i data-lucide="trash-2"></i>' + (XB.lang === "fa" ? "حذف کلید" : "Remove key") + "</button>" : "") +
        '<span class="small prov-result" style="align-self:center"></span>' +
        "</div></div>";
    }).join("");
    if (window.lucide) window.lucide.createIcons();

    container.querySelectorAll(".provider-slot").forEach(function (card) {
      var slot = card.getAttribute("data-slot");
      var result = card.querySelector(".prov-result");
      function note(text, isError) {
        result.textContent = text;
        result.style.color = isError ? "var(--red)" : "var(--green)";
      }
      card.querySelector(".prov-save").addEventListener("click", function () {
        var key = card.querySelector(".provider-key").value.trim();
        var model = card.querySelector(".provider-model").value.trim();
        if (!key) { note(XB.lang === "fa" ? "کلید خالی است" : "Key is empty", true); return; }
        XB.api.providerSetKey(slot, { api_key: key, model: model || undefined })
          .then(function (payload) {
            note(payload.message || "saved", false);
            card.querySelector(".provider-key").value = "";
            loadProviders();
          })
          .catch(function (error) { note(error.message, true); });
      });
      card.querySelector(".prov-test").addEventListener("click", function () {
        var key = card.querySelector(".provider-key").value.trim();
        note(XB.lang === "fa" ? "در حال تست…" : "testing…");
        XB.api.providerTest(slot, key || undefined)
          .then(function (payload) {
            note(payload.ok
              ? ("✓ " + (payload.message || "ok") + (payload.latency_ms ? " · " + payload.latency_ms + "ms" : ""))
              : ("✗ " + (payload.message || "failed")), !payload.ok);
            loadProviders();
          })
          .catch(function (error) { note(error.message, true); });
      });
      card.querySelector(".prov-toggle").addEventListener("click", function () {
        XB.api.providerUpdateSlot(slot, { enabled: card.querySelector(".prov-toggle").textContent.indexOf("Disable") === -1 && card.querySelector(".prov-toggle").textContent.indexOf("غیرفعال") === -1 })
          .then(loadProviders)
          .catch(function (error) { note(error.message, true); });
      });
      var del = card.querySelector(".prov-delete");
      if (del) {
        del.addEventListener("click", function () {
          XB.api.providerDeleteKey(slot)
            .then(function (payload) { note(payload.message || "removed", false); loadProviders(); })
            .catch(function (error) { note(error.message, true); });
        });
      }
    });
  }

  function loadProviders() {
    XB.api.providersStatus().then(renderProviders).catch(function (error) {
      $("provider-slots").innerHTML = XB.errorState(error.message);
    });
  }

  function wireProviders() {
    loadProviders();
    if (XB.lang === "fa") {
      $("ai-prov-title").textContent = "هوش مصنوعی — کلیدهای Groq و تغییر خودکار";
      $("ai-prov-sub").textContent =
        "سه اسلات اولویت‌دار با failover خودکار (اصلی → دوم → سوم). کلیدها سمت سرور رمزنگاری می‌شوند و هرگز به این صفحه نمی‌آیند — فقط پیش‌نمایش ماسک‌شده نمایش داده می‌شود. اگر هر سه اسلات از کار بیفتند، موتور آفلاین پاسخ می‌دهد.";
    }
  }

  /* ==========================================================================
     System settings — chatbot / offline / security
  ========================================================================== */
  var systemState = null;

  function renderSystemSettings(settings) {
    systemState = settings;
    $("cb-enabled").checked = !!settings.chatbot.enabled;
    $("cb-registration").checked = !!settings.chatbot.require_registration;
    $("cb-language").value = settings.chatbot.language || "en";
    $("cb-support").value = String(!!settings.chatbot.support_available);
    $("cb-welcome").value = settings.chatbot.welcome_message || "";
    $("of-force").checked = !!settings.offline.force_offline;
    $("sec-retention").value = settings.security.conversation_retention_days || 180;
    $("sec-audit").value = String(!!settings.security.audit_log_enabled);
  }

  function loadSystemSettings() {
    if (XB.api.mode() !== "api") {
      ["cb-enabled", "cb-registration", "cb-language", "cb-support", "cb-welcome",
        "of-force", "sec-retention", "sec-audit", "audit-view-btn"].forEach(function (id) {
        var node = $(id);
        if (node) node.disabled = true;
      });
      return;
    }
    XB.api.systemSettings().then(function (payload) {
      renderSystemSettings(payload.settings);
    }).catch(function (error) {
      XB.toast(error.message, "error");
    });
  }

  function saveSystemSettings() {
    if (!systemState || XB.api.mode() !== "api") return;
    var updates = {
      chatbot: {
        enabled: $("cb-enabled").checked,
        require_registration: $("cb-registration").checked,
        language: $("cb-language").value,
        support_available: $("cb-support").value === "true",
        welcome_message: $("cb-welcome").value
      },
      offline: { force_offline: $("of-force").checked },
      security: {
        conversation_retention_days: +$("sec-retention").value || 180,
        audit_log_enabled: $("sec-audit").value === "true"
      }
    };
    XB.api.updateSystemSettings(updates).then(function (payload) {
      systemState = payload.settings;
      XB.toast(XB.lang === "fa" ? "تنظیمات ذخیره شد" : "Settings saved", "success");
    }).catch(function (error) {
      XB.toast(error.message, "error");
    });
  }

  function wireSystemSettings() {
    loadSystemSettings();
    $("save-settings-btn").addEventListener("click", saveSystemSettings);
    $("audit-view-btn").addEventListener("click", function () {
      if (XB.api.mode() !== "api") return;
      XB.api.auditLog(20).then(function (payload) {
        $("audit-list").innerHTML = (payload.events || []).map(function (event) {
          return '<div class="muted small mono">' + XB.formatDateTime(event.created_at) + " · " +
            esc(event.action) + " · " + esc(event.actor_type) + " · " + esc(event.outcome) + "</div>";
        }).join("") || '<span class="muted small">—</span>';
      }).catch(function (error) { XB.toast(error.message, "error"); });
    });
    if (XB.lang === "fa") {
      $("chatbot-set-title").textContent = "تنظیمات چت‌بات";
      $("cb-enabled-label").textContent = "فعال‌سازی چت‌بات شناور";
      $("cb-reg-label").textContent = "الزام ثبت‌نام (نام، موبایل، ایمیل)";
      $("cb-lang-label").textContent = "زبان چت‌بات";
      $("cb-support-label").textContent = "اتصال به کارشناس / پشتیبانی";
      $("cb-welcome-label").textContent = "پیام خوش‌آمد سفارشی (اختیاری)";
      $("offline-set-title").textContent = "حالت آفلاین";
      $("of-force-label").textContent = "اجبار حالت آفلاین (نادیده گرفتن همه ارائه‌دهندگان)";
      $("security-set-title").textContent = "امنیت";
      $("retention-label").textContent = "مدت نگهداری مکالمات (روز)";
      $("audit-label").textContent = "گزارش حسابرسی";
      $("audit-view-label").textContent = "نمایش رخدادهای اخیر";
    }
  }

  document.addEventListener("DOMContentLoaded", wire);
})();
