/* =============================================================================
   VoxBooking AI — Customers CRM controller (assets/js/pages/customers.js)
============================================================================= */
(function () {
  "use strict";

  var XB = window.XB;
  var filters = { q: "", vip: false, page: 1, page_size: 12 };

  function $(id) { return document.getElementById(id); }

  function initials(name) {
    return name.split(/\s+/).map(function (part) { return part.charAt(0); })
      .slice(0, 2).join("").toUpperCase();
  }

  function load() {
    var tbody = $("customers-tbody");
    tbody.innerHTML = '<tr><td colspan="6"><div class="skeleton skeleton-line" style="width:66%"></div><div class="skeleton skeleton-line" style="width:48%"></div><div class="skeleton skeleton-line" style="width:58%"></div></td></tr>';
    XB.api.listCustomers({
      q: filters.q, vip: filters.vip ? "true" : "", page: filters.page, page_size: filters.page_size
    }).then(function (page) {
      if (!page.items.length) {
        tbody.innerHTML = '<tr><td colspan="6">' + XB.emptyState("users",
          XB.t("cust.none"),
          XB.lang === "fa" ? "جستجو را تغییر دهید یا مشتری جدید بسازید." : "Adjust your search or add a customer.") + "</td></tr>";
        $("customer-pagination").innerHTML = "";
        return;
      }
      tbody.innerHTML = page.items.map(function (row) {
        return "<tr>" +
          '<td><div class="flex"><div class="row-avatar">' + initials(row.name) + "</div>" +
          '<div><div class="cell-strong">' + XB.esc(row.name) + (row.vip ? ' <span class="tag vip">VIP</span>' : "") + "</div>" +
          (row.tags && row.tags.length ? '<div class="cell-muted">' + row.tags.map(function (tag) { return "#" + XB.esc(tag); }).join(" ") + "</div>" : "") +
          "</div></div></td>" +
          '<td><div>' + XB.esc(row.phone || "—") + "</div>" +
          '<div class="cell-muted">' + XB.esc(row.email || "") + "</div></td>" +
          '<td>' + (row.preferred_language === "fa" ? "فارسی" : "English") + "</td>" +
          '<td class="num">' + XB.num(row.id ? "…" : "…") + "</td>" +
          '<td class="cell-muted">' + XB.formatDate(row.created_at) + "</td>" +
          '<td><button class="btn btn-sm btn-ghost" data-view="' + row.id + '"><i data-lucide="eye"></i></button></td>' +
          "</tr>";
      }).join("");
      if (window.lucide) window.lucide.createIcons();
      // Fill bookings count lazily per visible row via detail API.
      page.items.forEach(function (row, index) {
        var cells = tbody.querySelectorAll("tr td:nth-child(4)");
        XB.api.getCustomer(row.id).then(function (detail) {
          if (cells[index]) cells[index].textContent = XB.num(detail.stats.reservations_total);
        }).catch(function () { /* keep placeholder */ });
      });
      tbody.querySelectorAll("[data-view]").forEach(function (button) {
        button.addEventListener("click", function () {
          openDetail(button.getAttribute("data-view"));
        });
      });
      var container = $("customer-pagination");
      if (page.pages > 1) {
        container.innerHTML =
          '<button class="btn btn-sm" id="cprev"' + (page.page <= 1 ? " disabled" : "") + "><i data-lucide=\"chevron-left\"></i></button>" +
          "<span>" + XB.num(page.page) + " / " + XB.num(page.pages) + " · " + XB.num(page.total) + "</span>" +
          '<button class="btn btn-sm" id="cnext"' + (page.page >= page.pages ? " disabled" : "") + "><i data-lucide=\"chevron-right\"></i></button>";
        if (window.lucide) window.lucide.createIcons();
        $("cprev").addEventListener("click", function () { filters.page--; load(); });
        $("cnext").addEventListener("click", function () { filters.page++; load(); });
      } else {
        container.innerHTML = "";
      }
    }).catch(function (error) {
      tbody.innerHTML = '<tr><td colspan="6">' + XB.errorState(error.message) + "</td></tr>";
    });
  }

  /* --------------------------------------------------------------- detail */
  function openDetail(id) {
    var modal = XB.modal.open(
      '<div class="modal-head"><i data-lucide="user-round"></i><h3>' + XB.t("cust.profile") + "</h3>" +
        '<button class="icon-btn modal-close"><i data-lucide="x"></i></button></div>' +
      '<div class="modal-body" id="customer-detail">' +
        '<div class="skeleton skeleton-line" style="width:70%"></div><div class="skeleton skeleton-line" style="width:55%"></div></div>'
    );

    XB.api.getCustomer(id).then(function (detail) {
      var langLabels = { en: "English", fa: "فارسی" };
      modal.querySelector("#customer-detail").innerHTML =
        '<div class="flex mb-2" style="gap:14px">' +
          '<div class="row-avatar" style="width:46px;height:46px;font-size:17px">' + initials(detail.name) + "</div>" +
          "<div><div class='cell-strong' style='font-size:16px'>" + XB.esc(detail.name) +
            (detail.vip ? ' <span class="tag vip">VIP</span>' : "") + "</div>" +
            '<div class="cell-muted">' + XB.esc(detail.phone || "—") + " · " + XB.esc(detail.email || "—") + "</div>" +
          "</div>" +
          '<button class="btn btn-sm" id="edit-customer" style="margin-inline-start:auto"><i data-lucide="pencil"></i>' + XB.t("common.edit") + "</button>" +
        "</div>" +
        '<div class="stat-grid mb-2">' +
          '<div class="stat-card" style="--stat-color:var(--accent)"><div class="stat-value">' + XB.num(detail.stats.reservations_total) + '</div><div class="stat-label">' + XB.t("res.title") + "</div></div>" +
          '<div class="stat-card" style="--stat-color:var(--green)"><div class="stat-value">' + XB.num(detail.stats.reservations_upcoming) + '</div><div class="stat-label">' + XB.t("dash.upcoming") + "</div></div>" +
          '<div class="stat-card" style="--stat-color:var(--violet)"><div class="stat-value">' + XB.num(detail.stats.conversations_total) + '</div><div class="stat-label">' + XB.t("an.total_conv") + "</div></div>" +
        "</div>" +
        '<dl class="kv mb-2">' +
          "<dt>" + XB.t("cust.col.lang") + "</dt><dd>" + (langLabels[detail.preferred_language] || detail.preferred_language) + "</dd>" +
          "<dt>Last visit</dt><dd>" + (detail.stats.last_visit_at ? XB.formatDateFull(detail.stats.last_visit_at) : "—") + "</dd>" +
          "<dt>Last interaction</dt><dd>" + XB.relative(detail.last_interaction_at) + "</dd>" +
        "</dl>" +
        '<h4 class="mb-1">' + XB.t("cust.reservations") + "</h4>" +
        (detail.reservations.length
          ? detail.reservations.slice(0, 5).map(function (row) {
              return '<div class="list-row"><div class="row-main"><div class="row-title">' + row.reference +
                ' <span class="muted small">· ' + XB.num(row.party_size) + " " + XB.t("common.guests") + "</span></div>" +
                '<div class="row-sub">' + XB.formatDateFull(row.reserved_at) + " · " + XB.formatTime(row.reserved_at) + "</div></div>" +
                XB.statusBadge(row.status) + "</div>";
            }).join("")
          : '<p class="muted small">—</p>') +
        '<h4 class="mt-2 mb-1">' + XB.t("cust.notes") + "</h4>" +
        '<div id="notes-list">' +
          (detail.notes.length
            ? detail.notes.map(function (note) {
                return '<div class="note-item"><div>' + XB.esc(note.body) + '</div>' +
                  '<div class="note-meta">' + note.author + " · " + XB.relative(note.created_at) + "</div></div>";
              }).join("")
            : '<p class="muted small">—</p>') +
        "</div>" +
        '<div class="flex mt-1"><input class="input" id="new-note" placeholder="' + XB.t("cust.add_note") + '">' +
          '<button class="btn btn-primary" id="add-note">' + XB.t("cust.add_note_btn") + "</button></div>" +
        '<h4 class="mt-2 mb-1">' + XB.t("cust.conversations") + "</h4>" +
        (detail.conversations.length
          ? detail.conversations.slice(0, 5).map(function (row) {
              return '<div class="list-row"><div class="row-main"><div class="row-title">' +
                (row.outcome || "—") + ' <span class="muted small">· ' + XB.num(row.message_count) + " messages</span></div>" +
                '<div class="row-sub">' + XB.formatDateTime(row.started_at) + " · " + (row.language === "fa" ? "فارسی" : "EN") + "</div></div></div>";
            }).join("")
          : '<p class="muted small">—</p>');

      if (window.lucide) window.lucide.createIcons();

      modal.querySelector("#add-note").addEventListener("click", function () {
        var input = modal.querySelector("#new-note");
        if (!input.value.trim()) return;
        XB.api.addCustomerNote(detail.id, input.value.trim(), "admin").then(function () {
          input.value = "";
          XB.toast(XB.t("cust.updated"), "success");
          var notesList = modal.querySelector("#notes-list");
          var first = notesList.querySelector(".note-item");
          var note = document.createElement("div");
          note.className = "note-item";
          note.innerHTML = "<div>" + XB.esc(input.value) + '</div><div class="note-meta">admin · ' +
            (XB.lang === "fa" ? "همین حالا" : "just now") + "</div>";
          notesList.insertBefore(note, first);
        }).catch(function (error) { XB.toast(error.message, "error"); });
      });

      modal.querySelector("#edit-customer").addEventListener("click", function () {
        modal.close();
        openForm(detail);
      });
    }).catch(function (error) {
      modal.querySelector("#customer-detail").innerHTML = XB.errorState(error.message);
    });
  }

  /* ---------------------------------------------------------------- form */
  function openForm(existing) {
    var isEdit = !!existing;
    var modal = XB.modal.open(
      '<div class="modal-head"><i data-lucide="user-plus"></i><h3>' +
        XB.t(isEdit ? "common.edit" : "cust.new") + "</h3>" +
        '<button class="icon-btn modal-close"><i data-lucide="x"></i></button></div>' +
      '<div class="modal-body">' +
        '<div class="field"><label>' + XB.t("cust.col.name") + '</label><input class="input" id="c-name"></div>' +
        '<div class="form-row">' +
          '<div class="field"><label>Phone</label><input class="input" id="c-phone"></div>' +
          '<div class="field"><label>Email</label><input class="input" id="c-email" type="email"></div>' +
        "</div>" +
        '<div class="form-row">' +
          '<div class="field"><label>' + XB.t("cust.col.lang") + '</label><select class="select" id="c-lang">' +
            '<option value="en">English</option><option value="fa">فارسی</option></select></div>' +
          '<div class="field"><label>Tags <span class="hint">(comma separated)</span></label><input class="input" id="c-tags" placeholder="vip, regular"></div>' +
        "</div>" +
        '<div class="field flex" style="gap:10px"><label class="switch"><input type="checkbox" id="c-vip"><span class="track"></span></label><label style="margin:0">' + XB.t("cust.vip") + "</label></div>" +
        '<div class="field"><label>Notes</label><textarea class="textarea" id="c-notes"></textarea></div>' +
        '<div class="error-state hidden" id="c-error"></div>' +
      "</div>" +
      '<div class="modal-foot"><button class="btn" data-close>' + XB.t("common.cancel") + "</button>" +
        '<button class="btn btn-primary" id="c-save">' + XB.t(isEdit ? "common.save" : "common.create") + "</button></div>"
    );

    if (isEdit) {
      $("c-name").value = existing.name || "";
      $("c-phone").value = existing.phone || "";
      $("c-email").value = existing.email || "";
      $("c-lang").value = existing.preferred_language || "en";
      $("c-vip").checked = !!existing.vip;
      $("c-notes").value = existing.notes || "";
    }

    modal.querySelector("#c-save").addEventListener("click", function () {
      var payload = {
        name: modal.querySelector("#c-name").value.trim(),
        phone: modal.querySelector("#c-phone").value.trim() || null,
        email: modal.querySelector("#c-email").value.trim() || null,
        preferred_language: modal.querySelector("#c-lang").value,
        vip: modal.querySelector("#c-vip").checked,
        notes: modal.querySelector("#c-notes").value,
        tags: modal.querySelector("#c-tags").value.split(",").map(function (tag) {
          return tag.trim();
        }).filter(Boolean)
      };
      var save = isEdit
        ? XB.api.updateCustomer(existing.id, payload)
        : XB.api.createCustomer(payload);
      save.then(function () {
        modal.close();
        XB.toast(XB.t(isEdit ? "cust.updated" : "cust.created"), "success");
        load();
      }).catch(function (error) {
        var box = modal.querySelector("#c-error");
        box.textContent = error.message;
        box.classList.remove("hidden");
      });
    });
  }

  /* ---------------------------------------------------------------- wire */
  document.addEventListener("DOMContentLoaded", function () {
    $("new-customer-btn").addEventListener("click", function () { openForm(null); });
    var debounce;
    $("customer-search").addEventListener("input", function (event) {
      clearTimeout(debounce);
      debounce = setTimeout(function () {
        filters.q = event.target.value.trim();
        filters.page = 1;
        load();
      }, 300);
    });
    $("vip-only").addEventListener("change", function (event) {
      filters.vip = event.target.checked;
      filters.page = 1;
      load();
    });
    load();
    document.addEventListener("xb:lang", load);
  });
})();
