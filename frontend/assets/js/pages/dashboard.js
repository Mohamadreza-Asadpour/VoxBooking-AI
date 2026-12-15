/* =============================================================================
   VoxBooking AI — Dashboard page controller (assets/js/pages/dashboard.js)
============================================================================= */
(function () {
  "use strict";

  var XB = window.XB;

  var STATUS_COLORS = {
    pending: "rgba(251,191,36,0.85)",
    confirmed: "rgba(34,211,238,0.85)",
    seated: "rgba(139,92,246,0.85)",
    completed: "rgba(52,211,153,0.85)",
    cancelled: "rgba(248,113,113,0.85)",
    no_show: "rgba(148,163,184,0.7)"
  };

  function renderStats(summary) {
    var totals = summary.totals;
    var values = [
      totals.reservations, totals.today, totals.pending,
      totals.completed, summary.cancellation_rate + "%"
    ];
    var cards = document.querySelectorAll("#stat-grid .stat-card");
    cards.forEach(function (card, index) {
      var value = card.querySelector(".stat-value");
      value.classList.remove("skeleton");
      value.textContent = XB.num(values[index]);
    });
  }

  function renderTrends(summary) {
    var labels = summary.trends.map(function (row) { return row.date.slice(5); });
    XBCharts.line("trends-chart", labels, [
      { label: XB.lang === "fa" ? "رزروها" : "Bookings", data: summary.trends.map(function (row) { return row.created; }) },
      { label: XB.lang === "fa" ? "لغوها" : "Cancellations", data: summary.trends.map(function (row) { return row.cancelled; }) }
    ]);
  }

  function renderDistribution(summary) {
    var distribution = summary.status_distribution || {};
    var labels = Object.keys(distribution).map(function (key) { return XB.t("status." + key); });
    var values = Object.keys(distribution).map(function (key) { return distribution[key]; });
    var colors = Object.keys(distribution).map(function (key) {
      return STATUS_COLORS[key] || "rgba(148,163,184,0.7)";
    });
    if (!labels.length) {
      labels = [XB.t("status.pending")]; values = [0]; colors = [STATUS_COLORS.pending];
    }
    XBCharts.doughnut("distribution-chart", labels, values, colors);
  }

  function renderUpcoming(summary) {
    var container = document.getElementById("upcoming-list");
    if (!summary.upcoming_reservations || !summary.upcoming_reservations.length) {
      container.innerHTML = XB.emptyState("calendar-off",
        XB.lang === "fa" ? "رزرو پیش‌رویی نیست" : "No upcoming reservations",
        XB.lang === "fa" ? "با دستیار صوتی یک رزرو جدید بسازید." : "Create one with the voice assistant.");
    } else {
      container.innerHTML = summary.upcoming_reservations.map(function (row) {
        return '<div class="list-row">' +
          '<div class="row-avatar">' + XB.num(row.party_size) + "</div>" +
          '<div class="row-main"><div class="row-title">' + XB.esc(row.customer_name || "—") +
          ' <span class="mono muted small">' + row.reference + "</span></div>" +
          '<div class="row-sub">' + XB.formatDateFull(row.reserved_at) + " · " + XB.formatTime(row.reserved_at) + "</div></div>" +
          XB.statusBadge(row.status) + "</div>";
      }).join("");
    }
    if (window.lucide) window.lucide.createIcons();
  }

  function renderActivity(summary) {
    var container = document.getElementById("activity-list");
    if (!summary.recent_activity || !summary.recent_activity.length) {
      container.innerHTML = XB.emptyState("history", "—", "—");
    } else {
      var icons = { booking: "calendar-check", conversation: "messages-square", crm: "user-check", system: "server" };
      container.innerHTML = summary.recent_activity.slice(0, 7).map(function (entry) {
        return '<div class="list-row">' +
          '<div class="stat-icon" style="width:30px;height:30px;margin:0"><i data-lucide="' +
          (icons[entry.category] || "dot") + '"></i></div>' +
          '<div class="row-main"><div class="row-title" style="font-weight:520">' + XB.esc(entry.summary) + "</div>" +
          '<div class="row-sub">' + XB.relative(entry.created_at) + "</div></div></div>";
      }).join("");
    }
    if (window.lucide) window.lucide.createIcons();
  }

  function renderConversations(summary) {
    var tbody = document.querySelector("#conversations-table tbody");
    if (!summary.recent_conversations || !summary.recent_conversations.length) {
      tbody.innerHTML = '<tr><td colspan="6">' + XB.emptyState("messages-square",
        XB.lang === "fa" ? "مکالمه‌ای ثبت نشده" : "No conversations yet",
        XB.lang === "fa" ? "از استودیوی دستیار شروع کنید." : "Start one from the Assistant Studio.") + "</td></tr>";
    } else {
      tbody.innerHTML = summary.recent_conversations.map(function (row) {
        return "<tr>" +
          '<td class="mono small">' + row.id.slice(0, 10) + "…</td>" +
          '<td class="cell-strong">' + (row.language === "fa" ? "فارسی" : "English") + "</td>" +
          '<td class="cell-muted">' + (row.mode === "live" ? "Live" : "Demo") + "</td>" +
          "<td>" + XB.statusBadge(row.status === "active" ? "confirmed" : row.status) + "</td>" +
          '<td class="cell-muted">' + (row.outcome || "—") + "</td>" +
          '<td class="cell-muted">' + XB.relative(row.started_at) + "</td>" +
          "</tr>";
      }).join("");
    }
    if (window.lucide) window.lucide.createIcons();
  }

  function load() {
    XB.api.dashboardSummary().then(function (summary) {
      renderStats(summary);
      renderTrends(summary);
      renderDistribution(summary);
      renderUpcoming(summary);
      renderActivity(summary);
      renderConversations(summary);
      if (window.lucide) window.lucide.createIcons();
    }).catch(function (error) {
      document.getElementById("stat-grid").innerHTML = XB.errorState(error.message);
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    // wait for chrome build (ui.js also listens to DOMContentLoaded — order:
    // ui.js loads before this script, so its handler runs first).
    load();
    document.addEventListener("xb:lang", load);
  });
})();
