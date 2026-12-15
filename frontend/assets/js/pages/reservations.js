/* =============================================================================
   VoxBooking AI — Reservations page controller (assets/js/pages/reservations.js)
   List/search/filter, create & edit with live availability picker, cancel,
   and a details view with the full booking history.
============================================================================= */
(function () {
  "use strict";

  var XB = window.XB;

  var filters = { q: "", status: "", date: "", page: 1, page_size: 12 };

  function $(id) { return document.getElementById(id); }

  /* ---------------------------------------------------------------- list */
  function load() {
    var tbody = $("reservations-tbody");
    tbody.innerHTML = '<tr><td colspan="6"><div class="skeleton skeleton-line" style="width:70%"></div><div class="skeleton skeleton-line" style="width:52%"></div><div class="skeleton skeleton-line" style="width:64%"></div></td></tr>';
    var params = {
      q: filters.q, status: filters.status, date: filters.date,
      page: filters.page, page_size: filters.page_size, sort: "reserved_at", order: "desc"
    };
    XB.api.listReservations(params).then(function (page) {
      if (!page.items.length) {
        tbody.innerHTML = '<tr><td colspan="6">' + XB.emptyState("calendar-x",
          XB.t("res.none"),
          XB.lang === "fa" ? "فیلترها را تغییر دهید یا رزرو جدید بسازید." : "Try different filters or create a new reservation.") + "</td></tr>";
        $("pagination").innerHTML = "";
        return;
      }
      tbody.innerHTML = page.items.map(function (row) {
        return "<tr>" +
          '<td class="cell-strong mono small">' + row.reference + "</td>" +
          '<td><div class="cell-strong">' + XB.esc(row.customer ? row.customer.name : "—") + "</div>" +
          '<div class="cell-muted">' + XB.esc(row.customer ? (row.customer.phone || row.customer.email || "") : "") + "</div></td>" +
          '<td class="num">' + XB.num(row.party_size) + "</td>" +
          "<td><div>" + XB.formatDateFull(row.reserved_at) + " · " + XB.formatTime(row.reserved_at) + "</div>" +
          '<div class="cell-muted small">' + (row.source === "voice_ai" ? "Voice AI" : row.source === "demo_seed" ? "Demo seed" : "Manual") + "</div></td>" +
          "<td>" + XB.statusBadge(row.status) + "</td>" +
          '<td><div class="table-actions">' +
            '<button class="btn btn-sm btn-ghost" data-action="view" data-id="' + row.reference + '"><i data-lucide="eye"></i></button>' +
            (row.status !== "cancelled" && row.status !== "completed"
              ? '<button class="btn btn-sm btn-ghost" data-action="edit" data-id="' + row.reference + '"><i data-lucide="pencil"></i></button>' +
                '<button class="btn btn-sm btn-danger" data-action="cancel" data-id="' + row.reference + '"><i data-lucide="calendar-x"></i></button>'
              : "") +
          "</div></td></tr>";
      }).join("");
      if (window.lucide) window.lucide.createIcons();
      renderPagination(page);
      tbody.querySelectorAll("[data-action]").forEach(function (button) {
        button.addEventListener("click", function () {
          var id = button.getAttribute("data-id");
          var action = button.getAttribute("data-action");
          if (action === "view") openDetails(id);
          if (action === "edit") openForm(id);
          if (action === "cancel") openCancel(id);
        });
      });
    }).catch(function (error) {
      $("reservations-container").innerHTML = XB.errorState(error.message);
    });
  }

  function renderPagination(page) {
    var container = $("pagination");
    if (page.pages <= 1) { container.innerHTML = ""; return; }
    container.innerHTML =
      '<button class="btn btn-sm" id="prev-page"' + (page.page <= 1 ? " disabled" : "") + '><i data-lucide="chevron-left"></i></button>' +
      "<span>" + XB.num(page.page) + " / " + XB.num(page.pages) + " · " + XB.num(page.total) + "</span>" +
      '<button class="btn btn-sm" id="next-page"' + (page.page >= page.pages ? " disabled" : "") + '><i data-lucide="chevron-right"></i></button>';
    if (window.lucide) window.lucide.createIcons();
    var prev = $("prev-page"), next = $("next-page");
    if (prev) prev.addEventListener("click", function () { filters.page--; load(); });
    if (next) next.addEventListener("click", function () { filters.page++; load(); });
  }

  /* ---------------------------------------------------------- availability */
  function slotPicker(selectedDate, partySize, selectedTime, container, onPick) {
    container.innerHTML = '<div class="skeleton skeleton-line" style="width:80%"></div>';
    XB.api.availability(selectedDate, partySize || 2).then(function (response) {
      var slots = response.slots || [];
      if (!slots.length) {
        container.innerHTML = '<p class="muted small">' +
          (XB.lang === "fa" ? "این روز تعطیل است." : "Closed on this day.") + "</p>";
        return;
      }
      container.innerHTML = '<div style="display:flex;flex-wrap:wrap;gap:8px">' +
        slots.map(function (slot) {
          var selected = slot.local_time === selectedTime ? "btn-primary" : "";
          var disabled = slot.available ? "" : "disabled";
          var title = slot.reason || "";
          return '<button class="btn btn-sm ' + selected + '" ' + disabled +
            ' data-slot="' + slot.local_time + '" title="' + XB.esc(title) + '">' +
            (XB.lang === "fa" ? XB.faDigits(slot.local_time) : slot.local_time) + "</button>";
        }).join("") + "</div>";
      container.querySelectorAll("[data-slot]").forEach(function (button) {
        button.addEventListener("click", function () {
          container.querySelectorAll("[data-slot]").forEach(function (other) {
            other.classList.remove("btn-primary");
          });
          button.classList.add("btn-primary");
          onPick(button.getAttribute("data-slot"));
        });
      });
    });
  }

  function localDateTime(date, time) {
    return date + "T" + time + ":00";
  }

  /* -------------------------------------------------------------- forms */
  function openForm(refOrId) {
    var isEdit = !!refOrId;
    var existing = null;
    var formHtml =
      '<div class="modal-head"><i data-lucide="calendar-check"></i>' +
        "<h3>" + XB.t(isEdit ? "res.edit_title" : "res.new_title") + "</h3>" +
        '<button class="icon-btn modal-close"><i data-lucide="x"></i></button></div>' +
      '<div class="modal-body">' +
        '<div class="field"><label>' + XB.t("cust.col.name") + '</label><input class="input" id="f-name" placeholder="' +
          (XB.lang === "fa" ? "نام مشتری" : "Customer full name") + '"></div>' +
        '<div class="form-row">' +
          '<div class="field"><label>Phone</label><input class="input" id="f-phone" placeholder="+1 555 000 0000"></div>' +
          '<div class="field"><label>Email</label><input class="input" id="f-email" type="email" placeholder="name@example.com"></div>' +
        "</div>" +
        '<div class="form-row">' +
          '<div class="field"><label>' + XB.t("res.col.party") + '</label><input class="input" id="f-party" type="number" min="1" max="12" value="2"></div>' +
          '<div class="field"><label>' + XB.t("res.filter_date") + '</label><input class="input" id="f-date" type="date"></div>' +
        "</div>" +
        '<div class="field"><label>' + (XB.lang === "fa" ? "انتخاب ساعت (ظرفیت زنده)" : "Time slot (live availability)") + '</label><div id="f-slots"></div></div>' +
        '<div class="field"><label>' + (XB.lang === "fa" ? "درخواست ویژه" : "Special requests") + '</label><textarea class="textarea" id="f-notes"></textarea></div>' +
        '<div class="error-state hidden" id="f-error"></div>' +
      "</div>" +
      '<div class="modal-foot">' +
        '<button class="btn" data-close>' + XB.t("common.cancel") + "</button>" +
        '<button class="btn btn-primary" id="f-save">' + XB.t(isEdit ? "common.save" : "common.create") + "</button>" +
      "</div>";

    var modal = XB.modal.open(formHtml);
    var pickedTime = null;

    function refreshSlots() {
      var date = $("f-date").value;
      var party = +$("f-party").value || 2;
      if (!date) { $("f-slots").innerHTML = ""; return; }
      slotPicker(date, party, pickedTime, $("f-slots"), function (time) { pickedTime = time; });
    }

    $("f-date").value = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
    $("f-date").addEventListener("change", function () { pickedTime = null; refreshSlots(); });
    $("f-party").addEventListener("change", function () { pickedTime = null; refreshSlots(); });

    if (isEdit) {
      XB.api.getReservation(refOrId).then(function (row) {
        existing = row;
        $("f-name").value = row.customer ? row.customer.name : "";
        $("f-phone").value = row.customer ? row.customer.phone || "" : "";
        $("f-email").value = row.customer ? row.customer.email || "" : "";
        $("f-party").value = row.party_size;
        $("f-date").value = row.reserved_at.slice(0, 10);
        $("f-notes").value = row.special_requests || "";
        pickedTime = row.reserved_at.slice(11, 16);
        refreshSlots();
      }).catch(function (error) { XB.toast(error.message, "error"); });
    } else {
      refreshSlots();
    }

    modal.querySelector("#f-save").addEventListener("click", function () {
      var saveButton = modal.querySelector("#f-save");
      saveButton.disabled = true;
      var payload = {
        party_size: +$("f-party").value || 2,
        reserved_at: localDateTime($("f-date").value, pickedTime || "19:00"),
        special_requests: $("f-notes").value,
        occasion: "",
        source: "manual"
      };
      var customer = {
        name: $("f-name").value.trim(),
        phone: $("f-phone").value.trim() || null,
        email: $("f-email").value.trim() || null
      };
      var done = function () {
        modal.close();
        XB.toast(XB.t(isEdit ? "res.updated" : "res.created"), "success");
        load();
      };
      var fail = function (error) {
        saveButton.disabled = false;
        var box = $("f-error");
        box.textContent = error.message;
        box.classList.remove("hidden");
      };

      if (isEdit) {
        if (customer.name || customer.phone) payload.customer = customer;
        XB.api.updateReservation(refOrId, payload).then(done).catch(fail);
      } else {
        payload.customer = customer;
        XB.api.createReservation(payload).then(done).catch(fail);
      }
    });
  }

  function openCancel(refOrId) {
    var modal = XB.modal.open(
      '<div class="modal-head"><i data-lucide="calendar-x" style="color:var(--red)"></i>' +
        "<h3>" + XB.t("res.cancel_confirm") + "</h3>" +
        '<button class="icon-btn modal-close"><i data-lucide="x"></i></button></div>' +
      '<div class="modal-body"><div class="field"><label>' + XB.t("res.cancel_reason") + '</label>' +
        '<input class="input" id="cancel-reason"></div></div>' +
      '<div class="modal-foot"><button class="btn" data-close>' + XB.t("common.cancel") + "</button>" +
        '<button class="btn btn-danger" id="confirm-cancel">' + XB.t("common.confirm") + "</button></div>"
    );
    modal.querySelector("#confirm-cancel").addEventListener("click", function () {
      XB.api.cancelReservation(refOrId, modal.querySelector("#cancel-reason").value).then(function () {
        modal.close();
        XB.toast(XB.t("res.cancelled"), "success");
        load();
      }).catch(function (error) { XB.toast(error.message, "error"); });
    });
  }

  function openDetails(refOrId) {
    var modal = XB.modal.open(
      '<div class="modal-head"><i data-lucide="receipt-text"></i><h3>' + XB.t("res.details") + "</h3>" +
        '<button class="icon-btn modal-close"><i data-lucide="x"></i></button></div>' +
      '<div class="modal-body"><div id="details-body"><div class="skeleton skeleton-line" style="width:70%"></div>' +
        '<div class="skeleton skeleton-line" style="width:56%"></div></div></div>'
    );
    Promise.all([
      XB.api.getReservation(refOrId),
      XB.api.reservationHistory(refOrId)
    ]).then(function (results) {
      var row = results[0];
      var history = results[1];
      modal.querySelector("#details-body").innerHTML =
        '<dl class="kv mb-2">' +
          "<dt>Reference</dt><dd class='mono'>" + row.reference + "</dd>" +
          "<dt>" + XB.t("cust.col.name") + "</dt><dd>" + XB.esc(row.customer ? row.customer.name : "—") + "</dd>" +
          "<dt>Contact</dt><dd>" + XB.esc(row.customer ? (row.customer.phone || row.customer.email) : "—") + "</dd>" +
          "<dt>" + XB.t("res.col.party") + "</dt><dd>" + XB.num(row.party_size) + "</dd>" +
          "<dt>" + XB.t("res.col.when") + "</dt><dd>" + XB.formatDateFull(row.reserved_at) + " · " + XB.formatTime(row.reserved_at) + "</dd>" +
          "<dt>" + XB.t("res.col.status") + "</dt><dd>" + XB.statusBadge(row.status) + "</dd>" +
          "<dt>Requests</dt><dd>" + XB.esc(row.special_requests || "—") + "</dd>" +
        "</dl>" +
        '<h4 class="mb-1">' + XB.t("res.history") + "</h4>" +
        history.map(function (entry) {
          return '<div class="list-row"><div class="stat-icon" style="width:28px;height:28px;margin:0">' +
            '<i data-lucide="' + (entry.action === "cancelled" ? "calendar-x" : entry.action === "updated" ? "pencil" : "plus") + '"></i></div>' +
            '<div class="row-main"><div class="row-title" style="font-weight:520">' + entry.action +
            ' <span class="muted small">by ' + entry.actor + "</span></div>" +
            '<div class="row-sub">' + XB.formatDateTime(entry.created_at) + "</div></div></div>";
        }).join("");
      if (window.lucide) window.lucide.createIcons();
    }).catch(function (error) {
      modal.querySelector("#details-body").innerHTML = XB.errorState(error.message);
    });
  }

  /* ---------------------------------------------------------------- wire */
  document.addEventListener("DOMContentLoaded", function () {
    $("new-reservation-btn").addEventListener("click", function () { openForm(null); });
    var debounce;
    $("search-input").addEventListener("input", function (event) {
      clearTimeout(debounce);
      debounce = setTimeout(function () {
        filters.q = event.target.value.trim();
        filters.page = 1;
        load();
      }, 300);
    });
    $("status-filter").addEventListener("change", function (event) {
      filters.status = event.target.value;
      filters.page = 1;
      load();
    });
    $("date-filter").addEventListener("change", function (event) {
      filters.date = event.target.value;
      filters.page = 1;
      load();
    });
    $("clear-filters").addEventListener("click", function () {
      filters = { q: "", status: "", date: "", page: 1, page_size: 12 };
      $("search-input").value = "";
      $("status-filter").value = "";
      $("date-filter").value = "";
      load();
    });
    load();
    document.addEventListener("xb:lang", load);
  });
})();
