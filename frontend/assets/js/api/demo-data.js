/* =============================================================================
   VoxBooking AI — Demo Mode data engine (assets/js/api/demo-data.js)
   A complete, honest in-browser backend: seeded customers, reservations and
   conversations persisted in localStorage, with the same booking rules as the
   FastAPI service (opening hours, notice, capacity, duplicate protection).
   Everything this produces is clearly labelled as demo data in the UI.
============================================================================= */
(function () {
  "use strict";

  var STORAGE_KEY = "voxbooking_demo_v1";
  var SESSION_KEY = "voxbooking_demo_session";

  /* ------------------------------------------------------------- helpers */
  function pad(n) { return n < 10 ? "0" + n : String(n); }
  function dateKey(d) { return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()); }
  function parseDate(key) {
    var parts = key.split("-");
    return new Date(+parts[0], +parts[1] - 1, +parts[2]);
  }
  function today() { return dateKey(new Date()); }
  function addDays(key, days) {
    var d = parseDate(key);
    d.setDate(d.getDate() + days);
    return dateKey(d);
  }
  function weekdayName(key) {
    return ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"][parseDate(key).getDay()];
  }
  function toMinutes(hhmm) {
    var parts = hhmm.split(":");
    return +parts[0] * 60 + +parts[1];
  }
  function fromMinutes(mins) { return pad(Math.floor(mins / 60)) + ":" + pad(mins % 60); }
  function nowIso() { return new Date().toISOString(); }
  function uid(prefix) {
    return prefix + "_" + Math.random().toString(36).slice(2, 10);
  }
  function makeReference() {
    var alphabet = "23456789ABCDEFGHJKMNPQRSTUVWXYZ";
    var body = "";
    for (var i = 0; i < 6; i++) body += alphabet[Math.floor(Math.random() * alphabet.length)];
    return "VX-" + body;
  }
  function activeStatuses() { return ["pending", "confirmed", "seated"]; }

  function error(code, message) {
    var e = new Error(message);
    e.code = code;
    return e;
  }

  /* --------------------------------------------------------- seed data -- */
  var DEFAULT_HOURS = {
    monday: { open: "17:00", close: "23:00", closed: false },
    tuesday: { open: "17:00", close: "23:00", closed: false },
    wednesday: { open: "17:00", close: "23:00", closed: false },
    thursday: { open: "17:00", close: "23:00", closed: false },
    friday: { open: "17:00", close: "23:30", closed: false },
    saturday: { open: "12:00", close: "23:30", closed: false },
    sunday: { open: "00:00", close: "00:00", closed: true }
  };

  var SEED_CUSTOMERS = [
    { name: "Sara Mousavi", phone: "+15552340101", email: "sara.mousavi@example.com", lang: "fa", vip: true, tags: ["vip", "regular"] },
    { name: "James Carter", phone: "+15552340102", email: "james.carter@example.com", lang: "en", vip: false, tags: ["regular"] },
    { name: "Lena Hoffman", phone: "+15552340103", email: "lena.hoffman@example.com", lang: "en", vip: false, tags: [] },
    { name: "Omar Farouk", phone: "+15552340104", email: "omar.farouk@example.com", lang: "en", vip: false, tags: ["birthday"] },
    { name: "Emily Chen", phone: "+15552340105", email: "emily.chen@example.com", lang: "en", vip: true, tags: ["vip"] },
    { name: "Daniel Novak", phone: "+15552340106", email: "daniel.novak@example.com", lang: "en", vip: false, tags: [] },
    { name: "Priya Raman", phone: "+15552340107", email: "priya.raman@example.com", lang: "en", vip: false, tags: ["vegetarian"] },
    { name: "Marco Rossi", phone: "+15552340108", email: "marco.rossi@example.com", lang: "en", vip: false, tags: [] },
    { name: "نیلوفر احمدی", phone: "+15552340109", email: "niloofar.ahmadi@example.com", lang: "fa", vip: false, tags: [] },
    { name: "رضا محمدی", phone: "+15552340110", email: "reza.mohammadi@example.com", lang: "fa", vip: false, tags: ["regular"] },
    { name: "سمیرا کاظمی", phone: "+15552340111", email: "samira.kazemi@example.com", lang: "fa", vip: true, tags: ["vip"] },
    { name: "Ava Thompson", phone: "+15552340112", email: "ava.thompson@example.com", lang: "en", vip: false, tags: [] }
  ];

  var CONV_SAMPLES_EN = [
    ["Hi, I'd like to book a table for four people tomorrow at 7 PM.",
     "Great news — 7:00 PM tomorrow is available for a party of 4. May I have your name?",
     "My name is James Carter, phone +15552340102.",
     "Let me confirm: a table for 4 tomorrow at 7:00 PM under James Carter. Shall I book it?",
     "Yes please, book it!"],
    ["Do you have any availability for Saturday evening?",
     "I have 6:30, 7:00 and 8:30 PM open for Saturday. Which works for you?",
     "8:30 works.",
     "Perfect — may I have your name and a contact number?"],
    ["What time do you open on weekdays?",
     "We're open Monday to Friday from 5:00 PM. Saturday brunch starts at noon."],
    ["I need to cancel my reservation, reference VX-K4P7RW.",
     "Just to confirm, cancelling VX-K4P7RW — 2 guests Friday 7:00 PM. Is that right?",
     "Yes, cancel it please.",
     "Your reservation has been cancelled. We hope to see you another time!"]
  ];
  var CONV_SAMPLES_FA = [
    ["سلام، برای فردا ساعت ۸ شب یه میز برای ۴ نفر میخوام رزرو کنم.",
     "خبر خوب — فردا ساعت ۲۰:۰۰ برای ۴ نفر ظرفیت داریم. لطفاً نامتان را بفرمایید.",
     "اسمم رضا محمدی و شماره‌ام ۰۹۱۲۳۴۵۶۷۸۹.",
     "رزرو شما تأیید شد. کد رزرو شما VX-M8TQD3 است. منتظر دیدارتان هستیم!"],
    ["ساعت کاری شما چیست؟",
     "شنبه تا پنجشنبه از ساعت ۱۷:۰۰ باز هستیم، جمعه‌ها از ظهر."],
    ["می‌خوام رزروم رو تغییر بدم به ۶ نفر.",
     "تأیید تغییر: رزرو به ۶ نفر تغییر می‌کند. اعمال کنم؟",
     "بله، تأیید می‌کنم."]
  ];

  var DEFAULT_SETTINGS = {
    assistantName: "Nova",
    assistantPersona: "",
    voiceId: "",
    openingHours: DEFAULT_HOURS,
    slotIntervalMinutes: 30,
    defaultDurationMinutes: 90,
    minPartySize: 1,
    maxPartySize: 12,
    maxDaysAhead: 60,
    minNoticeMinutes: 60,
    cancellationCutoffHours: 2,
    capacityPerSlot: 6,
    defaultLanguage: "en",
    supportedLanguages: ["en", "fa"],
    aiConfig: { greetingStyle: "professional", confirmBeforeBooking: true }
  };

  /* ------------------------------------------------------------- storage */
  function load() {
    try {
      var raw = localStorage.getItem(STORAGE_KEY);
      if (raw) return JSON.parse(raw);
    } catch (e) { /* corrupted store → reseed */ }
    var seeded = buildSeed();
    persist(seeded);
    return seeded;
  }

  function persist(data) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
  }

  function reset() {
    localStorage.removeItem(STORAGE_KEY);
    localStorage.removeItem(SESSION_KEY);
    return buildSeed();
  }

  /* ---------------------------------------------------------------- seed */
  function buildSeed() {
    var data = {
      seededAt: nowIso(),
      business: {
        name: "VoxBooking Demo Restaurant",
        industry: "restaurant",
        email: "reservations@voxbooking.example",
        phone: "+1 (555) 010-2030",
        address: "128 Harbor Avenue, Suite 4",
        settings: JSON.parse(JSON.stringify(DEFAULT_SETTINGS))
      },
      customers: [],
      reservations: [],
      conversations: [],
      notes: [],
      activity: []
    };

    SEED_CUSTOMERS.forEach(function (spec, index) {
      data.customers.push({
        id: "c_" + (index + 1),
        name: spec.name,
        phone: spec.phone,
        email: spec.email,
        preferredLanguage: spec.lang,
        vip: spec.vip,
        tags: spec.tags,
        notes: "",
        createdAt: new Date(Date.now() - (60 - index) * 86400000).toISOString(),
        lastInteractionAt: new Date(Date.now() - Math.floor(Math.random() * 15) * 86400000).toISOString()
      });
    });

    // Reservations: past 21 days → future 12 days (Sunday closed).
    var statusesPast = ["completed", "completed", "completed", "completed", "no_show", "cancelled"];
    var statusesFuture = ["confirmed", "confirmed", "confirmed", "confirmed", "pending", "cancelled"];
    var counter = 1;
    for (var offset = -21; offset <= 12; offset++) {
      var day = addDays(today(), offset);
      if (weekdayName(day) === "sunday") continue;
      var count = 1 + Math.floor(Math.random() * 3);
      for (var n = 0; n < count; n++) {
        var customer = data.customers[Math.floor(Math.random() * data.customers.length)];
        var hour = [17, 18, 19, 20, 21][Math.floor(Math.random() * 5)];
        var minute = [0, 30][Math.floor(Math.random() * 2)];
        var status = offset < 0
          ? statusesPast[Math.floor(Math.random() * statusesPast.length)]
          : statusesFuture[Math.floor(Math.random() * statusesFuture.length)];
        var reservedLocal = day + "T" + pad(hour) + ":" + pad(minute) + ":00";
        data.reservations.push({
          id: "r_" + counter,
          reference: makeReference() + counter,
          customerId: customer.id,
          partySize: [2, 2, 3, 4, 4, 5, 6, 8][Math.floor(Math.random() * 8)],
          reservedAtLocal: reservedLocal,
          durationMinutes: 90,
          status: status,
          source: "demo_seed",
          occasion: "",
          specialRequests: Math.random() < 0.2 ? "Window table preferred" : "",
          history: [{
            actor: "system", action: "created",
            detail: { note: "demo seed" },
            createdAt: new Date().toISOString()
          }],
          createdAt: new Date().toISOString()
        });
        counter++;
      }
    }

    // Conversations with realistic messages.
    for (var convIndex = 0; convIndex < 18; convIndex++) {
      var isFa = convIndex % 3 === 2;
      var samples = isFa ? CONV_SAMPLES_FA : CONV_SAMPLES_EN;
      var script = samples[convIndex % samples.length];
      var startedAt = new Date(Date.now() - Math.floor(Math.random() * 13 + 0.2) * 86400000
        - Math.floor(Math.random() * 8) * 3600000);
      var outcome = convIndex % 5 === 3 ? "information" : "booking_created";
      var conversation = {
        id: "conv_" + convIndex,
        sessionId: "seed_" + convIndex,
        language: isFa ? "fa" : "en",
        mode: Math.random() < 0.7 ? "demo" : "live",
        status: "completed",
        outcome: outcome,
        customerId: data.customers[convIndex % data.customers.length].id,
        startedAt: startedAt.toISOString(),
        endedAt: new Date(startedAt.getTime() + (120 + Math.floor(Math.random() * 380)) * 1000).toISOString(),
        durationSeconds: 120 + Math.floor(Math.random() * 380),
        messageCount: script.length,
        messages: []
      };
      script.forEach(function (content, seq) {
        conversation.messages.push({
          id: conversation.id + "_m" + seq,
          role: seq % 2 === 0 ? "user" : "assistant",
          content: content,
          language: conversation.language,
          latencyMs: seq % 2 === 1 ? 500 + Math.floor(Math.random() * 900) : null,
          sequence: seq,
          createdAt: new Date(startedAt.getTime() + seq * 20000).toISOString()
        });
      });
      data.conversations.push(conversation);
    }

    // Activity feed.
    var activityTemplates = [
      ["booking", "reservation_created", "Demo reservation created via voice assistant"],
      ["conversation", "conversation_completed", "Voice conversation completed (demo)"],
      ["crm", "customer_note_added", "CRM note added by assistant"],
      ["booking", "reservation_cancelled", "Demo reservation cancelled by customer"],
      ["system", "demo_seeded", "Demo dataset initialised in this browser"]
    ];
    for (var act = 0; act < 12; act++) {
      var template = activityTemplates[act % activityTemplates.length];
      data.activity.push({
        id: "a_" + act,
        category: template[0],
        action: template[1],
        summary: template[2],
        actorType: act % 4 === 0 ? "system" : "ai",
        createdAt: new Date(Date.now() - act * 5400000).toISOString()
      });
    }
    return data;
  }

  /* ------------------------------------------------------- projections -- */
  function customerBrief(data, id) {
    var customer = data.customers.find(function (c) { return c.id === id; });
    if (!customer) return null;
    return {
      id: customer.id, name: customer.name, phone: customer.phone,
      email: customer.email, vip: customer.vip, preferredLanguage: customer.preferredLanguage
    };
  }

  function reservationView(data, reservation) {
    return {
      id: reservation.id,
      reference: reservation.reference,
      party_size: reservation.partySize,
      reserved_at: reservation.reservedAtLocal,
      duration_minutes: reservation.durationMinutes,
      status: reservation.status,
      source: reservation.source,
      occasion: reservation.occasion || null,
      special_requests: reservation.specialRequests || null,
      created_at: reservation.createdAt,
      cancelled_at: reservation.cancelledAt || null,
      cancellation_reason: reservation.cancellationReason || null,
      customer: customerBrief(data, reservation.customerId)
    };
  }

  function reservationByRefOrId(data, refOrId) {
    return data.reservations.find(function (r) {
      return r.id === refOrId || r.reference.toUpperCase() === String(refOrId).toUpperCase();
    });
  }

  function pushHistory(reservation, actor, action, detail) {
    reservation.history.push({ actor: actor, action: action, detail: detail || {}, createdAt: nowIso() });
  }

  function pushActivity(data, category, action, summary) {
    data.activity.unshift({
      id: uid("a"), category: category, action: action,
      summary: summary, actorType: "ai", createdAt: nowIso()
    });
    data.activity = data.activity.slice(0, 60);
  }

  function overlaps(startA, durA, startB, durB) {
    var aStart = new Date(startA).getTime();
    var aEnd = aStart + durA * 60000;
    var bStart = new Date(startB).getTime();
    var bEnd = bStart + durB * 60000;
    return aStart < bEnd && aEnd > bStart;
  }

  function slotLoad(data, startLocal, duration) {
    return data.reservations.filter(function (r) {
      return activeStatuses().indexOf(r.status) !== -1 &&
        overlaps(startLocal, duration, r.reservedAtLocal, r.durationMinutes);
    }).length;
  }

  function validateBookingWindow(data, reservedAtLocal, partySize, duration) {
    var settings = data.business.settings;
    var start = new Date(reservedAtLocal);
    if (isNaN(start.getTime())) throw error("invalid_date", "invalid reservation date/time");
    var minutes = start.getHours() * 60 + start.getMinutes();
    if (minutes % settings.slotIntervalMinutes !== 0) {
      throw error("slot_alignment", "start times align to a " + settings.slotIntervalMinutes + "-minute grid");
    }
    if (partySize < settings.minPartySize || partySize > settings.maxPartySize) {
      throw error("party_size_out_of_range",
        "party size must be between " + settings.minPartySize + " and " + settings.maxPartySize);
    }
    var day = weekdayName(dateKey(start));
    var hours = settings.openingHours[day];
    if (!hours || hours.closed) throw error("outside_opening_hours", "the business is closed that day");
    var startMins = toMinutes(hours.open);
    var closeMins = toMinutes(hours.close);
    if (minutes < startMins || minutes + duration > closeMins) {
      throw error("outside_opening_hours",
        "opening hours are " + hours.open + "–" + hours.close + " on " + day);
    }
    var now = Date.now();
    if (start.getTime() < now + settings.minNoticeMinutes * 60000) {
      throw error("insufficient_notice",
        "reservations need at least " + settings.minNoticeMinutes + " minutes of notice");
    }
    if (dateKey(start).valueOf() > addDays(today(), settings.maxDaysAhead).valueOf()) {
      throw error("too_far_ahead", "bookings open up to " + settings.maxDaysAhead + " days ahead");
    }
  }

  function resolveCustomer(data, customerPayload) {
    if (!customerPayload || (!customerPayload.phone && !customerPayload.email)) {
      throw error("invalid_customer", "a phone number or email is required");
    }
    var existing = data.customers.find(function (c) {
      return (customerPayload.phone && c.phone === customerPayload.phone) ||
        (customerPayload.email && c.email && c.email.toLowerCase() === String(customerPayload.email).toLowerCase());
    });
    if (existing) return existing;
    var customer = {
      id: uid("c"),
      name: customerPayload.name || "Guest",
      phone: customerPayload.phone || null,
      email: customerPayload.email || null,
      preferredLanguage: customerPayload.preferredLanguage || "en",
      vip: false, tags: [], notes: "",
      createdAt: nowIso(), lastInteractionAt: nowIso()
    };
    data.customers.push(customer);
    return customer;
  }

  function checkDuplicate(data, customerId, reservedAtLocal, excludeId) {
    var start = new Date(reservedAtLocal).getTime();
    return data.reservations.find(function (r) {
      if (r.status === "cancelled" || r.id === excludeId) return false;
      if (r.customerId !== customerId) return false;
      var diff = Math.abs(new Date(r.reservedAtLocal).getTime() - start);
      return diff < 90 * 60000;
    });
  }

  /* ====================================================== public API === */
  var demo = {

    reset: function () { reset(); },

    isSeeded: function () {
      return !!localStorage.getItem(STORAGE_KEY);
    },

    /* ------------------------------------------------------ reservations */
    listReservations: function (filters) {
      var data = load();
      var rows = data.reservations.map(function (r) { return reservationView(data, r); });
      if (filters.status) {
        var wanted = String(filters.status).split(",");
        rows = rows.filter(function (r) { return wanted.indexOf(r.status) !== -1; });
      }
      if (filters.customer_id) {
        rows = rows.filter(function (r) { return r.customer && r.customer.id === filters.customer_id; });
      }
      if (filters.date_from) rows = rows.filter(function (r) { return r.reserved_at.slice(0, 10) >= filters.date_from; });
      if (filters.date_to) rows = rows.filter(function (r) { return r.reserved_at.slice(0, 10) <= filters.date_to; });
      if (filters.upcoming === "true" || filters.upcoming === true) {
        rows = rows.filter(function (r) { return new Date(r.reserved_at) >= new Date(); });
      }
      if (filters.q) {
        var needle = String(filters.q).toLowerCase();
        rows = rows.filter(function (r) {
          return r.reference.toLowerCase().indexOf(needle) !== -1 ||
            (r.customer && r.customer.name.toLowerCase().indexOf(needle) !== -1) ||
            (r.customer && r.customer.phone && r.customer.phone.indexOf(needle) !== -1);
        });
      }
      var sortKey = filters.sort || "reserved_at";
      var dir = filters.order === "desc" ? -1 : 1;
      rows.sort(function (a, b) {
        return a[sortKey] < b[sortKey] ? -dir : a[sortKey] > b[sortKey] ? dir : 0;
      });
      var total = rows.length;
      var page = +filters.page || 1;
      var size = +filters.page_size || 25;
      return {
        items: rows.slice((page - 1) * size, page * size),
        total: total, page: page, page_size: size,
        pages: Math.ceil(total / size)
      };
    },

    getReservation: function (refOrId) {
      var data = load();
      var row = reservationByRefOrId(data, refOrId);
      if (!row) throw error("reservation_not_found", "reservation does not exist");
      return reservationView(data, row);
    },

    availability: function (date, partySize, durationMinutes) {
      var data = load();
      var settings = data.business.settings;
      var duration = durationMinutes || settings.defaultDurationMinutes;
      var day = weekdayName(date);
      var hours = settings.openingHours[day];
      var slots = [];
      if (hours && !hours.closed) {
        var cursor = toMinutes(hours.open);
        var close = toMinutes(hours.close);
        while (cursor + duration <= close) {
          var hhmm = fromMinutes(cursor);
          var startLocal = date + "T" + hhmm + ":00";
          var loadCount = slotLoad(data, startLocal, duration);
          var remaining = Math.max(settings.capacityPerSlot - loadCount, 0);
          var isFuture = new Date(startLocal).getTime() >= Date.now() + settings.minNoticeMinutes * 60000;
          slots.push({
            local_time: hhmm,
            time: startLocal,
            available: remaining > 0 && isFuture,
            remaining_capacity: remaining,
            reason: remaining > 0 ? (isFuture ? null : "too soon") : "fully booked"
          });
          cursor += settings.slotIntervalMinutes;
        }
      }
      return {
        date: date, business_timezone: "browser-local",
        party_size: partySize, duration_minutes: duration, slots: slots
      };
    },

    createReservation: function (payload) {
      var data = load();
      var settings = data.business.settings;
      var duration = payload.duration_minutes || settings.defaultDurationMinutes;
      validateBookingWindow(data, payload.reserved_at, payload.party_size, duration);
      var customer = payload.customer_id
        ? data.customers.find(function (c) { return c.id === payload.customer_id; })
        : resolveCustomer(data, payload.customer);
      if (!customer) throw error("customer_not_found", "customer does not exist");
      var duplicate = checkDuplicate(data, customer.id, payload.reserved_at, null);
      if (duplicate) {
        throw error("duplicate_booking",
          "this customer already has a reservation near that time (" + duplicate.reference + ")");
      }
      if (slotLoad(data, payload.reserved_at, duration) >= settings.capacityPerSlot) {
        throw error("slot_unavailable", "the requested time is fully booked");
      }
      var reservation = {
        id: uid("r"),
        reference: makeReference(),
        customerId: customer.id,
        partySize: payload.party_size,
        reservedAtLocal: payload.reserved_at,
        durationMinutes: duration,
        status: payload.source === "voice_ai" ? "confirmed" : (payload.status || "pending"),
        source: payload.source || "api",
        occasion: payload.occasion || "",
        specialRequests: payload.special_requests || "",
        history: [],
        createdAt: nowIso()
      };
      pushHistory(reservation, "admin", "created", { reference: reservation.reference });
      data.reservations.push(reservation);
      customer.lastInteractionAt = nowIso();
      pushActivity(data, "booking", "reservation_created",
        "Reservation " + reservation.reference + " created for " + partySizeLabel(payload.party_size));
      persist(data);
      return reservationView(data, reservation);
    },

    updateReservation: function (refOrId, payload) {
      var data = load();
      var row = reservationByRefOrId(data, refOrId);
      if (!row) throw error("reservation_not_found", "reservation does not exist");
      var changes = {};
      if (payload.party_size !== undefined && payload.party_size !== null) changes.partySize = payload.party_size;
      if (payload.reserved_at) changes.reservedAtLocal = payload.reserved_at;
      if (payload.special_requests !== undefined) changes.specialRequests = payload.special_requests;
      if (payload.occasion !== undefined) changes.occasion = payload.occasion;
      if (payload.status) {
        var allowed = { pending: ["confirmed", "cancelled", "seated", "no_show"],
          confirmed: ["seated", "completed", "cancelled", "no_show"],
          seated: ["completed", "cancelled"] };
        if (row.status !== payload.status &&
          (!allowed[row.status] || allowed[row.status].indexOf(payload.status) === -1)) {
          throw error("invalid_status_transition", "cannot move from " + row.status + " to " + payload.status);
        }
        changes.status = payload.status;
      }
      if (payload.confirmed && row.status === "pending") changes.status = changes.status || "confirmed";

      var duration = payload.duration_minutes || row.durationMinutes;
      var newStart = changes.reservedAtLocal || row.reservedAtLocal;
      var newParty = changes.partySize || row.partySize;
      if ((changes.reservedAtLocal || changes.partySize) && row.status !== "cancelled") {
        validateBookingWindow(data, newStart, newParty, duration);
        var duplicate = checkDuplicate(data, row.customerId, newStart, row.id);
        if (duplicate) throw error("duplicate_booking", "customer already booked near that time");
        if (slotLoad(data, newStart, duration) >= data.business.settings.capacityPerSlot) {
          throw error("slot_unavailable", "the requested time is fully booked");
        }
      }
      Object.keys(changes).forEach(function (key) { row[key] = changes[key]; });
      if (changes.status === "confirmed" && !row.confirmedAt) row.confirmedAt = nowIso();
      pushHistory(row, "admin", "updated", changes);
      pushActivity(data, "booking", "reservation_updated", "Reservation " + row.reference + " updated");
      persist(data);
      return reservationView(data, row);
    },

    cancelReservation: function (refOrId, reason) {
      var data = load();
      var row = reservationByRefOrId(data, refOrId);
      if (!row) throw error("reservation_not_found", "reservation does not exist");
      if (row.status === "cancelled") return reservationView(data, row);
      if (row.status === "completed" || row.status === "no_show") {
        throw error("invalid_status_transition", "completed reservations cannot be cancelled");
      }
      row.status = "cancelled";
      row.cancelledAt = nowIso();
      row.cancellationReason = reason || "";
      pushHistory(row, "admin", "cancelled", { reason: reason || "" });
      pushActivity(data, "booking", "reservation_cancelled", "Reservation " + row.reference + " cancelled");
      persist(data);
      return reservationView(data, row);
    },

    reservationHistory: function (refOrId) {
      var data = load();
      var row = reservationByRefOrId(data, refOrId);
      if (!row) throw error("reservation_not_found", "reservation does not exist");
      return row.history.map(function (entry, index) {
        return {
          id: row.id + "_h" + index, actor: entry.actor, action: entry.action,
          detail: entry.detail, created_at: entry.createdAt
        };
      });
    },

    /* --------------------------------------------------------- customers */
    listCustomers: function (filters) {
      var data = load();
      var rows = data.customers.slice();
      if (filters.q) {
        var needle = String(filters.q).toLowerCase();
        rows = rows.filter(function (c) {
          return c.name.toLowerCase().indexOf(needle) !== -1 ||
            (c.phone && c.phone.indexOf(needle) !== -1) ||
            (c.email && c.email.toLowerCase().indexOf(needle) !== -1);
        });
      }
      if (filters.vip === "true") rows = rows.filter(function (c) { return c.vip; });
      rows.sort(function (a, b) { return a.createdAt < b.createdAt ? 1 : -1; });
      var total = rows.length;
      var page = +filters.page || 1;
      var size = +filters.page_size || 25;
      return {
        items: rows.slice((page - 1) * size, page * size).map(function (c) {
          return {
            id: c.id, name: c.name, phone: c.phone, email: c.email,
            preferred_language: c.preferredLanguage, tags: c.tags, vip: c.vip,
            notes: c.notes, last_interaction_at: c.lastInteractionAt,
            created_at: c.createdAt
          };
        }),
        total: total, page: page, page_size: size, pages: Math.ceil(total / size)
      };
    },

    getCustomer: function (id) {
      var data = load();
      var customer = data.customers.find(function (c) { return c.id === id; });
      if (!customer) throw error("customer_not_found", "customer does not exist");
      var reservations = data.reservations
        .filter(function (r) { return r.customerId === id; })
        .sort(function (a, b) { return a.reservedAtLocal < b.reservedAtLocal ? 1 : -1; });
      var notes = data.notes.filter(function (n) { return n.customerId === id; })
        .sort(function (a, b) { return a.createdAt < b.createdAt ? 1 : -1; });
      var conversations = data.conversations.filter(function (c) { return c.customerId === id; });
      var now = Date.now();
      var lastVisit = reservations
        .filter(function (r) { return r.status === "completed"; })
        .map(function (r) { return r.reservedAtLocal; })
        .sort().pop() || null;
      return {
        id: customer.id, name: customer.name, phone: customer.phone, email: customer.email,
        preferred_language: customer.preferredLanguage, tags: customer.tags, vip: customer.vip,
        notes: customer.notes, created_at: customer.createdAt,
        last_interaction_at: customer.lastInteractionAt,
        stats: {
          reservations_total: reservations.length,
          reservations_upcoming: reservations.filter(function (r) {
            return activeStatuses().indexOf(r.status) !== -1 && new Date(r.reservedAtLocal) >= now;
          }).length,
          reservations_cancelled: reservations.filter(function (r) { return r.status === "cancelled"; }).length,
          conversations_total: conversations.length,
          last_visit_at: lastVisit
        },
        reservations: reservations.slice(0, 30).map(function (r) { return reservationView(data, r); }),
        notes: notes,
        conversations: conversations.map(function (c) {
          return { id: c.id, language: c.language, mode: c.mode, status: c.status,
            outcome: c.outcome, started_at: c.startedAt, message_count: c.messageCount };
        })
      };
    },

    createCustomer: function (payload) {
      var data = load();
      if (!payload.phone && !payload.email) {
        throw error("invalid_customer", "a phone number or email is required");
      }
      var existing = data.customers.find(function (c) {
        return (payload.phone && c.phone === payload.phone) ||
          (payload.email && c.email.toLowerCase() === String(payload.email).toLowerCase());
      });
      if (existing) throw error("customer_exists", "a customer with this contact already exists");
      var customer = {
        id: uid("c"), name: payload.name, phone: payload.phone || null,
        email: payload.email || null, preferredLanguage: payload.preferred_language || "en",
        vip: !!payload.vip, tags: payload.tags || [], notes: payload.notes || "",
        createdAt: nowIso(), lastInteractionAt: nowIso()
      };
      data.customers.push(customer);
      persist(data);
      return customer;
    },

    updateCustomer: function (id, payload) {
      var data = load();
      var customer = data.customers.find(function (c) { return c.id === id; });
      if (!customer) throw error("customer_not_found", "customer does not exist");
      ["name", "phone", "email", "preferredLanguage", "notes", "tags", "vip"].forEach(function (key) {
        var mapKey = key === "preferredLanguage" ? "preferred_language" : key;
        if (payload[mapKey] !== undefined) customer[key] = payload[mapKey];
      });
      persist(data);
      return customer;
    },

    addCustomerNote: function (id, body, author) {
      var data = load();
      var customer = data.customers.find(function (c) { return c.id === id; });
      if (!customer) throw error("customer_not_found", "customer does not exist");
      if (!body || !body.trim()) throw error("invalid_note", "note body must not be empty");
      var note = { id: uid("n"), customerId: id, author: author || "admin",
        body: body.trim(), createdAt: nowIso() };
      data.notes.push(note);
      customer.lastInteractionAt = nowIso();
      pushActivity(data, "crm", "customer_note_added", "CRM note added for " + customer.name);
      persist(data);
      return note;
    },

    /* ------------------------------------------------------ conversations */
    listConversations: function (filters) {
      var data = load();
      var rows = data.conversations.slice().sort(function (a, b) {
        return a.startedAt < b.startedAt ? 1 : -1;
      });
      if (filters.language) rows = rows.filter(function (c) { return c.language === filters.language; });
      if (filters.mode) rows = rows.filter(function (c) { return c.mode === filters.mode; });
      return { items: rows.slice(0, +filters.page_size || 25), total: rows.length };
    },

    getConversation: function (id) {
      var data = load();
      var conversation = data.conversations.find(function (c) { return c.id === id; });
      if (!conversation) throw error("not_found", "conversation does not exist");
      conversation.messageCount = conversation.messages.length;
      return conversation;
    },

    appendConversationMessage: function (conversationId, message) {
      var data = load();
      var conversation = data.conversations.find(function (c) { return c.id === conversationId; });
      if (!conversation) return;
      message.id = uid("m");
      message.sequence = conversation.messages.length;
      message.createdAt = nowIso();
      conversation.messages.push(message);
      conversation.messageCount = conversation.messages.length;
      persist(data);
    },

    finishConversation: function (conversationId, outcome) {
      var data = load();
      var conversation = data.conversations.find(function (c) { return c.id === conversationId; });
      if (!conversation) return;
      var ended = new Date();
      conversation.status = "completed";
      conversation.outcome = outcome || conversation.outcome || "information";
      conversation.endedAt = ended.toISOString();
      conversation.durationSeconds = Math.max(5,
        Math.round((ended - new Date(conversation.startedAt)) / 1000));
      persist(data);
    },

    /* ---------------------------------------------------------- insights */
    dashboardSummary: function () {
      var data = load();
      var rows = data.reservations;
      var countBy = function (predicate) {
        return rows.filter(predicate).length;
      };
      var todayKey = today();
      var trends = [];
      for (var offset = 13; offset >= 0; offset--) {
        var day = addDays(todayKey, -offset);
        var dayRows = rows.filter(function (r) { return r.reservedAtLocal.slice(0, 10) === day; });
        trends.push({
          date: day,
          total: dayRows.length,
          created: dayRows.filter(function (r) { return r.status !== "cancelled"; }).length,
          cancelled: dayRows.filter(function (r) { return r.status === "cancelled"; }).length
        });
      }
      var distribution = {};
      rows.forEach(function (r) { distribution[r.status] = (distribution[r.status] || 0) + 1; });
      var total = rows.length;
      return {
        totals: {
          reservations: total,
          today: countBy(function (r) { return r.reservedAtLocal.slice(0, 10) === todayKey; }),
          pending: countBy(function (r) { return r.status === "pending"; }),
          completed: countBy(function (r) { return r.status === "completed"; }),
          cancelled: countBy(function (r) { return r.status === "cancelled"; }),
          active: countBy(function (r) { return activeStatuses().indexOf(r.status) !== -1; }),
          upcoming: countBy(function (r) {
            return activeStatuses().indexOf(r.status) !== -1 && new Date(r.reservedAtLocal) >= new Date();
          }),
          customers: data.customers.length
        },
        cancellation_rate: total ? Math.round(countBy(function (r) { return r.status === "cancelled"; }) / total * 1000) / 10 : 0,
        trends: trends,
        status_distribution: distribution,
        recent_activity: data.activity.slice(0, 12),
        upcoming_reservations: rows
          .filter(function (r) { return activeStatuses().indexOf(r.status) !== -1 && new Date(r.reservedAtLocal) >= new Date(); })
          .sort(function (a, b) { return a.reservedAtLocal < b.reservedAtLocal ? -1 : 1; })
          .slice(0, 8)
          .map(function (r) {
            var view = reservationView(data, r);
            return { id: view.id, reference: view.reference, party_size: view.party_size,
              reserved_at: view.reserved_at, status: view.status,
              customer_name: view.customer ? view.customer.name : null };
          }),
        recent_conversations: data.conversations
          .sort(function (a, b) { return a.startedAt < b.startedAt ? 1 : -1; })
          .slice(0, 8)
          .map(function (c) {
            return { id: c.id, language: c.language, mode: c.mode, status: c.status,
              outcome: c.outcome, started_at: c.startedAt, message_count: c.messages.length };
          }),
        demo: true
      };
    },

    analyticsOverview: function () {
      var data = load();
      var conversations = data.conversations;
      var completed = conversations.filter(function (c) { return c.status === "completed"; });
      var durations = completed.map(function (c) { return c.durationSeconds || 0; });
      var booked = completed.filter(function (c) { return c.outcome === "booking_created"; }).length;
      var latencies = [];
      conversations.forEach(function (c) {
        c.messages.forEach(function (m) { if (m.latencyMs) latencies.push(m.latencyMs); });
      });
      var volume = [];
      for (var offset = 13; offset >= 0; offset--) {
        var day = addDays(today(), -offset);
        volume.push({
          date: day,
          conversations: conversations.filter(function (c) {
            return c.startedAt.slice(0, 10) === day;
          }).length
        });
      }
      var languages = {};
      conversations.forEach(function (c) { languages[c.language] = (languages[c.language] || 0) + 1; });
      var intents = [
        ["booking", ["book", "reserve", "table", "رزرو", "میز", "نوبت"]],
        ["availability", ["available", "slot", "ظرفیت", "خالی", "آزاد"]],
        ["modification", ["change", "move", "تغییر", "جابجا"]],
        ["cancellation", ["cancel", "لغو", "کنسل"]],
        ["hours", ["open", "hours", "ساعت کاری"]]
      ];
      var buckets = {};
      conversations.forEach(function (c) {
        var firstUser = c.messages.find(function (m) { return m.role === "user"; });
        if (!firstUser) return;
        var label = "other";
        var lower = firstUser.content.toLowerCase();
        for (var i = 0; i < intents.length; i++) {
          if (intents[i][1].some(function (kw) { return lower.indexOf(kw) !== -1; })) { label = intents[i][0]; break; }
        }
        buckets[label] = (buckets[label] || 0) + 1;
      });
      var topRequests = Object.keys(buckets)
        .sort(function (a, b) { return buckets[b] - buckets[a]; })
        .slice(0, 6)
        .map(function (label) { return { request: label, count: buckets[label] }; });
      return {
        totals: {
          conversations: conversations.length,
          completed: completed.length,
          booked: booked,
          modified: completed.filter(function (c) { return c.outcome === "booking_modified"; }).length,
          cancelled: completed.filter(function (c) { return c.outcome === "booking_cancelled"; }).length,
          unsuccessful: completed.filter(function (c) {
            return c.outcome === "unresolved" || !c.outcome;
          }).length
        },
        average_duration_seconds: durations.length
          ? Math.round(durations.reduce(function (a, b) { return a + b; }, 0) / durations.length * 10) / 10 : 0,
        booking_conversion_rate: completed.length ? Math.round(booked / completed.length * 1000) / 10 : 0,
        average_response_time_ms: latencies.length
          ? Math.round(latencies.reduce(function (a, b) { return a + b; }, 0) / latencies.length) : 0,
        volume: volume,
        language_distribution: languages,
        top_requests: topRequests,
        demo: true
      };
    },

    /* ---------------------------------------------------------- settings */
    businessSettings: function () {
      var data = load();
      return {
        business: {
          name: data.business.name, industry: data.business.industry,
          email: data.business.email, phone: data.business.phone,
          timezone: "browser-local", address: data.business.address
        },
        settings: data.business.settings
      };
    },

    updateBusinessSettings: function (patch) {
      var data = load();
      var settings = data.business.settings;
      Object.keys(patch || {}).forEach(function (key) {
        if (patch[key] !== undefined && patch[key] !== null) settings[key] = patch[key];
      });
      persist(data);
      return { ok: true, settings: settings };
    },

    integrationsStatus: function () {
      return {
        mode: "demo",
        demo: true,
        integrations: [
          { name: "openai", type: "llm/stt/tts/realtime", configured: false, status: "not_configured" },
          { name: "elevenlabs", type: "tts", configured: false, status: "not_configured" },
          { name: "livekit", type: "realtime", configured: false, status: "not_configured" },
          { name: "internal", type: "crm", configured: true, status: "configured" },
          { name: "redis", type: "infra", configured: false, status: "not_configured" }
        ]
      };
    },

    /* ------------------------------------------------------ voice session */
    startVoiceSession: function (locale) {
      var data = load();
      var session = {
        session_id: uid("vs"),
        conversation_id: uid("conv"),
        mode: "demo",
        mode_label: "Demo Voice",
        demo_mode: true,
        language: locale === "fa" ? "fa" : (data.business.settings.defaultLanguage || "en"),
        assistant_name: data.business.settings.assistantName,
        business_name: data.business.name,
        providers: { stt: null, tts: null, orchestrator: "builtin_demo" },
        websocket_url: null
      };
      var conversation = {
        id: session.conversation_id,
        sessionId: session.session_id,
        language: session.language,
        mode: "demo",
        status: "active",
        outcome: null,
        customerId: null,
        startedAt: nowIso(),
        endedAt: null,
        durationSeconds: null,
        messageCount: 0,
        messages: []
      };
      data.conversations.push(conversation);
      persist(data);
      sessionStorage.setItem(SESSION_KEY, JSON.stringify({
        sessionId: session.session_id,
        conversationId: session.conversation_id
      }));
      return session;
    },

    endVoiceSession: function (sessionId) {
      var data = load();
      var active = JSON.parse(sessionStorage.getItem(SESSION_KEY) || "{}");
      var conversationId = active.conversationId;
      if (conversationId) {
        var conversation = data.conversations.find(function (c) { return c.id === conversationId; });
        if (conversation && conversation.status === "active") {
          demo.finishConversation(conversationId, conversation.outcome || "information");
        }
      }
      sessionStorage.removeItem(SESSION_KEY);
      return { session_id: sessionId, closed: true };
    },

    activeConversationId: function () {
      var active = JSON.parse(sessionStorage.getItem(SESSION_KEY) || "{}");
      return active.conversationId || null;
    }
  };

  function partySizeLabel(n) { return n + (n === 1 ? " guest" : " guests"); }

  window.XBDemo = demo;
})();
