"""Audio stream helpers: WAV/PCM conversion and framing (stdlib only).

Python 3.10 compatible and 3.13-safe: the deprecated ``audioop`` module is
deliberately avoided; RMS/energy maths use the ``array`` module.
"""

from __future__ import annotations

import array
import base64
import wave
from dataclasses import dataclass
from io import BytesIO

TARGET_SAMPLE_RATE = 16_000


class AudioFormatError(ValueError):
    """Raised when an audio payload cannot be parsed."""


@dataclass(frozen=True)
class AudioFrame:
    """A chunk of mono 16-bit PCM."""

    pcm16: bytes
    sample_rate: int
    duration_ms: float

    @classmethod
    def from_pcm(cls, pcm16: bytes, sample_rate: int) -> AudioFrame:
        samples = len(pcm16) // 2
        return cls(
            pcm16=pcm16, sample_rate=sample_rate, duration_ms=(samples / sample_rate) * 1000 if sample_rate else 0.0
        )


def pcm16_to_wav(pcm16: bytes, sample_rate: int = TARGET_SAMPLE_RATE, channels: int = 1) -> bytes:
    """Wrap raw PCM16LE bytes in a WAV container."""
    buffer = BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm16)
    return buffer.getvalue()


def wav_to_pcm16(wav_bytes: bytes) -> tuple[bytes, int]:
    """Extract mono 16-bit PCM and the sample rate from a WAV blob."""
    try:
        with wave.open(BytesIO(wav_bytes), "rb") as wav:
            sample_rate = wav.getframerate()
            channels = wav.getnchannels()
            sample_width = wav.getsampwidth()
            if sample_width != 2:
                raise AudioFormatError(f"unsupported sample width: {sample_width * 8} bits")
            frames = wav.readframes(wav.getnframes())
    except (wave.Error, EOFError) as exc:
        raise AudioFormatError(f"invalid WAV payload: {exc}") from exc
    if channels > 1:
        frames = _downmix(frames, channels)
    return frames, sample_rate


def rms_energy(pcm16: bytes) -> float:
    """Root-mean-square energy of a PCM16LE frame (0..32767)."""
    samples = array.array("h")
    samples.frombytes(pcm16[: len(pcm16) - (len(pcm16) % 2)])
    if not samples:
        return 0.0
    total = 0
    for sample in samples:
        total += sample * sample
    return (total / len(samples)) ** 0.5


def resample_linear(pcm16: bytes, from_rate: int, to_rate: int = TARGET_SAMPLE_RATE) -> bytes:
    """Cheap linear resampler for mono PCM16 (adequate for VAD/STT input)."""
    if from_rate == to_rate or from_rate <= 0:
        return pcm16
    samples = array.array("h")
    samples.frombytes(pcm16[: len(pcm16) - (len(pcm16) % 2)])
    if len(samples) < 2:
        return pcm16
    ratio = to_rate / from_rate
    out_length = max(1, int(len(samples) * ratio))
    out = array.array("h", bytes(2 * out_length))
    for index in range(out_length):
        pos = index / ratio
        left = int(pos)
        right = min(left + 1, len(samples) - 1)
        frac = pos - left
        out[index] = int(samples[left] * (1 - frac) + samples[right] * frac)
    return out.tobytes()


def _downmix(frames: bytes, channels: int) -> bytes:
    samples = array.array("h")
    samples.frombytes(frames[: len(frames) - (len(frames) % 2)])
    out = array.array("h", bytes(2 * (len(samples) // channels)))
    for index in range(len(out)):
        start = index * channels
        out[index] = int(sum(samples[start : start + channels]) / channels)
    return out.tobytes()


def encode_audio_b64(pcm16: bytes) -> str:
    return base64.b64encode(pcm16).decode("ascii")


def decode_audio_b64(payload: str) -> bytes:
    try:
        return base64.b64decode(payload, validate=True)
    except Exception as exc:
        raise AudioFormatError(f"invalid base64 audio payload: {exc}") from exc


__all__ = [
    "TARGET_SAMPLE_RATE",
    "AudioFormatError",
    "AudioFrame",
    "decode_audio_b64",
    "encode_audio_b64",
    "pcm16_to_wav",
    "resample_linear",
    "rms_energy",
    "wav_to_pcm16",
]
