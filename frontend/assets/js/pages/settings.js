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

    load();
    document.addEventListener("xb:lang", load);
  }

  document.addEventListener("DOMContentLoaded", wire);
})();
