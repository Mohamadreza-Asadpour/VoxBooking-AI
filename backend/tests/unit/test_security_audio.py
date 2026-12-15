"""Unit tests: security helpers, logging redaction, VAD and audio utils."""

from app.core.security import (
    constant_time_equals,
    hash_password,
    new_booking_reference,
    verify_password,
)


class TestPasswordsAndTokens:
    def test_hash_and_verify(self):
        stored = hash_password("s3cret-value")
        assert verify_password("s3cret-value", stored)
        assert not verify_password("wrong-password", stored)

    def test_unique_salts(self):
        assert hash_password("same") != hash_password("same")

    def test_malformed_stored_hash(self):
        assert not verify_password("x", "not-a-hash")

    def test_constant_time_equals(self):
        assert constant_time_equals("abc", "abc")
        assert not constant_time_equals("abc", "abd")
        assert not constant_time_equals(None, "abc")
        assert not constant_time_equals("", "")

    def test_booking_reference_format(self):
        for _ in range(50):
            reference = new_booking_reference()
            assert reference.startswith("VX-") and len(reference) == 9
            assert not any(ch in reference for ch in "0O1I")


class TestSecretRedaction:
    def test_filter_scrubs_secrets(self):
        import logging

        from app.core.logging import SecretRedactionFilter

        f = SecretRedactionFilter(["supersecretkey123"])
        record = logging.LogRecord("t", logging.INFO, "p", 1, "auth failed for supersecretkey123", None, None)
        assert f.filter(record)
        assert "supersecretkey123" not in record.getMessage()
        assert "***REDACTED***" in record.getMessage()

    def test_redact_mapping(self):
        from app.core.logging import redact_mapping

        cleaned = redact_mapping({"api_key": "value123", "model": "gpt"})
        assert cleaned["api_key"] == "***REDACTED***"
        assert cleaned["model"] == "gpt"


class TestVAD:
    def test_speech_detection_with_hysteresis(self):
        import struct

        from app.voice.vad import EnergyVAD

        vad = EnergyVAD(threshold=150.0, start_frames=2, end_frames=3)
        loud = struct.pack("<h", 3000) * 160
        quiet = struct.pack("<h", 0) * 160

        assert not vad.process_frame(quiet)  # silence
        assert not vad.process_frame(loud)  # 1 loud frame: not yet speech
        assert vad.process_frame(loud)  # 2nd loud frame starts speech
        assert vad.process_frame(quiet)  # within release window
        assert vad.process_frame(quiet)
        assert not vad.process_frame(quiet)  # 3 quiet frames end speech

    def test_offline_segments(self):
        import struct

        from app.voice.vad import detect_speech_segments

        rate = 16000
        silence = struct.pack("<h", 0) * rate  # 1s silence
        speech = struct.pack("<h", 3000) * rate  # 1s speech
        segments = detect_speech_segments(silence + speech + silence, rate)
        assert len(segments) == 1
        start, end = segments[0]
        assert 0.9 <= start <= 1.1 and 1.9 <= end <= 2.1


class TestAudioStream:
    def test_wav_roundtrip(self):
        import struct

        from app.voice.audio_stream import pcm16_to_wav, rms_energy, wav_to_pcm16

        pcm = struct.pack("<h", 2500) * 800
        wav = pcm16_to_wav(pcm, sample_rate=8000)
        back, rate = wav_to_pcm16(wav)
        assert rate == 8000
        assert rms_energy(back) > 2000

    def test_resample(self):
        import struct

        from app.voice.audio_stream import resample_linear

        pcm = struct.pack("<h", 1000) * 800  # 800 samples @ 8k
        up = resample_linear(pcm, 8000, 16000)
        assert len(up) // 2 == 1600

    def test_invalid_base64(self):
        import pytest

        from app.voice.audio_stream import AudioFormatError, decode_audio_b64

        with pytest.raises(AudioFormatError):
            decode_audio_b64("!!!not-base64!!!")
