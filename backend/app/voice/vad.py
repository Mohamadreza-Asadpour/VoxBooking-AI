"""Voice Activity Detection (energy-based with hysteresis).

The browser performs client-side VAD in Live Voice Mode (see
``frontend/assets/js/voice/vad.js``); this server-side detector is used by the
LiveKit pipeline and by automated tests. The interface is provider-agnostic so
a WebRTC/Silero VAD can drop in without touching callers.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from app.voice.audio_stream import rms_energy


@dataclass
class VADState:
    speech_active: bool = False
    consecutive_speech_frames: int = 0
    consecutive_silence_frames: int = 0


class VADProvider:
    """Interface for voice activity detectors."""

    name = "energy"

    def process_frame(self, pcm16: bytes) -> bool:  # pragma: no cover - interface
        raise NotImplementedError


class EnergyVAD(VADProvider):
    """RMS-threshold VAD with attack/release hysteresis.

    ``start_frames`` speech frames must precede a speech start; ``end_frames``
    silence frames must precede a speech end. This suppresses clicks and
    word-final dips without any external dependency.
    """

    def __init__(
        self,
        *,
        threshold: float = 220.0,
        start_frames: int = 2,
        end_frames: int = 6,
        on_speech_start: Callable[[], None] | None = None,
        on_speech_end: Callable[[], None] | None = None,
    ) -> None:
        self.threshold = threshold
        self.start_frames = max(1, start_frames)
        self.end_frames = max(1, end_frames)
        self.state = VADState()
        self._on_speech_start = on_speech_start
        self._on_speech_end = on_speech_end

    def process_frame(self, pcm16: bytes) -> bool:
        """Feed one frame; returns True while the utterance is active."""
        energy = rms_energy(pcm16)
        is_loud = energy >= self.threshold
        state = self.state

        if state.speech_active:
            if is_loud:
                state.consecutive_silence_frames = 0
                return True
            state.consecutive_silence_frames += 1
            if state.consecutive_silence_frames >= self.end_frames:
                state.speech_active = False
                state.consecutive_silence_frames = 0
                state.consecutive_speech_frames = 0
                if self._on_speech_end:
                    self._on_speech_end()
                return False
            return True

        if is_loud:
            state.consecutive_speech_frames += 1
            if state.consecutive_speech_frames >= self.start_frames:
                state.speech_active = True
                state.consecutive_silence_frames = 0
                if self._on_speech_start:
                    self._on_speech_start()
                return True
            return False

        state.consecutive_speech_frames = 0
        return False

    def reset(self) -> None:
        self.state = VADState()


def detect_speech_segments(
    pcm16: bytes, sample_rate: int, *, frame_ms: int = 30, threshold: float = 220.0
) -> list[tuple[float, float]]:
    """Offline segmentation helper: returns (start_s, end_s) speech segments."""
    frame_size = int(sample_rate * frame_ms / 1000) * 2
    vad = EnergyVAD(threshold=threshold, start_frames=1, end_frames=2)
    segments: list[tuple[float, float]] = []
    start: float | None = None
    for offset in range(0, max(len(pcm16) - frame_size + 1, 0), frame_size):
        active = vad.process_frame(pcm16[offset : offset + frame_size])
        seconds = offset / 2 / sample_rate
        if active and start is None:
            start = seconds
        if not active and start is not None:
            segments.append((start, seconds))
            start = None
    if start is not None:
        segments.append((start, len(pcm16) / 2 / sample_rate))
    return segments


@dataclass
class VADReport:
    """Summary of a full utterance — handy for logging and tests."""

    frames: int = 0
    speech_frames: int = 0
    segments: list[tuple[float, float]] = field(default_factory=list)
