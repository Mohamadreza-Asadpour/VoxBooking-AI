/* =============================================================================
   VoxBooking AI — API client (assets/js/api/client.js)
   One abstraction, two honest backends:
     * mode "demo" → localStorage-backed store (assets/js/api/demo-data.js)
     * mode "api"  → the FastAPI backend at config.apiBaseUrl
   The rest of the UI only calls XB.api.* and never knows which is active.
============================================================================= */
(function () {
  "use strict";

  var runtime = window.XB;

  function apiBase() {
    return (runtime.config.apiBaseUrl || "").replace(/\/$/, "") + "/api/v1";
  }

  function adminHeaders() {
    var headers = { "Content-Type": "application/json" };
    var token = runtime.config.adminToken || localStorage.getItem("voxbooking_admin_token") || "";
    if (token) headers["X-Admin-Token"] = token;
    return headers;
  }

  /** Thin fetch wrapper with structured error propagation. */
  function http(method, path, body, query) {
    var url = apiBase() + path;
    if (query) {
      var qs = Object.keys(query)
        .filter(function (k) { return query[k] !== undefined && query[k] !== null && query[k] !== ""; })
        .map(function (k) { return encodeURIComponent(k) + "=" + encodeURIComponent(query[k]); })
        .join("&");
      if (qs) url += (url.indexOf("?") === -1 ? "?" : "&") + qs;
    }
    return fetch(url, {
      method: method,
      headers: adminHeaders(),
      body: body === undefined ? undefined : JSON.stringify(body)
    }).then(function (response) {
      return response.text().then(function (text) {
        var payload = null;
        try { payload = text ? JSON.parse(text) : null; } catch (e) { payload = { raw: text }; }
        if (!response.ok) {
          var error = new Error((payload && payload.error && payload.error.message) || ("HTTP " + response.status));
          error.code = payload && payload.error ? payload.error.code : "http_error";
          error.status = response.status;
          throw error;
        }
        return payload;
      });
    });
  }

  function demoCall(fn) {
    return new Promise(function (resolve, reject) {
      try {
        setTimeout(function () { resolve(fn()); }, 90); // small latency for realistic UX
      } catch (error) {
        reject(error);
      }
    });
  }

  var api = {
    /** Current mode: "demo" | "api" */
    mode: function () {
      return runtime.config.mode === "api" ? "api" : "demo";
    },

    setMode: function (mode, baseUrl) {
      runtime.saveRuntime({ mode: mode, apiBaseUrl: baseUrl || runtime.config.apiBaseUrl || "" });
    },

    /** Probe the backend health endpoint (used by Settings → Test connection). */
    probe: function (baseUrl) {
      var base = (baseUrl || runtime.config.apiBaseUrl || "").replace(/\/$/, "");
      return fetch(base + "/api/v1/health", { headers: adminHeaders() })
        .then(function (response) { return response.json(); })
        .then(function (body) {
          if (!body || body.status !== "ok") throw new Error("backend unhealthy");
          return body;
        });
    },

    /* ------------------------------------------------------------ voice -- */
    startVoiceSession: function (mode, locale) {
      if (this.mode() === "demo") {
        return demoCall(function () {
          return window.XBDemo.startVoiceSession(locale || runtime.lang);
        });
      }
      return http("POST", "/voice/sessions", { mode: mode || "demo", locale: locale || runtime.lang });
    },

    endVoiceSession: function (sessionId) {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.endVoiceSession(sessionId); });
      }
      return http("DELETE", "/voice/sessions/" + encodeURIComponent(sessionId));
    },

    /* ------------------------------------------------------ reservations -- */
    listReservations: function (filters) {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.listReservations(filters || {}); });
      }
      return http("GET", "/reservations", undefined, filters);
    },

    availability: function (date, partySize, durationMinutes) {
      if (this.mode() === "demo") {
        return demoCall(function () {
          return window.XBDemo.availability(date, partySize, durationMinutes);
        });
      }
      return http("GET", "/reservations/availability", undefined,
        { date: date, party_size: partySize, duration_minutes: durationMinutes });
    },

    createReservation: function (payload) {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.createReservation(payload); });
      }
      return http("POST", "/reservations", payload);
    },

    getReservation: function (refOrId) {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.getReservation(refOrId); });
      }
      return http("GET", "/reservations/" + encodeURIComponent(refOrId));
    },

    updateReservation: function (refOrId, payload) {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.updateReservation(refOrId, payload); });
      }
      return http("PATCH", "/reservations/" + encodeURIComponent(refOrId), payload);
    },

    cancelReservation: function (refOrId, reason) {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.cancelReservation(refOrId, reason); });
      }
      return http("POST", "/reservations/" + encodeURIComponent(refOrId) + "/cancel",
        undefined, { reason: reason });
    },

    reservationHistory: function (refOrId) {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.reservationHistory(refOrId); });
      }
      return http("GET", "/reservations/" + encodeURIComponent(refOrId) + "/history");
    },

    /* --------------------------------------------------------- customers -- */
    listCustomers: function (filters) {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.listCustomers(filters || {}); });
      }
      return http("GET", "/customers", undefined, filters);
    },

    getCustomer: function (id) {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.getCustomer(id); });
      }
      return http("GET", "/customers/" + encodeURIComponent(id));
    },

    createCustomer: function (payload) {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.createCustomer(payload); });
      }
      return http("POST", "/customers", payload);
    },

    updateCustomer: function (id, payload) {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.updateCustomer(id, payload); });
      }
      return http("PATCH", "/customers/" + encodeURIComponent(id), payload);
    },

    addCustomerNote: function (id, body, author) {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.addCustomerNote(id, body, author); });
      }
      return http("POST", "/customers/" + encodeURIComponent(id) + "/notes",
        { body: body, author: author || "admin" });
    },

    /* ------------------------------------------------------ conversations -- */
    listConversations: function (filters) {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.listConversations(filters || {}); });
      }
      return http("GET", "/conversations", undefined, filters);
    },

    getConversation: function (id) {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.getConversation(id); });
      }
      return http("GET", "/conversations/" + encodeURIComponent(id));
    },

    /* --------------------------------------------------------- insights -- */
    dashboardSummary: function () {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.dashboardSummary(); });
      }
      return http("GET", "/dashboard/summary");
    },

    analyticsOverview: function () {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.analyticsOverview(); });
      }
      return http("GET", "/analytics/overview");
    },

    businessSettings: function () {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.businessSettings(); });
      }
      return http("GET", "/business/settings");
    },

    updateBusinessSettings: function (settingsPatch) {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.updateBusinessSettings(settingsPatch); });
      }
      return http("PATCH", "/business/settings", { settings: settingsPatch });
    },

    integrationsStatus: function () {
      if (this.mode() === "demo") {
        return demoCall(function () { return window.XBDemo.integrationsStatus(); });
      }
      return http("GET", "/business/integrations");
    },

    /* --------------------------------------------------------- providers -- */
    providersStatus: function () {
      if (this.mode() === "demo") {
        return demoCall(function () {
          return { operating_mode: "offline", active_slot: null, active_provider: null, active_model: null,
            slots: ["primary", "secondary", "tertiary"].map(function (slot) {
              return { slot: slot, enabled: true, has_stored_key: false, has_env_key: false, masked_key: null,
                health_status: "unknown", last_error_code: null, last_success_at: null, model: "llama-3.3-70b-versatile",
                label: null, provider: "groq", base_url: "https://api.groq.com/openai/v1", consecutive_failures: 0,
                cooldown_seconds_left: 0, total_requests: 0, total_failures: 0 };
            }) };
        });
      }
      return http("GET", "/providers/status");
    },

    providerSetKey: function (slot, payload) {
      return http("PUT", "/providers/keys/" + encodeURIComponent(slot), payload);
    },

    providerUpdateSlot: function (slot, payload) {
      return http("PATCH", "/providers/keys/" + encodeURIComponent(slot), payload);
    },

    providerDeleteKey: function (slot) {
      return http("DELETE", "/providers/keys/" + encodeURIComponent(slot));
    },

    providerTest: function (slot, apiKey) {
      return http("POST", "/providers/test", { slot: slot, api_key: apiKey || null });
    },

    /* ------------------------------------------------- system settings -- */
    systemSettings: function () {
      return http("GET", "/settings");
    },

    updateSystemSettings: function (updates) {
      return http("PUT", "/settings", { updates: updates });
    },

    auditLog: function (limit) {
      return http("GET", "/settings/audit", undefined, { limit: limit || 50 });
    },

    /* ------------------------------------------------------------ support -- */
    supportTickets: function (filters) {
      return http("GET", "/support/tickets", undefined, filters || {});
    },

    supportTicket: function (ticketId) {
      return http("GET", "/support/tickets/id/" + encodeURIComponent(ticketId));
    },

    supportUpdateTicket: function (ticketId, payload) {
      return http("PATCH", "/support/tickets/" + encodeURIComponent(ticketId), payload);
    },

    supportReplyTicket: function (ticketId, payload) {
      return http("POST", "/support/tickets/" + encodeURIComponent(ticketId) + "/messages", payload);
    },

    supportStats: function () {
      return http("GET", "/support/stats");
    }
  };

  runtime.api = api;
})();
