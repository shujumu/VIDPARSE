from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from typing import Any, Callable


class TranscriptionError(RuntimeError):
    pass


@dataclass(frozen=True)
class TranscriptSegment:
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    segments: list[TranscriptSegment]


def _srt_timestamp(seconds: float) -> str:
    total_ms = round(max(0.0, seconds) * 1000)
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, milliseconds = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{milliseconds:03}"


def format_srt(result: TranscriptionResult) -> str:
    blocks = [
        "\n".join(
            (
                str(index),
                f"{_srt_timestamp(segment.start)} --> {_srt_timestamp(segment.end)}",
                segment.text,
            )
        )
        for index, segment in enumerate(result.segments, start=1)
    ]
    return "\n\n".join(blocks) + "\n"


class WhisperTranscriber:
    def __init__(
        self,
        model_dir: Path,
        model_name: str = "large-v3-turbo",
        model_factory: Callable[..., Any] | None = None,
    ):
        self.model_dir = model_dir
        self.model_name = model_name
        self.model_factory = model_factory
        self._model = None
        self._device = "cuda"

    def is_available(self) -> bool:
        return self.model_factory is not None or find_spec("faster_whisper") is not None

    def _factory(self) -> Callable[..., Any]:
        if self.model_factory is not None:
            return self.model_factory
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise TranscriptionError(
                "未安装语音识别依赖，请安装 faster-whisper"
            ) from exc
        return WhisperModel

    def _load_model(self, device: str):
        self.model_dir.mkdir(parents=True, exist_ok=True)
        return self._factory()(
            self.model_name,
            device=device,
            compute_type="float16" if device == "cuda" else "int8",
            download_root=str(self.model_dir),
        )

    @staticmethod
    def _render(model, audio_path: Path) -> TranscriptionResult:
        segments, _info = model.transcribe(
            str(audio_path),
            language=None,
            vad_filter=True,
            condition_on_previous_text=False,
        )
        transcript_segments = [
            TranscriptSegment(segment.start, segment.end, segment.text.strip())
            for segment in segments
            if segment.text.strip()
        ]
        if not transcript_segments:
            raise TranscriptionError("未识别到清晰人声")
        return TranscriptionResult(
            text="\n".join(segment.text for segment in transcript_segments),
            segments=transcript_segments,
        )

    def transcribe(self, audio_path: Path) -> TranscriptionResult:
        try:
            if self._model is None:
                self._model = self._load_model(self._device)
            return self._render(self._model, audio_path)
        except RuntimeError as exc:
            lowered = str(exc).lower()
            if self._device != "cuda" or not any(
                marker in lowered for marker in ("cublas", "cudnn", "cuda")
            ):
                raise
            self._device = "cpu"
            self._model = self._load_model("cpu")
            return self._render(self._model, audio_path)
