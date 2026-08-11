from pathlib import Path
from typing import Any, Callable


class TranscriptionError(RuntimeError):
    pass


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
    def _render(model, audio_path: Path) -> str:
        segments, _info = model.transcribe(
            str(audio_path),
            language="zh",
            vad_filter=True,
            condition_on_previous_text=False,
        )
        transcript = "\n".join(
            segment.text.strip()
            for segment in segments
            if segment.text.strip()
        )
        if not transcript:
            raise TranscriptionError("未识别到清晰人声")
        return transcript

    def transcribe(self, audio_path: Path) -> str:
        if self._model is None:
            self._model = self._load_model(self._device)
        try:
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
