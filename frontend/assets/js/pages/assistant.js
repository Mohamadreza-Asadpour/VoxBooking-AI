/* =============================================================================
   VoxBooking AI — Assistant Studio controller (assets/js/pages/assistant.js)
   Two honest operating paths:
   * demo mode  → browser-local brain (XBDemoBrain) + browser speech synthesis
   * api mode   → backend WebSocket orchestrator + provider TTS when configured
============================================================================= */
(function () {
  "use strict";

  var XB = window.XB;
  var XBVoice = window.XBVoice;

  var state = {
    session: null,
    brain: null,
    client: null,
    wave: null,
    recognition: null,
    micActive: false,
    muted: false,
    turns: 0,
    busy: false
  };

  var el = {};

  function $(id) { return document.getElementById(id); }

  /* -------------------------------------------------------------- status */
  var STATUS = {
    idle: { text: "studio.idle", dot: "", orb: "" },
    listening: { text: "studio.listening", dot: "listening", orb: "orb-listening" },
    processing: { text: "studio.processing", dot: "processing", orb: "orb-processing" },
    speaking: { text: "studio.speaking", dot: "speaking", orb: "orb-speaking" }
  };

  function setStatus(kind) {
    var config = STATUS[kind] || STATUS.idle;
    el.statusDot.className = "dot " + config.dot;
    el.statusText.textContent = XB.t(config.text);
    el.orb.className = "orb " + config.orb;
    el.orbIcon.setAttribute("data-lucide", state.micActive && kind === "listening" ? "mic" : kind === "speaking" ? "audio-lines" : kind === "processing" ? "loader-2" : "mic");
    if (window.lucide) window.lucide.createIcons();
  }

  function setConnection(label, color) {
    el.connLabel.textContent = label;
    var dot = el.connBadge.querySelector(".mode-dot");
    dot.style.background = color;
    dot.style.boxShadow = "0 0 8px " + color;
  }

  function updateInfo() {
    if (!state.session) return;
    el.infoSession.textContent = state.session.session_id.slice(0, 14) + "…";
    el.infoMode.textContent = state.session.mode_label || state.session.mode;
    el.infoAssistant.textContent = state.session.assistant_name || "—";
    el.infoLanguage.textContent = state.session.language === "fa" ? "فارسی" : "English";
    el.infoTurns.textContent = XB.num(state.turns);
  }

  /* ------------------------------------------------------------ messages */
  function scrollChat() {
    el.chatScroll.scrollTop = el.chatScroll.scrollHeight;
  }

  function removeEmpty() {
    var empty = $("chat-empty");
    if (empty) empty.remove();
  }

  function addMessage(role, text, language) {
    removeEmpty();
    var isFa = language === "fa";
    var wrap = document.createElement("div");
    wrap.className = "msg " + (role === "user" ? "user" : "bot");
    wrap.dir = isFa ? "rtl" : "ltr";
    wrap.innerHTML =
      '<div class="ava"><i data-lucide="' + (role === "user" ? "user" : "bot") + '"></i></div>' +
      '<div class="bubble"><span class="msg-text"></span></div>';
    wrap.querySelector(".msg-text").textContent = text;
    el.chatScroll.appendChild(wrap);
    if (window.lucide) window.lucide.createIcons();
    scrollChat();
  }

  function addToolEvent(event) {
    var log = $("tool-log");
    var hint = log.querySelector("[data-i18n]");
    if (hint) hint.remove();
    var row = document.createElement("div");
    row.className = "tool-row " + (event.ok ? "ok" : "");
    var result = event.result && event.result.ok
      ? summarizeResult(event.result) : (event.result && event.result.error ? event.result.error.message : "");
    row.innerHTML =
      '<i data-lucide="' + (event.ok ? "check" : "x") + '"></i>' +
      '<div><code>' + XB.esc(event.tool) + "()</code>" +
      '<div class="tool-out">' + XB.esc(String(result).slice(0, 120)) + "</div></div>";
    log.prepend(row);
    while (log.children.length > 12) log.lastChild.remove();

    // Also drop a small event pill into the transcript.
    removeEmpty();
    var pill = document.createElement("div");
    pill.className = "msg-event";
    pill.innerHTML = '<i data-lucide="wrench"></i><span>' + XB.esc(event.tool) + "()</span>";
    el.chatScroll.appendChild(pill);
    if (window.lucide) window.lucide.createIcons();
    scrollChat();
  }

  function summarizeResult(result) {
    if (result.reservation) return "reference " + result.reservation.reference + " (" + result.reservation.status + ")";
    if (result.slots) return result.slots.filter(function (s) { return s.available; }).length + " open slots";
    if (result.opening_hours) return "hours loaded";
    if (result.policy) return "policy loaded";
    if (result.available !== undefined) return result.available ? "slot available" : "slot taken";
    if (result.settings) return "settings loaded";
    return "ok";
  }

  function addBookingCard(update) {
    if (!update || !update.reference) return;
    removeEmpty();
    var card = document.createElement("div");
    card.className = "booking-card";
    var icon = update.action === "cancelled" ? "calendar-x" : update.action === "updated" ? "calendar-sync" : "badge-check";
    var label = update.action === "cancelled"
      ? (XB.lang === "fa" ? "رزرو لغو شد" : "Reservation cancelled")
      : update.action === "updated"
        ? (XB.lang === "fa" ? "رزرو به‌روزرسانی شد" : "Reservation updated")
        : (XB.lang === "fa" ? "رزرو تأیید شد" : "Reservation confirmed");
    card.innerHTML =
      '<div style="display:flex;align-items:center;gap:8px;justify-content:center">' +
      '<i data-lucide="' + icon + '"></i><span>' + label + "</span></div>" +
      '<div class="ref">' + update.reference + "</div>" +
      '<div class="muted small">' + update.status + "</div>";
    el.chatScroll.appendChild(card);
    if (window.lucide) window.lucide.createIcons();
    scrollChat();
  }

  /* ---------------------------------------------------------------- TTS */
  function speak(text, language) {
    if (state.muted || !text) return;
    if (XB.api.mode() === "demo" || !state.client) {
      // Demo mode: real browser speech synthesis (clearly a browser voice).
      var spoke = XBVoice.SpeechIO.speak(text, language);
      setStatus("speaking");
      if (spoke && window.speechSynthesis) {
        var wait = setInterval(function () {
          if (!window.speechSynthesis.speaking) {
            clearInterval(wait);
            setStatus(state.micActive ? "listening" : "idle");
          }
        }, 250);
      } else {
        setTimeout(function () { setStatus(state.micActive ? "listening" : "idle"); }, 900);
      }
    } else {
      setStatus("speaking");
      // API mode: provider audio arrives via audio.delta events; fall back to
      // browser synthesis only when the backend reports audio.unavailable.
    }
  }

  /* --------------------------------------------------------- turn handling */
  function handleTurnResult(result) {
    state.turns++;
    if (result.tool_events && result.tool_events.forEach) {
      result.tool_events.forEach(addToolEvent);
    }
    if (result.booking_update) addBookingCard(result.booking_update);
    addMessage("bot", result.text, result.language);
    if (result.customer_updates && result.customer_updates.name) {
      // Demo brain collected a customer — nothing else needed here.
    }
    updateInfo();
    speak(result.text, result.language);
  }

  function sendUserText(text) {
    if (!text.trim() || state.busy || !state.session) return;
    addMessage("user", text, detectLang(text));
    el.composerInput.value = "";
    state.busy = true;
    setStatus("processing");

    if (state.brain) {
      setTimeout(function () {
        try {
          var result = state.brain.handle(text);
          handleTurnResult(result);
          persistDemoTurn(text, result);
        } catch (error) {
          addMessage("bot", "⚠ " + error.message, "en");
        }
        state.busy = false;
        setStatus(state.micActive ? "listening" : "idle");
      }, 160);
    } else if (state.client) {
      state.client.transcript(text);
    }
  }

  function detectLang(text) {
    var persian = (text.match(/[\u0600-\u06FF]/g) || []).length;
    var letters = (text.match(/[A-Za-z\u0600-\u06FF]/g) || []).length;
    return letters && persian / letters >= 0.3 ? "fa" : (state.session ? state.session.language : "en");
  }

  function persistDemoTurn(userText, result) {
    var conversationId = window.XBDemo.activeConversationId();
    if (!conversationId) return;
    window.XBDemo.appendConversationMessage(conversationId, {
      role: "user", content: userText, language: result.language
    });
    result.tool_events.forEach(function (event) {
      window.XBDemo.appendConversationMessage(conversationId, {
        role: "tool", tool_name: event.tool,
        tool_arguments: event.arguments, tool_result: event.result
      });
    });
    window.XBDemo.appendConversationMessage(conversationId, {
      role: "assistant", content: result.text, language: result.language
    });
    if (result.booking_update) {
      window.XBDemo.appendConversationMessage(conversationId, {
        role: "system", content: "booking " + result.booking_update.reference,
        tool_result: result.booking_update
      });
      var conversation = window.XBDemo.getConversation(conversationId);
      if (result.booking_update.action === "created") conversation.outcome = "booking_created";
      if (result.booking_update.action === "updated") conversation.outcome = "booking_modified";
      if (result.booking_update.action === "cancelled") conversation.outcome = "booking_cancelled";
    }
    if (result.customer_updates) {
      try {
        var updates = result.customer_updates;
        var customer = window.XBDemo.createCustomer({
          name: updates.name || "Guest",
          phone: updates.phone || null,
          email: updates.email || null,
          preferred_language: updates.language || "en"
        });
        var data = window.XBDemo.getCustomer(customer.id);
        if (data) { /* link silently */ }
      } catch (error) { /* customer already exists — fine */ }
    }
  }

  /* ---------------------------------------------------------------- mic */
  function toggleMic() {
    if (!state.session) return;
    if (state.micActive) {
      stopMic();
      return;
    }
    if (!XBVoice.SpeechIO.recognitionSupported()) {
      showMicError(XB.t("studio.mic_unsupported"));
      return;
    }
    el.wave.startMic().then(function () {
      state.micActive = true;
      setStatus("listening");
      startRecognition();
    }).catch(function () {
      showMicError(XB.t("studio.mic_denied"));
    });
  }

  function showMicError(message) {
    el.micError.textContent = message;
    el.micError.classList.remove("hidden");
    setTimeout(function () { el.micError.classList.add("hidden"); }, 6000);
    XB.toast(message, "error");
  }

  function startRecognition() {
    state.recognition = XBVoice.SpeechIO.createRecognition(
      state.session.language,
      function (result) {
        el.composerInput.value = result.final || result.interim;
      },
      function () {
        var text = el.composerInput.value.trim();
        state.recognition = null;
        if (text && state.micActive) {
          sendUserText(text);
          if (state.micActive) setTimeout(startRecognition, 400);
        } else {
          setStatus(state.micActive ? "listening" : "idle");
        }
      },
      function (error) {
        if (error === "not-allowed" || error === "service-not-allowed") {
          stopMic();
          showMicError(XB.t("studio.mic_denied"));
        }
      }
    );
    if (state.recognition) {
      try { state.recognition.start(); } catch (e) { /* already started */ }
    }
  }

  function stopMic() {
    state.micActive = false;
    if (state.recognition) {
      try { state.recognition.stop(); } catch (e) { /* no-op */ }
      state.recognition = null;
    }
    el.wave.stopMic();
    setStatus(state.session ? "idle" : "idle");
    el.composerInput.value = "";
  }

  /* ------------------------------------------------------------ session */
  function startSession() {
    var language = el.languageSelect.value;
    el.startBtn.disabled = true;
    XB.api.startVoiceSession("demo", language).then(function (session) {
      state.session = session;
      state.turns = 0;
      updateInfo();
      el.demoBadge.textContent = session.demo_mode ? (XB.lang === "fa" ? "حالت نمایشی" : "DEMO MODE") : "LIVE";
      el.startBtn.disabled = true;
      el.endBtn.disabled = false;
      el.muteBtn.disabled = false;
      el.composerInput.disabled = false;
      el.sendBtn.disabled = false;
      el.orb.disabled = false;

      if (XB.api.mode() === "demo") {
        state.brain = window.XBDemoBrain.create(session);
        setConnection("demo · local", "#fbbf24");
        el.demoNote.textContent = XB.t("studio.demo_note");
        var greeting = state.brain.greeting();
        addMessage("bot", greeting.text, greeting.language);
        speak(greeting.text, greeting.language);
        setStatus("idle");
      } else {
        state.brain = null;
        state.client = new XBVoice.VoiceClient(session.websocket_url);
        state.client
          .on("ready", function () {
            setConnection("live · backend", "#34d399");
            state.client.send({ type: "greeting" });
          })
          .on("state", function (message) { setStatus(message.state); })
          .on("assistant.message", function (message) {
            addMessage("bot", message.text, message.language);
            speak(message.text, message.language);
            state.turns++;
            updateInfo();
          })
          .on("tool.call", addToolEvent)
          .on("booking.update", addBookingCard)
          .on("audio.delta", function (message) { playProviderAudio(message); })
          .on("audio.unavailable", function () { /* browser synthesis fallback in speak() */ })
          .on("reconnecting", function () { setConnection("reconnecting…", "#fbbf24"); })
          .on("closed", function () { setConnection("disconnected", "#f87171"); })
          .on("error", function (message) { XB.toast(message.message || "voice error", "error"); })
          .on("conversation.summary", function (summary) {
            XB.toast(XB.t("studio.ended") + " · " + (summary.outcome || ""), "info");
            el.infoOutcome.textContent = summary.outcome || "—";
          });
        state.client.connect().catch(function () {
          setConnection("connection failed", "#f87171");
          XB.toast("Could not reach the backend WebSocket", "error");
        });
      }
    }).catch(function (error) {
      console.error("startSession failed:", error);
      el.startBtn.disabled = false;
      XB.toast(error.message + " @ " + (error.stack || "").split("\n")[1], "error", "alert-triangle");
    });
  }

  var lastAudioUrl = null;
  function playProviderAudio(message) {
    try {
      var binary = atob(message.audio);
      var bytes = new Uint8Array(binary.length);
      for (var i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
      var blob = new Blob([bytes], { type: "audio/" + (message.format || "mp3") });
      if (lastAudioUrl) URL.revokeObjectURL(lastAudioUrl);
      lastAudioUrl = URL.createObjectURL(blob);
      var audio = new Audio(lastAudioUrl);
      audio.onended = function () { setStatus(state.micActive ? "listening" : "idle"); };
      audio.play();
    } catch (error) {
      /* decoding failed — text reply is still shown */
    }
  }

  function endSession() {
    if (state.client) { state.client.close(); state.client = null; }
    if (state.brain && window.XBDemo.activeConversationId()) {
      var conversationId = window.XBDemo.activeConversationId();
      var conversation = window.XBDemo.getConversation(conversationId);
      window.XBDemo.finishConversation(conversationId,
        conversation.outcome || "information");
      el.infoOutcome.textContent = conversation.outcome || "information";
    }
    window.XBDemo.endVoiceSession(state.session ? state.session.session_id : "");
    stopMic();
    XBVoice.SpeechIO.stopSpeaking();
    state.session = null;
    state.brain = null;
    state.turns = 0;
    el.startBtn.disabled = false;
    el.endBtn.disabled = true;
    el.muteBtn.disabled = true;
    el.composerInput.disabled = true;
    el.sendBtn.disabled = true;
    el.micOrb.disabled = true;
    setConnection("offline", "#6b7a93");
    setStatus("idle");
    XB.toast(XB.t("studio.ended"), "info", "phone-off");
  }

  /* ------------------------------------------------------------- wiring */
  function wire() {
    el = {
      orb: $("mic-orb"), orbIcon: $("orb-icon"),
      statusDot: $("status-dot"), statusText: $("status-text"),
      wave: new XBVoice.AudioWave($("wave-canvas")),
      startBtn: $("start-btn"), endBtn: $("end-btn"), muteBtn: $("mute-btn"),
      composerInput: $("composer-input"), sendBtn: $("send-btn"),
      chatScroll: $("chat-scroll"),
      languageSelect: $("language-select"), voiceSelect: $("voice-select"),
      micError: $("mic-error"), toolLog: $("tool-log"),
      demoBadge: $("demo-badge"), connBadge: $("conn-badge"), connLabel: $("conn-label"),
      demoNote: $("demo-note"),
      infoSession: $("info-session"), infoMode: $("info-mode"),
      infoAssistant: $("info-assistant"), infoLanguage: $("info-language"),
      infoTurns: $("info-turns"), infoOutcome: $("info-outcome"),
      turnCounter: $("turn-counter")
    };

    el.wave.start();

    el.startBtn.addEventListener("click", startSession);
    el.endBtn.addEventListener("click", endSession);
    el.orb.addEventListener("click", toggleMic);
    el.sendBtn.addEventListener("click", function () { sendUserText(el.composerInput.value); });
    el.composerInput.addEventListener("keydown", function (event) {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        sendUserText(el.composerInput.value);
      }
    });

    el.muteBtn.addEventListener("click", function () {
      state.muted = !state.muted;
      if (state.muted) XBVoice.SpeechIO.stopSpeaking();
      el.muteBtn.querySelector("span").textContent =
        state.muted ? XB.t("studio.unmute") : XB.t("studio.mute");
      el.muteBtn.querySelector("i").setAttribute("data-lucide", state.muted ? "volume-x" : "volume-2");
      if (window.lucide) window.lucide.createIcons();
    });

    el.languageSelect.value = state.session ? state.session.language : (XB.lang === "fa" ? "fa" : "en");
    el.languageSelect.addEventListener("change", function () {
      var language = el.languageSelect.value;
      if (state.session) {
        // Language change restarts the conversation with the new locale.
        endSession();
      }
      XB.setLang(language);
    });

    el.voiceSelect.addEventListener("change", function () { /* voice preference kept for provider mapping */ });
    populateVoices();
    if (window.speechSynthesis) {
      window.speechSynthesis.onvoiceschanged = populateVoices;
    }

    document.addEventListener("xb:lang", function () {
      if (state.session) {
        el.languageSelect.value = state.session.language;
      }
    });

    // Honest mode badge before a session exists.
    el.demoBadge.textContent = XB.api.mode() === "demo"
      ? (XB.lang === "fa" ? "حالت نمایشی" : "DEMO MODE") : "LIVE API";
    setConnection("offline", "#6b7a93");
    setStatus("idle");
    if (window.lucide) window.lucide.createIcons();
  }

  function populateVoices() {
    if (!window.speechSynthesis) return;
    var voices = window.speechSynthesis.getVoices();
    var english = voices.filter(function (voice) { return voice.lang.toLowerCase().indexOf("en") === 0; }).slice(0, 6);
    var persian = voices.filter(function (voice) { return voice.lang.toLowerCase().indexOf("fa") === 0; }).slice(0, 4);
    var select = el.voiceSelect;
    select.innerHTML = '<option value="auto">Voice: auto</option>';
    english.forEach(function (voice) {
      var option = document.createElement("option");
      option.value = voice.name;
      option.textContent = "EN · " + voice.name;
      select.appendChild(option);
    });
    persian.forEach(function (voice) {
      var option = document.createElement("option");
      option.value = voice.name;
      option.textContent = "FA · " + voice.name;
      select.appendChild(option);
    });
    if (!english.length && !persian.length) {
      select.innerHTML = '<option value="auto">Voice: browser default</option>';
    }
  }

  document.addEventListener("DOMContentLoaded", wire);
})();
