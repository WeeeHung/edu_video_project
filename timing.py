"""Shared helpers for subtitle chunking, timing, and highlighted caption rendering."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional


CAPTION_MAX_WORDS = 4
ASS_STYLE_NAME = "Caption"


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


def split_display_words(text: str) -> List[str]:
    cleaned = normalize_whitespace(text)
    if not cleaned:
        return []
    return [part for part in cleaned.split(" ") if part]


def _rebalance_word_groups(words: List[str], max_words: int = CAPTION_MAX_WORDS) -> List[str]:
    if not words:
        return []
    chunk_count = max(1, (len(words) + max_words - 1) // max_words)
    base_size = len(words) // chunk_count
    remainder = len(words) % chunk_count
    chunks: List[str] = []
    cursor = 0
    for index in range(chunk_count):
        chunk_size = base_size + (1 if index < remainder else 0)
        chunk_words = words[cursor : cursor + chunk_size]
        if chunk_words:
            chunks.append(" ".join(chunk_words))
        cursor += chunk_size
    return chunks


def _split_chunk_for_display(text: str) -> List[str]:
    words = split_display_words(text)
    if not words:
        return []
    return _rebalance_word_groups(words)


def ensure_caption_chunks(raw_chunks: Any, narration: str) -> List[str]:
    narration = normalize_whitespace(narration)
    source_chunks: List[str] = []
    if isinstance(raw_chunks, list):
        source_chunks = [normalize_whitespace(str(chunk)) for chunk in raw_chunks if normalize_whitespace(str(chunk))]
    if not source_chunks:
        source_chunks = split_sentences(narration) or [narration]

    caption_chunks: List[str] = []
    for chunk in source_chunks:
        caption_chunks.extend(_split_chunk_for_display(chunk))
    return caption_chunks or [narration]


def _expanded_transcript_tokens(transcript_words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    expanded_tokens: List[Dict[str, Any]] = []
    for entry in transcript_words:
        raw_word = normalize_whitespace(str(entry.get("word", "")))
        tokens = extract_tokens(raw_word)
        if not tokens:
            continue
        start_seconds = float(entry["start"])
        end_seconds = float(entry["end"])
        for token in tokens:
            expanded_tokens.append(
                {
                    "token": token,
                    "start": start_seconds,
                    "end": end_seconds,
                    "word": raw_word,
                }
            )
    return expanded_tokens


def _caption_word_entries(text: str) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    for display_word in split_display_words(text):
        tokens = extract_tokens(display_word)
        if not tokens:
            continue
        entries.append({"text": display_word, "tokens": tokens})
    return entries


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


def _align_caption_words(
    chunk: str,
    transcript_tokens: List[Dict[str, Any]],
    transcript_cursor: int,
) -> Optional[Dict[str, Any]]:
    word_entries = _caption_word_entries(chunk)
    target_tokens = [token for word in word_entries for token in word["tokens"]]
    span = _find_token_span(transcript_tokens, target_tokens, transcript_cursor)
    if span is None:
        return None

    start_index, end_index = span
    token_cursor = start_index
    aligned_words: List[Dict[str, Any]] = []
    for word_entry in word_entries:
        token_count = len(word_entry["tokens"])
        word_tokens = transcript_tokens[token_cursor : token_cursor + token_count]
        aligned_words.append(
            {
                "text": word_entry["text"],
                "start_seconds": round(float(word_tokens[0]["start"]), 3),
                "end_seconds": round(float(word_tokens[-1]["end"]), 3),
            }
        )
        token_cursor += token_count

    return {
        "text": chunk,
        "start_seconds": round(float(transcript_tokens[start_index]["start"]), 3),
        "end_seconds": round(float(transcript_tokens[end_index - 1]["end"]), 3),
        "words": aligned_words,
        "transcript_end_index": end_index,
    }


def _word_weight(text: str) -> int:
    tokens = extract_tokens(text)
    if tokens:
        return max(1, sum(len(token) for token in tokens))
    return max(1, len(normalize_whitespace(text)))


def _build_heuristic_word_timings(chunk: str, chunk_start: float, chunk_end: float) -> List[Dict[str, Any]]:
    word_entries = _caption_word_entries(chunk)
    if not word_entries:
        return []

    durations = allocate_durations(
        chunk_end - chunk_start,
        [_word_weight(word_entry["text"]) for word_entry in word_entries],
        minimum_seconds=0.0,
    )

    current_time = chunk_start
    words: List[Dict[str, Any]] = []
    for index, word_entry in enumerate(word_entries):
        word_end = chunk_end if index == len(word_entries) - 1 else current_time + durations[index]
        words.append(
            {
                "text": word_entry["text"],
                "start_seconds": round(current_time, 3),
                "end_seconds": round(word_end, 3),
            }
        )
        current_time = word_end
    return words


def _extend_last_caption_to_audio_duration(captions: List[Dict[str, Any]], timeline_scenes: List[Dict[str, Any]], audio_duration: float) -> None:
    if not captions or not timeline_scenes:
        return
    rounded_audio_duration = round(audio_duration, 3)
    captions[-1]["end_seconds"] = rounded_audio_duration
    if captions[-1].get("words"):
        captions[-1]["words"][-1]["end_seconds"] = rounded_audio_duration
    timeline_scenes[-1]["end_seconds"] = rounded_audio_duration
    timeline_scenes[-1]["duration_seconds"] = round(rounded_audio_duration - timeline_scenes[-1]["start_seconds"], 3)


def _build_timeline_from_transcript(
    scene_payload: Dict[str, Any],
    audio_duration: float,
    transcript_payload: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    transcript_words = transcript_payload.get("words")
    if not isinstance(transcript_words, list) or not transcript_words:
        return None

    transcript_tokens = _expanded_transcript_tokens(transcript_words)
    if not transcript_tokens:
        return None

    timeline_scenes: List[Dict[str, Any]] = []
    captions: List[Dict[str, Any]] = []
    transcript_cursor = 0
    current_scene_start = 0.0

    for scene in scene_payload["scenes"]:
        caption_chunks = ensure_caption_chunks(scene.get("caption_chunks"), scene["narration"])
        scene_captions: List[Dict[str, Any]] = []
        for chunk in caption_chunks:
            aligned_caption = _align_caption_words(chunk, transcript_tokens, transcript_cursor)
            if aligned_caption is None:
                return None
            transcript_cursor = aligned_caption.pop("transcript_end_index")
            caption_entry = {
                "index": len(captions) + 1,
                **aligned_caption,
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
                "caption_chunks": caption_chunks,
                "start_seconds": round(current_scene_start, 3),
                "end_seconds": round(scene_end, 3),
                "duration_seconds": round(scene_end - current_scene_start, 3),
                "captions": scene_captions,
            }
        )
        current_scene_start = scene_end

    _extend_last_caption_to_audio_duration(captions, timeline_scenes, audio_duration)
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
                "words": _build_heuristic_word_timings(chunk, chunk_start, chunk_end),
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

    _extend_last_caption_to_audio_duration(captions, timeline_scenes, audio_duration)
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


def format_ass_timestamp(seconds: float) -> str:
    centiseconds = max(0, round(seconds * 100))
    hours, remainder = divmod(centiseconds, 360_000)
    minutes, remainder = divmod(remainder, 6_000)
    secs, centis = divmod(remainder, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"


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


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def _build_highlight_text(words: List[Dict[str, Any]], active_index: int) -> str:
    rendered_words: List[str] = []
    for index, word in enumerate(words):
        escaped_word = _escape_ass_text(str(word["text"]))
        if index == active_index:
            rendered_words.append(r"{\c&H0000FFFF&\b1}" + escaped_word + r"{\r}")
        else:
            rendered_words.append(escaped_word)
    return " ".join(rendered_words)


def build_ass(captions: List[Dict[str, Any]], play_res_x: int = 1024, play_res_y: int = 1024) -> str:
    header = "\n".join(
        [
            "[Script Info]",
            "ScriptType: v4.00+",
            f"PlayResX: {play_res_x}",
            f"PlayResY: {play_res_y}",
            "WrapStyle: 2",
            "ScaledBorderAndShadow: yes",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
            "MarginR, MarginV, Encoding",
            f"Style: {ASS_STYLE_NAME},Arial,58,&H00FFFFFF,&H00808080,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,5,0,2,70,70,110,1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )

    events: List[str] = []
    for caption in captions:
        words = caption.get("words") or _build_heuristic_word_timings(
            caption["text"],
            float(caption["start_seconds"]),
            float(caption["end_seconds"]),
        )
        for index, word in enumerate(words):
            start_seconds = float(word["start_seconds"])
            next_start = float(words[index + 1]["start_seconds"]) if index < len(words) - 1 else float(caption["end_seconds"])
            end_seconds = max(float(word["end_seconds"]), next_start)
            if end_seconds <= start_seconds:
                end_seconds = start_seconds + 0.05
            events.append(
                "Dialogue: 0,"
                f"{format_ass_timestamp(start_seconds)},"
                f"{format_ass_timestamp(end_seconds)},"
                f"{ASS_STYLE_NAME},,0,0,0,,"
                f"{_build_highlight_text(words, index)}"
            )

    return header + ("\n" + "\n".join(events) if events else "") + "\n"
