from pathlib import Path
import sys

import pytest

from app.transcription import TranscriptionError, WhisperTranscriber


def test_transcriber_reports_missing_dependency(tmp_path: Path, monkeypatch):
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    transcriber = WhisperTranscriber(model_dir=tmp_path / "models")

    with pytest.raises(TranscriptionError, match="未安装语音识别依赖"):
        transcriber.transcribe(tmp_path / "audio.m4a")


def test_transcriber_falls_back_to_cpu_when_cuda_runtime_is_missing(tmp_path: Path):
    devices = []

    class Segment:
        text = "识别结果"

    class Model:
        def __init__(self, device):
            self.device = device

        def transcribe(
            self,
            _path,
            language,
            vad_filter,
            condition_on_previous_text,
        ):
            assert language == "zh"
            assert vad_filter is True
            assert condition_on_previous_text is False
            if self.device == "cuda":
                def failing_segments():
                    raise RuntimeError("cublas64_12.dll is not found")
                    yield

                return failing_segments(), None
            return iter([Segment()]), None

    def factory(_name, **options):
        devices.append(options["device"])
        return Model(options["device"])

    transcriber = WhisperTranscriber(
        model_dir=tmp_path / "models", model_factory=factory
    )

    assert transcriber.transcribe(tmp_path / "audio.m4a") == "识别结果"
    assert devices == ["cuda", "cpu"]


def test_transcriber_rejects_audio_without_clear_speech(tmp_path: Path):
    class Model:
        def transcribe(self, *_args, **_kwargs):
            return iter([]), None

    transcriber = WhisperTranscriber(
        model_dir=tmp_path / "models",
        model_factory=lambda *_args, **_kwargs: Model(),
    )

    with pytest.raises(TranscriptionError, match="未识别到清晰人声"):
        transcriber.transcribe(tmp_path / "silent.wav")
