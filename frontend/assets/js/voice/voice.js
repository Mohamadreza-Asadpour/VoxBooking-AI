/* =============================================================================
   VoxBooking AI — voice transport (assets/js/voice/voice.js)
   * VoiceClient  — WebSocket session for API mode (backend orchestrator)
   * AudioWave    — real microphone waveform via getUserMedia + Web Audio API
   * SpeechIO     — feature-detected browser SpeechRecognition / SpeechSynthesis
   Nothing here fakes microphone access: when the mic is unavailable the UI
   says so and the text composer remains fully functional.
============================================================================= */
(function () {
  "use strict";

  var XB = window.XB;

  /* --------------------------------------------------------- VoiceClient */
  function VoiceClient(wsUrl) {
    this.url = wsUrl;
    this.socket = null;
    this.attempts = 0;
    this.maxAttempts = 2;
    this.handlers = {};
    this.closedByUser = false;
  }

  VoiceClient.prototype.on = function (event, handler) {
    this.handlers[event] = handler;
    return this;
  };

  VoiceClient.prototype.emit = function (event, payload) {
    if (this.handlers[event]) this.handlers[event](payload);
  };

  VoiceClient.prototype.connect = function () {
    var self = this;
    this.closedByUser = false;
    return new Promise(function (resolve, reject) {
      try {
        var protocol = window.location.protocol === "https:" ? "wss://" : "ws://";
        var base = XB.config.apiBaseUrl || "";
        var url = base
          ? base.replace(/^http/, "ws").replace(/\/$/, "") + self.url
          : protocol + window.location.host + self.url;
        var socket = new WebSocket(url);
        self.socket = socket;
        socket.onopen = function () {
          self.attempts = 0;
          self.emit("open");
          resolve();
        };
        socket.onmessage = function (message) {
          var data;
          try { data = JSON.parse(message.data); } catch (e) { return; }
          if (data.type === "pong" || data.type === "session.ready") self.emit("ready", data);
          self.emit(data.type, data);
        };
        socket.onclose = function () {
          self.socket = null;
          if (self.closedByUser) return;
          if (self.attempts < self.maxAttempts) {
            self.attempts++;
            self.emit("reconnecting", { attempt: self.attempts });
            setTimeout(function () { self.connect().catch(function () {}); }, 1200);
          } else {
            self.emit("closed");
          }
        };
        socket.onerror = function () { reject(new Error("websocket error")); };
      } catch (error) { reject(error); }
    });
  };

  VoiceClient.prototype.send = function (payload) {
    if (this.socket && this.socket.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify(payload));
    }
  };

  VoiceClient.prototype.transcript = function (text) {
    this.send({ type: "transcript", text: text });
  };

  VoiceClient.prototype.ping = function () {
    this.send({ type: "ping" });
  };

  VoiceClient.prototype.close = function () {
    this.closedByUser = true;
    if (this.socket) {
      try { this.send({ type: "end" }); } catch (e) { /* already closed */ }
      this.socket.close();
      this.socket = null;
    }
  };

  /* ------------------------------------------------------------ AudioWave */
  function AudioWave(canvas) {
    this.canvas = canvas;
    this.context = canvas.getContext("2d");
    this.stream = null;
    this.analyser = null;
    this.audioContext = null;
    this.running = false;
    this.level = 0;
    this.synthetic = true;
    this.frame = 0;
  }

  AudioWave.prototype.startMic = function () {
    var self = this;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      return Promise.reject(new Error("getUserMedia unsupported"));
    }
    return navigator.mediaDevices.getUserMedia({ audio: true }).then(function (stream) {
      self.stream = stream;
      var AudioCtx = window.AudioContext || window.webkitAudioContext;
      self.audioContext = new AudioCtx();
      var source = self.audioContext.createMediaStreamSource(stream);
      self.analyser = self.audioContext.createAnalyser();
      self.analyser.fftSize = 256;
      source.connect(self.analyser);
      self.synthetic = false;
      self.start();
    });
  };

  AudioWave.prototype.stopMic = function () {
    if (this.stream) {
      this.stream.getTracks().forEach(function (track) { track.stop(); });
      this.stream = null;
    }
    if (this.audioContext) {
      this.audioContext.close().catch(function () {});
      this.audioContext = null;
    }
    this.analyser = null;
    this.synthetic = true;
  };

  AudioWave.prototype.start = function () {
    if (this.running) return;
    this.running = true;
    var self = this;
    function draw() {
      if (!self.running) return;
      self.render();
      requestAnimationFrame(draw);
    }
    requestAnimationFrame(draw);
  };

  AudioWave.prototype.render = function () {
    var canvas = this.canvas;
    var ctx = this.context;
    var width = canvas.width = canvas.offsetWidth * (window.devicePixelRatio || 1);
    var height = canvas.height = canvas.offsetHeight * (window.devicePixelRatio || 1);
    ctx.clearRect(0, 0, width, height);
    var bars = 56;
    var barWidth = width / bars * 0.55;
    var gradient = ctx.createLinearGradient(0, 0, width, 0);
    gradient.addColorStop(0, "rgba(34,211,238,0.85)");
    gradient.addColorStop(0.6, "rgba(99,102,241,0.85)");
    gradient.addColorStop(1, "rgba(139,92,246,0.85)");
    ctx.fillStyle = gradient;
    this.frame++;

    var data = null;
    if (this.analyser) {
      data = new Uint8Array(this.analyser.frequencyBinCount);
      this.analyser.getByteFrequencyData(data);
    }

    for (var i = 0; i < bars; i++) {
      var value;
      if (data) {
        value = data[Math.floor(i * data.length / bars)] / 255;
        this.level = value;
      } else {
        // Idle animation while no microphone is active (visually calm).
        var center = Math.abs(i - bars / 2) / (bars / 2);
        value = 0.08 + 0.14 * (1 - center) * (0.5 + 0.5 * Math.sin(this.frame / 22 + i / 3));
      }
      var barHeight = Math.max(2, value * height * 0.86);
      var x = i * (width / bars) + (width / bars - barWidth) / 2;
      var y = (height - barHeight) / 2;
      ctx.beginPath();
      if (ctx.roundRect) ctx.roundRect(x, y, barWidth, barHeight, barWidth / 2);
      else ctx.rect(x, y, barWidth, barHeight);
      ctx.fill();
    }
  };

  AudioWave.prototype.stop = function () {
    this.running = false;
  };

  /* -------------------------------------------------------------- SpeechIO */
  var SpeechIO = {
    recognitionSupported: function () {
      return !!(window.SpeechRecognition || window.webkitSpeechRecognition);
    },

    createRecognition: function (language, onResult, onEnd, onError) {
      var RecognitionClass = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!RecognitionClass) return null;
      var recognition = new RecognitionClass();
      recognition.lang = language === "fa" ? "fa-IR" : "en-US";
      recognition.interimResults = true;
      recognition.continuous = false;
      recognition.onresult = function (event) {
        var interim = "";
        var final = "";
        for (var i = 0; i < event.results.length; i++) {
          if (event.results[i].isFinal) final += event.results[i][0].transcript;
          else interim += event.results[i][0].transcript;
        }
        if (onResult) onResult({ final: final.trim(), interim: interim.trim() });
      };
      recognition.onend = function () { if (onEnd) onEnd(); };
      recognition.onerror = function (event) {
        if (onError) onError(event.error);
      };
      return recognition;
    },

    speak: function (text, language) {
      if (!window.speechSynthesis) return false;
      try {
        var utterance = new SpeechSynthesisUtterance(text);
        utterance.lang = language === "fa" ? "fa-IR" : "en-US";
        utterance.rate = 1.02;
        var voices = window.speechSynthesis.getVoices();
        var match = voices.find(function (voice) {
          return voice.lang.toLowerCase().indexOf(language === "fa" ? "fa" : "en") === 0;
        });
        if (match) utterance.voice = match;
        window.speechSynthesis.cancel();
        window.speechSynthesis.speak(utterance);
        return true;
      } catch (error) {
        return false;
      }
    },

    stopSpeaking: function () {
      if (window.speechSynthesis) window.speechSynthesis.cancel();
    }
  };

  window.XBVoice = {
    VoiceClient: VoiceClient,
    AudioWave: AudioWave,
    SpeechIO: SpeechIO
  };
})();
