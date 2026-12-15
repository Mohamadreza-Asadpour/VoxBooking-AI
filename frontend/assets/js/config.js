/* =============================================================================
   VoxBooking AI — runtime configuration (config.js)
   Loaded first on every page. No secrets ever live here.

   window.VOXBOOKING_CONFIG may be defined before this script to override:
     { mode: "demo" | "api", apiBaseUrl: "", adminToken: "", voiceEnabled: true }
   Users can also switch modes at runtime (Settings page) — stored in
   localStorage and never persisted anywhere else.
============================================================================= */
(function () {
  "use strict";

  var DEFAULTS = {
    mode: "demo",
    apiBaseUrl: "",
    voiceEnabled: true,
    adminToken: "",
    appVersion: "1.0.0"
  };

  // Base path for GitHub Pages project sites (e.g. /voxbooking-ai/).
  // All page links and asset URLs must go through XB.base().
  var path = window.location.pathname.replace(/\/[^/]*$/, "");
  var BASE = path.endsWith("/") ? path : path;

  var user = window.VOXBOOKING_CONFIG || {};
  var stored = {};
  try {
    stored = JSON.parse(localStorage.getItem("voxbooking_runtime") || "{}");
  } catch (e) { stored = {}; }

  var config = Object.assign({}, DEFAULTS, user, stored);
  if (window.location.search.indexOf("mode=api") !== -1) config.mode = "api";
  if (window.location.search.indexOf("mode=demo") !== -1) config.mode = "demo";

  window.XB = window.XB || {};
  window.XB.config = config;
  window.XB.BASE = BASE;

  /** Resolve a path relative to the site root (GitHub Pages safe). */
  window.XB.base = function (relative) {
    if (!relative) return BASE + "/";
    return BASE + "/" + String(relative).replace(/^\//, "");
  };

  /** Persist runtime overrides (mode / apiBaseUrl only — never secrets). */
  window.XB.saveRuntime = function (patch) {
    var next = Object.assign({}, stored, patch);
    localStorage.setItem("voxbooking_runtime", JSON.stringify(next));
    Object.assign(config, patch);
  };

  window.XB.lang = (function () {
    var stored = localStorage.getItem("voxbooking_lang");
    if (stored === "en" || stored === "fa") return stored;
    return (navigator.language || "en").toLowerCase().indexOf("fa") === 0 ? "fa" : "en";
  })();
})();
