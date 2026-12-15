/* =============================================================================
   VoxBooking AI — Analytics page controller (assets/js/pages/analytics.js)
   All figures come from the active data source (demo store or live API) and
   the source is labelled on the page header.
============================================================================= */
(function () {
  "use strict";

  var XB = window.XB;

  var REQUEST_LABELS = {
    booking: { en: "New bookings", fa: "رزرو جدید" },
    availability: { en: "Availability checks", fa: "بررسی ظرفیت" },
    modification: { en: "Modifications", fa: "تغییر رزرو" },
    cancellation: { en: "Cancellations", fa: "لغو رزرو" },
    hours: { en: "Opening hours", fa: "ساعات کاری" },
    policy: { en: "Policy questions", fa: "قوانین" },
    menu: { en: "Menu questions", fa: "منو" },
    other: { en: "Other requests", fa: "سایر" }
  };

  var OUTCOME_LABELS = {
    booking_created: { en: "Booking created", fa: "رزرو ایجاد شد" },
    booking_modified: { en: "Booking modified", fa: "رزرو تغییر کرد" },
    booking_cancelled: { en: "Booking cancelled", fa: "رزرو لغو شد" },
    information: { en: "Information only", fa: "فقط اطلاعات" },
    unresolved: { en: "Unresolved", fa: "حل نشده" }
  };

  function renderStats(overview) {
    var totals = overview.totals;
    var values = [
      totals.conversations,
      XB.formatDuration(overview.average_duration_seconds),
      overview.booking_conversion_rate + "%",
      overview.average_response_time_ms + " ms",
      totals.unsuccessful
    ];
    document.querySelectorAll("#analytics-stats .stat-card").forEach(function (card, index) {
      var value = card.querySelector(".stat-value");
      value.classList.remove("skeleton");
      value.style.fontSize = values[index].length > 6 ? "20px" : "26px";
      value.textContent = XB.lang === "fa" && /^\d/.test(values[index])
        ? XB.faDigits(values[index]) : values[index];
    });
  }

  function renderVolume(overview) {
    XBCharts.bars("volume-chart",
      overview.volume.map(function (row) { return row.date.slice(5); }),
      [{ label: XB.lang === "fa" ? "مکالمات" : "Conversations",
         data: overview.volume.map(function (row) { return row.conversations; }) }]);
  }

  function renderLanguages(overview) {
    var distribution = overview.language_distribution || {};
    var labels = Object.keys(distribution).map(function (key) {
      return key === "fa" ? "فارسی" : "English";
    });
    var values = Object.values(distribution);
    if (!labels.length) { labels = ["English"]; values = [0]; }
    XBCharts.doughnut("language-chart", labels, values,
      ["rgba(34,211,238,0.85)", "rgba(139,92,246,0.85)"]);
  }

  function renderRequests(overview) {
    var container = $("top-requests");
    var requests = overview.top_requests || [];
    if (!requests.length) {
      container.innerHTML = XB.emptyState("list-checks", "—", "—");
      return;
    }
    var max = Math.max.apply(null, requests.map(function (row) { return row.count; }));
    container.innerHTML = requests.map(function (row) {
      var label = REQUEST_LABELS[row.request]
        ? REQUEST_LABELS[row.request][XB.lang] : row.request;
      var percent = Math.round(row.count / max * 100);
      return '<div class="mb-1">' +
        '<div class="flex" style="justify-content:space-between"><span class="cell-strong">' + label + "</span>" +
        '<span class="muted num">' + XB.num(row.count) + "</span></div>" +
        '<div class="progress-track mt-1"><div class="progress-fill" style="width:' + percent + '%"></div></div>' +
        "</div>";
    }).join("");
  }

  function renderOutcomes(overview) {
    var container = $("outcomes-list");
    var totals = overview.totals;
    var rows = [
      ["booking_created", totals.booked],
      ["booking_modified", totals.modified],
      ["booking_cancelled", totals.cancelled],
      ["information", totals.completed - totals.booked - totals.modified - totals.cancelled],
      ["unresolved", totals.unsuccessful]
    ];
    container.innerHTML = rows.map(function (row) {
      var label = OUTCOME_LABELS[row[0]] ? OUTCOME_LABELS[row[0]][XB.lang] : row[0];
      return '<div class="list-row"><div class="row-main"><div class="row-title" style="font-weight:520">' +
        label + "</div></div>" +
        '<span class="cell-strong num">' + XB.num(Math.max(row[1], 0)) + "</span></div>";
    }).join("");
  }

  function load() {
    var badge = $("data-source-badge");
    badge.textContent = XB.api.mode() === "demo"
      ? (XB.lang === "fa" ? "داده نمایشی" : "Demo data") : "Live API";
    XB.api.analyticsOverview().then(function (overview) {
      renderStats(overview);
      renderVolume(overview);
      renderLanguages(overview);
      renderRequests(overview);
      renderOutcomes(overview);
      if (window.lucide) window.lucide.createIcons();
    }).catch(function (error) {
      $("analytics-stats").innerHTML = XB.errorState(error.message);
    });
  }

  function $(id) { return document.getElementById(id); }

  document.addEventListener("DOMContentLoaded", load);
  document.addEventListener("xb:lang", load);
})();
