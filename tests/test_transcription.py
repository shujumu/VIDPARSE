from pathlib import Path
import sys

import pytest

import app.transcription as transcription
from app.transcription import TranscriptionError, WhisperTranscriber


def test_transcriber_reports_dependency_availability_without_loading_model(
    tmp_path: Path,
):
    transcriber = WhisperTranscriber(tmp_path, "tiny")

    assert isinstance(transcriber.is_available(), bool)


def test_transcriber_reports_missing_dependency(tmp_path: Path, monkeypatch):
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    transcriber = WhisperTranscriber(model_dir=tmp_path / "models")

    with pytest.raises(TranscriptionError, match="未安装语音识别依赖"):
        transcriber.transcribe(tmp_path / "audio.m4a")


def test_transcriber_falls_back_to_cpu_when_cuda_runtime_is_missing(tmp_path: Path):
    devices = []

    class Segment:
        start = 0.0
        end = 1.25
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
            assert language is None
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

    result = transcriber.transcribe(tmp_path / "audio.m4a")

    assert result.text == "识别结果"
    assert result.segments == [
        transcription.TranscriptSegment(0.0, 1.25, "识别结果")
    ]
    assert devices == ["cuda", "cpu"]


def test_transcriber_falls_back_during_model_initialization(tmp_path: Path):
    devices = []

    class Model:
        def transcribe(self, *_args, **kwargs):
            assert kwargs["language"] is None
            return iter([transcription.TranscriptSegment(0.0, 1.0, "testing")]), None

    def factory(_name, **options):
        devices.append(options["device"])
        if options["device"] == "cuda":
            raise RuntimeError("CUDA driver not found")
        return Model()

    transcriber = WhisperTranscriber(tmp_path, model_factory=factory)
    assert transcriber.transcribe(tmp_path / "audio.m4a").text == "testing"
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


def test_format_srt_uses_sentence_timestamps():
    result = transcription.TranscriptionResult(
        text="第一句。\n第二句。",
        segments=[
            transcription.TranscriptSegment(0.0, 1.25, "第一句。"),
            transcription.TranscriptSegment(1.25, 3.0, "第二句。"),
        ],
    )

    assert transcription.format_srt(result) == (
        "1\n"
        "00:00:00,000 --> 00:00:01,250\n"
        "第一句。\n\n"
        "2\n"
        "00:00:01,250 --> 00:00:03,000\n"
        "第二句。\n"
    )
