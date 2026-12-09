"""Experimental media-analysis endpoints using the main-branch checkpoints."""

import io
import tempfile
import wave
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

router = APIRouter(prefix="/api/trust", tags=["experimental trust signals"])

MAX_MEDIA_BYTES = 20 * 1024 * 1024
MAX_VIDEO_FRAMES = 5
MAX_MEDIA_PIXELS = 50_000_000
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".avi"}
AUDIO_SUFFIXES = {".wav"}


@lru_cache(maxsize=1)
def get_video_detector():
    from trustweather.trust.video_detector import VideoDeepfakeDetector

    return VideoDeepfakeDetector()


@lru_cache(maxsize=1)
def get_audio_detector():
    from trustweather.trust.audio_detector import AudioAuthenticityDetector

    return AudioAuthenticityDetector()


def _model_warning() -> str:
    return (
        "Experimental model signal only. Checkpoints were trained on synthetic/demo "
        "data and are not validated for real-world deepfake decisions. This result "
        "must not trigger or suppress an emergency alert."
    )


def _save_video_frames(upload: Path, destination: Path) -> list[Path]:
    capture = cv2.VideoCapture(str(upload))
    if not capture.isOpened():
        capture.release()
        raise HTTPException(status_code=422, detail="The uploaded video could not be decoded.")

    frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    if frame_count < 1:
        capture.release()
        raise HTTPException(status_code=422, detail="The uploaded video contains no decodable frames.")

    sample_count = min(frame_count, MAX_VIDEO_FRAMES)
    indexes = sorted(set(np.linspace(0, frame_count - 1, num=sample_count, dtype=int).tolist()))
    paths: list[Path] = []
    try:
        for index in indexes:
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
            success, frame = capture.read()
            if not success or frame is None:
                continue
            height, width = frame.shape[:2]
            if width * height > MAX_MEDIA_PIXELS:
                raise HTTPException(status_code=413, detail="Video frame dimensions exceed the analysis limit.")
            frame_path = destination / f"frame-{index}.jpg"
            if not cv2.imwrite(str(frame_path), frame):
                raise HTTPException(status_code=422, detail="A sampled video frame could not be saved for analysis.")
            paths.append(frame_path)
    finally:
        capture.release()

    if not paths:
        raise HTTPException(status_code=422, detail="No video frames could be sampled.")
    return paths


def _validate_wav(data: bytes) -> None:
    try:
        with wave.open(io.BytesIO(data), "rb") as audio:
            if audio.getnframes() == 0 or audio.getframerate() <= 0:
                raise HTTPException(status_code=422, detail="The WAV file has no usable audio frames.")
            if audio.getsampwidth() != 2 or audio.getcomptype() != "NONE":
                raise HTTPException(
                    status_code=415,
                    detail="Audio analysis currently supports uncompressed 16-bit PCM WAV files only.",
                )
    except wave.Error as exc:
        raise HTTPException(status_code=422, detail=f"Invalid WAV file: {exc}") from exc


def _image_dimensions(data: bytes) -> tuple[int, int]:
    try:
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
            if width * height > MAX_MEDIA_PIXELS:
                raise HTTPException(status_code=413, detail="Image dimensions exceed the analysis limit.")
            image.verify()
        return width, height
    except Image.DecompressionBombError as exc:
        raise HTTPException(status_code=413, detail="Image dimensions exceed the analysis limit.") from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(status_code=422, detail="The uploaded image could not be decoded.") from exc


@router.post("/analyze")
def analyze_media(
    media: UploadFile = File(...),
    claim_text: str = Form(default="", max_length=2000),
) -> dict[str, Any]:
    suffix = Path(media.filename or "").suffix.lower()
    supported = IMAGE_SUFFIXES | VIDEO_SUFFIXES | AUDIO_SUFFIXES
    if suffix not in supported:
        raise HTTPException(
            status_code=415,
            detail="Upload a JPG, PNG, WEBP, MP4, MOV, AVI, or WAV file.",
        )

    contents = media.file.read(MAX_MEDIA_BYTES + 1)
    if not contents:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")
    if len(contents) > MAX_MEDIA_BYTES:
        raise HTTPException(status_code=413, detail="Media exceeds the 20 MiB upload limit.")

    with tempfile.TemporaryDirectory(prefix="trustweather-media-") as directory:
        temp_dir = Path(directory)
        input_path = temp_dir / f"upload{suffix}"
        input_path.write_bytes(contents)

        if suffix in IMAGE_SUFFIXES:
            width, height = _image_dimensions(contents)
            with Image.open(io.BytesIO(contents)) as image:
                image_signal = get_video_detector().evaluate_image(image)
            analysis: dict[str, Any] = {
                "media_type": "image",
                "dimensions": {"width": width, "height": height},
                "model_signal": image_signal,
            }
        elif suffix in VIDEO_SUFFIXES:
            frame_paths = _save_video_frames(input_path, temp_dir)
            analysis = {
                "media_type": "video",
                "model_signal": get_video_detector().evaluate_video_or_frames(frame_paths=frame_paths),
            }
        else:
            _validate_wav(contents)
            analysis = {
                "media_type": "audio",
                "model_signal": get_audio_detector().evaluate_audio(audio_path=input_path),
            }

    return {
        **analysis,
        "claim_text": claim_text,
        "review_status": "human_review_required",
        "warning": _model_warning(),
        "file_stored": False,
    }


@router.get("/demo")
def bundled_demo_media() -> dict[str, Any]:
    """Run the audio model against the bundled synthetic replay example."""
    from app.api.national import _REPLAY_FILE

    sample_path = (
        _REPLAY_FILE.parent / "audio" / "evacuate_city_fake.wav"
    )
    result = get_audio_detector().evaluate_audio(audio_path=sample_path)
    return {
        "media_type": "audio",
        "model_signal": result,
        "is_replay": True,
        "is_mock": True,
        "review_status": "human_review_required",
        "fixture_note": "The synthetic fixture's intended label is not a guaranteed model result.",
        "warning": _model_warning(),
    }
