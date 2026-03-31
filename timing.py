"""Shared helpers for subtitle chunking and timing."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional


def normalize_whitespace(text: str) -> str:
    return " ".join(text.split()).strip()


def word_count(text: str) -> int:
    matches = re.findall(r"\b[\w']+\b", text)
    return max(1, len(matches))


def extract_tokens(text: str) -> List[str]:
    normalized = text.replace("\u2019", "'").replace("\u2018", "'").lower()
    return re.findall(r"[a-z0-9']+", normalized)


def split_sentences(text: str) -> List[str]:
    cleaned = normalize_whitespace(text)
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    return [part.strip() for part in parts if part.strip()]


def ensure_caption_chunks(raw_chunks: Any, narration: str) -> List[str]:
    narration = normalize_whitespace(narration)
    if isinstance(raw_chunks, list):
        cleaned_chunks = [normalize_whitespace(str(chunk)) for chunk in raw_chunks if normalize_whitespace(str(chunk))]
        if cleaned_chunks:
            return cleaned_chunks
    return split_sentences(narration) or [narration]


def _normalized_transcript_words(transcript_words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    normalized_words: List[Dict[str, Any]] = []
    for entry in transcript_words:
        raw_word = str(entry.get("word", ""))
        tokens = extract_tokens(raw_word)
        if not tokens:
            continue
        normalized_words.append(
            {
                "token": tokens[0],
                "start": float(entry["start"]),
                "end": float(entry["end"]),
                "word": raw_word,
            }
        )
    return normalized_words


def _find_token_span(
    transcript_tokens: List[Dict[str, Any]],
    target_tokens: List[str],
    start_index: int,
) -> Optional[tuple[int, int]]:
    if not target_tokens:
        return None
    max_start = len(transcript_tokens) - len(target_tokens) + 1
    for index in range(start_index, max_start):
        window = transcript_tokens[index : index + len(target_tokens)]
        if [item["token"] for item in window] == target_tokens:
            return index, index + len(target_tokens)
    return None


def _build_timeline_from_transcript(
    scene_payload: Dict[str, Any],
    audio_duration: float,
    transcript_payload: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    transcript_words = transcript_payload.get("words")
    if not isinstance(transcript_words, list) or not transcript_words:
        return None

    normalized_words = _normalized_transcript_words(transcript_words)
    if not normalized_words:
        return None

    timeline_scenes: List[Dict[str, Any]] = []
    captions: List[Dict[str, Any]] = []
    transcript_cursor = 0
    current_scene_start = 0.0

    for scene in scene_payload["scenes"]:
        scene_captions: List[Dict[str, Any]] = []
        for chunk in ensure_caption_chunks(scene.get("caption_chunks"), scene["narration"]):
            target_tokens = extract_tokens(chunk)
            span = _find_token_span(normalized_words, target_tokens, transcript_cursor)
            if span is None:
                return None
            start_index, end_index = span
            transcript_cursor = end_index
            caption_entry = {
                "index": len(captions) + 1,
                "text": chunk,
                "start_seconds": round(float(normalized_words[start_index]["start"]), 3),
                "end_seconds": round(float(normalized_words[end_index - 1]["end"]), 3),
            }
            captions.append(caption_entry)
            scene_captions.append(caption_entry)

        if not scene_captions:
            return None

        scene_end = scene_captions[-1]["end_seconds"]
        timeline_scenes.append(
            {
                "scene_number": scene["scene_number"],
                "title": scene["title"],
                "filename": scene["filename"],
                "narration": scene["narration"],
                "caption_chunks": ensure_caption_chunks(scene.get("caption_chunks"), scene["narration"]),
                "start_seconds": round(current_scene_start, 3),
                "end_seconds": round(scene_end, 3),
                "duration_seconds": round(scene_end - current_scene_start, 3),
                "captions": scene_captions,
            }
        )
        current_scene_start = scene_end

    if timeline_scenes:
        timeline_scenes[-1]["end_seconds"] = round(audio_duration, 3)
        timeline_scenes[-1]["duration_seconds"] = round(audio_duration - timeline_scenes[-1]["start_seconds"], 3)
        captions[-1]["end_seconds"] = round(audio_duration, 3)

    return {
        "audio_duration_seconds": round(audio_duration, 3),
        "scene_count": len(timeline_scenes),
        "alignment_source": "transcription_words",
        "scenes": timeline_scenes,
        "captions": captions,
    }


def _build_timeline_heuristic(scene_payload: Dict[str, Any], audio_duration: float) -> Dict[str, Any]:
    scenes = scene_payload["scenes"]
    scene_weights = [word_count(scene["narration"]) for scene in scenes]
    scene_durations = allocate_durations(audio_duration, scene_weights, minimum_seconds=2.5)

    timeline_scenes: List[Dict[str, Any]] = []
    captions: List[Dict[str, Any]] = []
    current_time = 0.0

    for index, scene in enumerate(scenes):
        scene_start = current_time
        scene_duration = scene_durations[index]
        scene_end = audio_duration if index == len(scenes) - 1 else scene_start + scene_duration
        caption_chunks = ensure_caption_chunks(scene.get("caption_chunks"), scene["narration"])
        chunk_weights = [word_count(chunk) for chunk in caption_chunks]
        chunk_durations = allocate_durations(scene_end - scene_start, chunk_weights, minimum_seconds=1.0)

        chunk_start = scene_start
        timeline_captions: List[Dict[str, Any]] = []
        for chunk_index, chunk in enumerate(caption_chunks):
            chunk_end = scene_end if chunk_index == len(caption_chunks) - 1 else chunk_start + chunk_durations[chunk_index]
            caption_entry = {
                "index": len(captions) + 1,
                "text": chunk,
                "start_seconds": round(chunk_start, 3),
                "end_seconds": round(chunk_end, 3),
            }
            captions.append(caption_entry)
            timeline_captions.append(caption_entry)
            chunk_start = chunk_end

        timeline_scenes.append(
            {
                "scene_number": scene["scene_number"],
                "title": scene["title"],
                "filename": scene["filename"],
                "narration": scene["narration"],
                "caption_chunks": caption_chunks,
                "start_seconds": round(scene_start, 3),
                "end_seconds": round(scene_end, 3),
                "duration_seconds": round(scene_end - scene_start, 3),
                "captions": timeline_captions,
            }
        )
        current_time = scene_end

    return {
        "audio_duration_seconds": round(audio_duration, 3),
        "scene_count": len(timeline_scenes),
        "alignment_source": "heuristic",
        "scenes": timeline_scenes,
        "captions": captions,
    }


def format_srt_timestamp(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def ffprobe_duration(audio_path: Path) -> float:
    if shutil.which("ffprobe") is None:
        raise RuntimeError("ffprobe is required but was not found on PATH.")
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return float(result.stdout.strip())


def allocate_durations(total_duration: float, weights: List[int], minimum_seconds: float) -> List[float]:
    item_count = len(weights)
    if item_count == 0:
        return []
    baseline = minimum_seconds * item_count
    if total_duration <= baseline:
        even_duration = total_duration / item_count
        return [even_duration] * item_count

    variable_duration = total_duration - baseline
    total_weight = sum(max(1, weight) for weight in weights)
    durations = [minimum_seconds + variable_duration * (max(1, weight) / total_weight) for weight in weights]
    durations[-1] += total_duration - sum(durations)
    return durations


def build_timeline(
    scene_payload: Dict[str, Any],
    audio_duration: float,
    transcript_payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if transcript_payload:
        aligned_timeline = _build_timeline_from_transcript(scene_payload, audio_duration, transcript_payload)
        if aligned_timeline is not None:
            return aligned_timeline
    return _build_timeline_heuristic(scene_payload, audio_duration)


def build_srt(captions: List[Dict[str, Any]]) -> str:
    blocks: List[str] = []
    for caption in captions:
        blocks.append(
            "\n".join(
                [
                    str(caption["index"]),
                    f"{format_srt_timestamp(caption['start_seconds'])} --> {format_srt_timestamp(caption['end_seconds'])}",
                    caption["text"],
                ]
            )
        )
    return "\n\n".join(blocks) + "\n"
