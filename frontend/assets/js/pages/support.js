/* =============================================================================
   VoxBooking AI — Support ticket desk (assets/js/pages/support.js)
   Staff-only views against the real backend (mode "api"). In demo mode the
   page shows an honest notice instead of pretending there are tickets.
============================================================================= */
(function () {
  "use strict";

  var XB = window.XB;
  var state = { page: 1, search: "", status: "", priority: "" };

  function $(id) { return document.getElementById(id); }
  function fa(v) { return XB.lang === "fa" ? v : null; }

  var STATUS_LABELS = {
    new: fa("جدید") || "New",
    open: fa("باز") || "Open",
    in_progress: fa("در حال بررسی") || "In Progress",
    waiting_customer: fa("در انتظار مشتری") || "Waiting for Customer",
    resolved: fa("حل شد") || "Resolved",
    closed: fa("بسته شد") || "Closed"
  };
  var PRIORITY_LABELS = {
    urgent: fa("فوری") || "Urgent",
    high: fa("بالا") || "High",
    normal: fa("معمولی") || "Normal",
    low: fa("کم") || "Low"
  };

  function esc(value) {
    return String(value === undefined || value === null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function load() {
    if (XB.api.mode() !== "api") {
      $("sp-list").innerHTML = XB.emptyState("life-buoy",
        XB.lang === "fa" ? "حالت دمو" : "Demo mode",
        XB.lang === "fa"
          ? "در حالت دمو پشتیبانی واقعی در دسترس نیست — برای مدیریت تیکت‌ها به حالت API و یک بک‌اند مستقر متصل شوید."
          : "Real tickets need the API mode and a deployed backend. Switch modes in Settings.");
      $("sp-stat-open").textContent = "—";
      $("sp-stat-total").textContent = "—";
      return;
    }
    $("sp-list").innerHTML = '<div class="skeleton skeleton-line" style="width:70%"></div><div class="skeleton skeleton-line" style="width:52%"></div>';
    XB.api.supportTickets({
      search: state.search, status: state.status, priority: state.priority, page: state.page
    }).then(render).catch(function (error) {
      $("sp-list").innerHTML = XB.errorState(error.message);
      if (error.status === 401) {
        $("sp-list").innerHTML += '<p class="muted small">' +
          (XB.lang === "fa"
            ? "توکن پشتیبانی لازم است (X-Admin-Token)."
            : "A staff token is required (X-Admin-Token header).") + "</p>";
      }
    });
    loadStats();
  }

  function loadStats() {
    if (XB.api.mode() !== "api") return;
    XB.api.supportStats().then(function (stats) {
      $("sp-stat-open").textContent = (XB.lang === "fa" ? "باز: " : "Open: ") + stats.open;
      $("sp-stat-total").textContent = (XB.lang === "fa" ? "همه: " : "Total: ") + stats.total;
    }).catch(function () { /* stats are cosmetic */ });
  }

  function render(payload) {
    var items = payload.items || [];
    $("sp-list-title").textContent = (XB.lang === "fa" ? "تیکت‌ها (" : "Tickets (") + payload.total + ")";
    if (!items.length) {
      $("sp-list").innerHTML = XB.emptyState("inbox",
        XB.lang === "fa" ? "خالی است" : "Nothing here",
        XB.lang === "fa" ? "تیکتی با این فیلترها یافت نشد." : "No tickets match these filters.");
      $("sp-pager").innerHTML = "";
      return;
    }
    $("sp-list").innerHTML = items.map(function (ticket) {
      return '<div class="ticket-row" data-id="' + esc(ticket.id) + '" style="padding:12px;border:1px solid var(--line);border-radius:12px;margin-bottom:10px;cursor:pointer">' +
        '<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">' +
        '<b class="mono">' + esc(ticket.tracking_code) + "</b>" +
        '<span style="font-weight:600">' + esc(ticket.subject) + "</span>" +
        '<span class="int-status ' + (ticket.status === "resolved" || ticket.status === "closed" ? "ok" : "off") + '">' +
        (STATUS_LABELS[ticket.status] || esc(ticket.status)) + "</span>" +
        '<span class="muted small">· ' + (PRIORITY_LABELS[ticket.priority] || esc(ticket.priority)) + "</span>" +
        (ticket.customer_name ? '<span class="muted small">· ' + esc(ticket.customer_name) + "</span>" : "") +
        '<span style="margin-inline-start:auto" class="muted small">' + XB.relative(ticket.created_at) + "</span>" +
        "</div></div>";
    }).join("");

    Array.prototype.forEach.call($("sp-list").querySelectorAll(".ticket-row"), function (row) {
      row.addEventListener("click", function () { openDetail(row.getAttribute("data-id")); });
    });

    var pager = $("sp-pager");
    pager.innerHTML = "";
    if (payload.page > 1) {
      var prev = document.createElement("button");
      prev.className = "btn btn-sm";
      prev.textContent = XB.lang === "fa" ? "قبلی" : "Previous";
      prev.addEventListener("click", function () { state.page -= 1; load(); });
      pager.appendChild(prev);
    }
    if (payload.page < payload.pages) {
      var next = document.createElement("button");
      next.className = "btn btn-sm";
      next.textContent = XB.lang === "fa" ? "بعدی" : "Next";
      next.addEventListener("click", function () { state.page += 1; load(); });
      pager.appendChild(next);
    }
  }

  function openDetail(ticketId) {
    if (XB.api.mode() !== "api") return;
    XB.api.supportTicket(ticketId).then(function (payload) {
      var ticket = payload.ticket;
      var thread = (ticket.messages || []).map(function (m) {
        var who = m.author_type === "agent" ? (m.author_name || "Agent") : (m.author_type === "customer" ? (m.author_name || "Customer") : m.author_type);
        return '<div class="vp-line ' + (m.author_type === "agent" ? "bot" : "user") + '" style="text-align:start">' +
          '<div class="vp-bubble"><b class="small">' + esc(who) + (m.is_internal_note ? " · " + (XB.lang === "fa" ? "یادداشت داخلی" : "internal note") : "") + "</b><br>" +
          esc(m.body) + '<span class="xb-chat-meta">' + XB.formatDateTime(m.created_at) + "</span></div></div>";
      }).join("") || '<p class="muted small">—</p>';

      var html =
        '<div class="field"><label>' + (XB.lang === "fa" ? "موضوع" : "Subject") + "</label><div>" + esc(ticket.subject) + "</div></div>" +
        '<div class="form-row"><div class="field"><label>' + (XB.lang === "fa" ? "وضعیت" : "Status") + "</label>" +
        '<select class="select" id="tk-status">' +
        ["new", "open", "in_progress", "waiting_customer", "resolved", "closed"].map(function (s) {
          return '<option value="' + s + '"' + (s === ticket.status ? " selected" : "") + ">" + (STATUS_LABELS[s] || s) + "</option>";
        }).join("") + "</select></div>" +
        '<div class="field"><label>' + (XB.lang === "fa" ? "اولویت" : "Priority") + "</label>" +
        '<select class="select" id="tk-priority">' +
        ["urgent", "high", "normal", "low"].map(function (p) {
          return '<option value="' + p + '"' + (p === ticket.priority ? " selected" : "") + ">" + (PRIORITY_LABELS[p] || p) + "</option>";
        }).join("") + "</select></div></div>" +
        '<div class="field"><label>' + (XB.lang === "fa" ? "شناسه کارشناس (اختیاری)" : "Assign to agent id (optional)") + "</label>" +
        '<input class="input" id="tk-assign" placeholder="users.id…"></div>' +
        '<div class="field"><label>' + (XB.lang === "fa" ? "متن گفت‌وگو" : "Conversation") + "</label>" +
        '<div style="max-height:240px;overflow-y:auto;background:var(--bg,#f8fafc);border-radius:10px;padding:8px">' + thread + "</div></div>" +
        '<div class="field"><label>' + (XB.lang === "fa" ? "پاسخ / یادداشت" : "Reply / internal note") + "</label>" +
        '<textarea class="textarea" id="tk-reply"></textarea></div>' +
        '<label style="font-size:12px"><input type="checkbox" id="tk-internal"> ' +
        (XB.lang === "fa" ? "یادداشت داخلی (برای مشتری ارسال نمی‌شود)" : "Internal note (never sent to the customer)") + "</label>";

      html +=
        '<div class="flex mt-2" style="gap:8px;justify-content:flex-end">' +
        '<button class="btn" id="tk-send-btn"><i data-lucide="send"></i>' +
        (XB.lang === "fa" ? "ارسال پیام" : "Send message") + "</button>" +
        '<button class="btn btn-primary" id="tk-save-btn"><i data-lucide="save"></i>' +
        (XB.lang === "fa" ? "ذخیره تغییرات" : "Save changes") + "</button></div>";

      var backdrop = XB.modal.open(html);
      var close = function () { backdrop.close(); };
      backdrop.querySelector("#tk-save-btn").addEventListener("click", function () {
        XB.api.supportUpdateTicket(ticketId, {
          status: $("tk-status").value,
          priority: $("tk-priority").value,
          assigned_agent_id: $("tk-assign").value.trim() || null
        }).then(function () {
          close();
          XB.toast(XB.lang === "fa" ? "تغییرات ذخیره شد" : "Ticket updated", "ok", "check");
          load();
        }).catch(function (error) { XB.toast(error.message, "err", "alert"); });
      });
      backdrop.querySelector("#tk-send-btn").addEventListener("click", function () {
        var body = $("tk-reply").value.trim();
        if (!body) return;
        XB.api.supportReplyTicket(ticketId, {
          body: body,
          is_internal_note: $("tk-internal").checked
        }).then(function () {
          close();
          XB.toast(XB.lang === "fa" ? "پیام ثبت شد" : "Message added", "ok", "send");
          load();
        }).catch(function (error) { XB.toast(error.message, "err", "alert"); });
      });
    }).catch(function (error) {
      XB.toast(error.message, "err", "alert");
    });
  }

  function bind() {
    $("sp-refresh").addEventListener("click", function () { state.page = 1; load(); });
    $("sp-search").addEventListener("input", function () { state.search = this.value; });
    $("sp-search").addEventListener("keydown", function (event) {
      if (event.key === "Enter") { state.page = 1; load(); }
    });
    $("sp-status").addEventListener("change", function () { state.status = this.value; state.page = 1; load(); });
    $("sp-priority").addEventListener("change", function () { state.priority = this.value; state.page = 1; load(); });
    if (XB.lang === "fa") {
      $("sp-title").textContent = "تیکت‌های پشتیبانی";
      $("sp-sub").textContent = "مدیریت درخواست‌های مشتریان: بررسی، پاسخ، ارجاع و حل.";
      $("sp-search").placeholder = "جستجوی کد / موضوع / مشتری…";
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    bind();
    load();
  });
})();
