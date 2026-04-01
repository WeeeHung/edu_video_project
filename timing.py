"""Shared helpers for subtitle chunking, timing, and highlighted caption rendering."""

from __future__ import annotations

import difflib
import re
import shutil
import subprocess
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional


CAPTION_MAX_WORDS = 6
CAPTION_MIN_WORDS = 2
CAPTION_MAX_CHARS = 28
ASS_STYLE_NAME = "Caption"
ASS_FONT_NAME = "Montserrat ExtraBold"
ASS_FONT_SIZE = 88
ASS_MARGIN_L = 44
ASS_MARGIN_R = 44
ASS_MARGIN_V = 330
ASS_OUTLINE = 3
ASS_BOX_COLOR = "&H50000000"
ASS_HIGHLIGHT_COLOR = "&H0088FF00&"
ASS_BOX_SIDE_PADDING = r"\h\h"
# Invisible second line when using a single visible text line (1–2 words) so block height matches multi-line captions.
ASS_INVISIBLE_SECOND_LINE = r"{\alpha&HFF&}{\r}\h"
# No automatic line wrapping: only explicit \N breaks lines (avoids extra rows from long half-lines).
ASS_NO_WRAP_PREFIX = r"{\q2}"
WEAK_BOUNDARY_WORDS = {
    "a",
    "an",
    "and",
    "as",
    "at",
    "by",
    "for",
    "from",
    "in",
    "into",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
}


def normalize_whitespace(text: str) -> str:
    return " ".join(text.split()).strip()


def _normalize_token_text(text: str) -> str:
    normalized = text.replace("\u2019", "'").replace("\u2018", "'")
    normalized = unicodedata.normalize("NFKD", normalized)
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    return normalized.lower()


def word_count(text: str) -> int:
    matches = re.findall(r"\b[\w']+\b", text)
    return max(1, len(matches))


def extract_tokens(text: str) -> List[str]:
    normalized = _normalize_token_text(text)
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)*", normalized)


def _canonicalize_token(token: str) -> str:
    token = _normalize_token_text(token).strip()
    token = token.strip("'")
    if token.endswith("'s") and len(token) > 2:
        token = token[:-2]
    return token


def _tokens_equivalent(left: str, right: str) -> bool:
    left_token = _canonicalize_token(left)
    right_token = _canonicalize_token(right)
    if not left_token or not right_token:
        return False
    if left_token == right_token:
        return True
    shorter, longer = sorted((left_token, right_token), key=len)
    if len(shorter) >= 4 and (longer.startswith(shorter) or longer.endswith(shorter)):
        return True
    if len(shorter) >= 4 and shorter[0] == longer[0]:
        return difflib.SequenceMatcher(a=left_token, b=right_token).ratio() >= 0.75
    return False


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


def _format_caption_display_text(text: str) -> str:
    cleaned = normalize_whitespace(text)
    if not cleaned:
        return ""
    return re.sub(r"(?<=\w)\s*(?:--|—|–)\s*(?=\w)", " -- ", cleaned)


def _display_text_length(words: List[str]) -> int:
    return len(_format_caption_display_text(" ".join(words)))


def _is_weak_boundary_word(word: str) -> bool:
    tokens = extract_tokens(word)
    return bool(tokens) and tokens[-1] in WEAK_BOUNDARY_WORDS


def _can_fit_chunk(
    words: List[str],
    max_words: int = CAPTION_MAX_WORDS,
    max_chars: int = CAPTION_MAX_CHARS,
    overflow_chars: int = 0,
) -> bool:
    return len(words) <= max_words and _display_text_length(words) <= max_chars + overflow_chars


def _rebalance_chunk_boundaries(chunks: List[List[str]]) -> None:
    if len(chunks) < 2:
        return

    for index in range(len(chunks) - 1):
        current = chunks[index]
        following = chunks[index + 1]

        while (
            len(following) > CAPTION_MIN_WORDS
            and following
            and _is_weak_boundary_word(following[0])
            and _can_fit_chunk([*current, following[0]], overflow_chars=4)
        ):
            current.append(following.pop(0))

    for index in range(len(chunks) - 1):
        current = chunks[index]
        following = chunks[index + 1]

        while (
            len(current) > CAPTION_MIN_WORDS
            and current
            and _is_weak_boundary_word(current[-1])
            and _can_fit_chunk([current[-1], *following], overflow_chars=4)
        ):
            following.insert(0, current.pop())

    for index in range(len(chunks) - 1, 0, -1):
        current = chunks[index]
        previous = chunks[index - 1]

        while (
            len(current) < CAPTION_MIN_WORDS
            and len(previous) > CAPTION_MIN_WORDS
            and _can_fit_chunk([previous[-1], *current])
        ):
            current.insert(0, previous.pop())

    for index in range(len(chunks) - 1, 0, -1):
        current = chunks[index]
        previous = chunks[index - 1]

        if (
            len(current) < CAPTION_MIN_WORDS
            and len(previous) < CAPTION_MAX_WORDS
            and _display_text_length([*previous, *current]) <= CAPTION_MAX_CHARS + 4
        ):
            previous.extend(current)
            current.clear()


def _rebalance_word_groups(
    words: List[str],
    max_words: int = CAPTION_MAX_WORDS,
    max_chars: int = CAPTION_MAX_CHARS,
) -> List[str]:
    if not words:
        return []

    raw_chunks: List[List[str]] = []
    current_chunk: List[str] = []

    for word in words:
        if not current_chunk:
            current_chunk = [word]
            continue

        candidate = [*current_chunk, word]
        if _can_fit_chunk(candidate, max_words=max_words, max_chars=max_chars):
            current_chunk = candidate
            continue

        raw_chunks.append(current_chunk)
        current_chunk = [word]

    if current_chunk:
        raw_chunks.append(current_chunk)

    _rebalance_chunk_boundaries(raw_chunks)
    return [" ".join(chunk) for chunk in raw_chunks if chunk]


def _split_chunk_for_display(text: str) -> List[str]:
    words = split_display_words(text)
    if not words:
        return []
    return _rebalance_word_groups(words)


def _caption_chunks_match_narration(chunks: List[str], narration: str) -> bool:
    return extract_tokens(" ".join(chunks)) == extract_tokens(narration)


def _caption_chunks_for_transcript(raw_chunks: Any, narration: str) -> List[str]:
    preferred_chunks = ensure_caption_chunks(raw_chunks, narration)
    if _caption_chunks_match_narration(preferred_chunks, narration):
        return preferred_chunks
    exact_chunks = _split_chunk_for_display(narration)
    return exact_chunks or [normalize_whitespace(narration)]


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
        if all(_tokens_equivalent(str(window_item["token"]), target_token) for window_item, target_token in zip(window, target_tokens)):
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


def _transcript_segments(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    raw_segments = payload.get("segments")
    if not isinstance(raw_segments, list):
        return []

    segments: List[Dict[str, Any]] = []
    for entry in raw_segments:
        if not isinstance(entry, dict):
            continue
        text = normalize_whitespace(str(entry.get("text", "")))
        if not text:
            continue
        try:
            start_seconds = float(entry["start"])
            end_seconds = float(entry["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if end_seconds <= start_seconds:
            continue
        token_count = len(extract_tokens(text))
        segments.append(
            {
                "text": text,
                "start": start_seconds,
                "end": end_seconds,
                "weight": max(1, token_count),
            }
        )
    return segments


def _transcript_word_entries(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    raw_words = payload.get("words")
    if not isinstance(raw_words, list):
        return []

    words: List[Dict[str, Any]] = []
    for entry in raw_words:
        if not isinstance(entry, dict):
            continue
        text = normalize_whitespace(str(entry.get("word", "")))
        if not text:
            continue
        try:
            start_seconds = float(entry["start"])
            end_seconds = float(entry["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if end_seconds < start_seconds:
            continue
        words.append({"text": text, "start": start_seconds, "end": end_seconds, "weight": max(1, len(extract_tokens(text)))})
    return words


def _allocate_item_counts(total_items: int, weights: List[int]) -> List[int]:
    if total_items <= 0 or not weights:
        return [0] * len(weights)

    normalized_weights = [max(1, weight) for weight in weights]
    remaining_items = total_items
    remaining_weight = sum(normalized_weights)
    counts: List[int] = []

    for index, weight in enumerate(normalized_weights):
        remaining_slots = len(normalized_weights) - index
        if index == len(normalized_weights) - 1:
            count = remaining_items
        else:
            min_count = 1 if remaining_items >= remaining_slots else 0
            max_count = remaining_items - max(0, remaining_slots - 1)
            proportional = round(remaining_items * (weight / remaining_weight))
            count = max(min_count, proportional)
            count = min(max_count, count)
        counts.append(count)
        remaining_items -= count
        remaining_weight -= weight

    return counts


def _build_transcript_backed_word_timings(chunk: str, transcript_words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    word_entries = _caption_word_entries(chunk)
    if not word_entries or not transcript_words:
        return []

    counts = _allocate_item_counts(len(transcript_words), [max(1, len(entry["tokens"])) for entry in word_entries])
    if any(count <= 0 for count in counts):
        return []

    timings: List[Dict[str, Any]] = []
    cursor = 0
    for word_entry, count in zip(word_entries, counts):
        assigned_words = transcript_words[cursor : cursor + count]
        if not assigned_words:
            return []
        timings.append(
            {
                "text": word_entry["text"],
                "start_seconds": round(float(assigned_words[0]["start"]), 3),
                "end_seconds": round(float(assigned_words[-1]["end"]), 3),
            }
        )
        cursor += count
    return timings


def _build_captions_from_transcript_words(transcript_payload: Dict[str, Any], *, audio_duration: float) -> List[Dict[str, Any]]:
    transcript_words = _transcript_word_entries(transcript_payload)
    if not transcript_words:
        return []

    chunk_texts = _rebalance_word_groups([word["text"] for word in transcript_words])
    if not chunk_texts:
        return []

    captions: List[Dict[str, Any]] = []
    word_cursor = 0
    for chunk_text in chunk_texts:
        chunk_word_count = len(split_display_words(chunk_text))
        chunk_words = transcript_words[word_cursor : word_cursor + chunk_word_count]
        if not chunk_words:
            break
        word_cursor += chunk_word_count
        caption_words = [
            {
                "text": word["text"],
                "start_seconds": round(float(word["start"]), 3),
                "end_seconds": round(float(word["end"]), 3),
            }
            for word in chunk_words
        ]
        captions.append(
            {
                "index": len(captions) + 1,
                "text": normalize_whitespace(" ".join(word["text"] for word in chunk_words)),
                "start_seconds": round(float(chunk_words[0]["start"]), 3),
                "end_seconds": round(float(chunk_words[-1]["end"]), 3),
                "words": caption_words,
            }
        )

    if captions:
        captions[-1]["end_seconds"] = round(audio_duration, 3)
        if captions[-1]["words"]:
            captions[-1]["words"][-1]["end_seconds"] = round(audio_duration, 3)
    return captions


def _build_scene_windows(scene_payload: Dict[str, Any], audio_duration: float) -> List[Dict[str, Any]]:
    scenes = scene_payload["scenes"]
    scene_weights = [word_count(scene["narration"]) for scene in scenes]
    scene_durations = allocate_durations(audio_duration, scene_weights, minimum_seconds=2.5)

    timeline_scenes: List[Dict[str, Any]] = []
    current_time = 0.0
    for index, scene in enumerate(scenes):
        scene_start = current_time
        scene_duration = scene_durations[index]
        scene_end = audio_duration if index == len(scenes) - 1 else scene_start + scene_duration
        timeline_scenes.append(
            {
                "scene_number": scene["scene_number"],
                "title": scene["title"],
                "filename": scene["filename"],
                "narration": scene["narration"],
                "caption_chunks": ensure_caption_chunks(scene.get("caption_chunks"), scene["narration"]),
                "start_seconds": round(scene_start, 3),
                "end_seconds": round(scene_end, 3),
                "duration_seconds": round(scene_end - scene_start, 3),
                "captions": [],
            }
        )
        current_time = scene_end
    return timeline_scenes


def _assign_captions_to_scenes(
    captions: List[Dict[str, Any]], timeline_scenes: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    if not timeline_scenes:
        return timeline_scenes

    scene_index = 0
    for caption in captions:
        midpoint = (float(caption["start_seconds"]) + float(caption["end_seconds"])) / 2
        while scene_index < len(timeline_scenes) - 1 and midpoint >= float(timeline_scenes[scene_index]["end_seconds"]):
            scene_index += 1
        timeline_scenes[scene_index]["captions"].append(caption)
    return timeline_scenes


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
    captions = _build_captions_from_transcript_words(transcript_payload, audio_duration=audio_duration)
    if not captions:
        return None
    timeline_scenes = _build_scene_windows(scene_payload, audio_duration)
    if not timeline_scenes:
        return None
    timeline_scenes = _assign_captions_to_scenes(captions, timeline_scenes)
    return {
        "audio_duration_seconds": round(audio_duration, 3),
        "scene_count": len(timeline_scenes),
        "alignment_source": "transcript_locked",
        "scenes": timeline_scenes,
        "captions": captions,
    }


def _build_timeline_from_transcript_word_spans(
    scene_payload: Dict[str, Any],
    audio_duration: float,
    transcript_payload: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    transcript_words = _transcript_word_entries(transcript_payload)
    scenes = scene_payload["scenes"]
    if not transcript_words or not scenes:
        return None

    scene_weights = [max(1, len(_caption_word_entries(scene["narration"]))) for scene in scenes]
    scene_word_counts = _allocate_item_counts(len(transcript_words), scene_weights)
    if any(count <= 0 for count in scene_word_counts):
        return None

    timeline_scenes: List[Dict[str, Any]] = []
    captions: List[Dict[str, Any]] = []
    current_scene_start = 0.0
    transcript_cursor = 0

    for scene, scene_word_count in zip(scenes, scene_word_counts):
        caption_chunks = _caption_chunks_for_transcript(scene.get("caption_chunks"), scene["narration"])
        if not caption_chunks:
            return None

        scene_transcript_words = transcript_words[transcript_cursor : transcript_cursor + scene_word_count]
        if not scene_transcript_words:
            return None
        transcript_cursor += scene_word_count

        chunk_weights = [max(1, len(_caption_word_entries(chunk))) for chunk in caption_chunks]
        chunk_word_counts = _allocate_item_counts(len(scene_transcript_words), chunk_weights)
        if any(count <= 0 for count in chunk_word_counts):
            return None

        scene_captions: List[Dict[str, Any]] = []
        chunk_cursor = 0
        for chunk, chunk_word_count in zip(caption_chunks, chunk_word_counts):
            chunk_transcript_words = scene_transcript_words[chunk_cursor : chunk_cursor + chunk_word_count]
            if not chunk_transcript_words:
                return None
            chunk_cursor += chunk_word_count

            chunk_word_timings = _build_transcript_backed_word_timings(chunk, chunk_transcript_words)
            if not chunk_word_timings:
                return None

            caption_entry = {
                "index": len(captions) + 1,
                "text": chunk,
                "start_seconds": round(float(chunk_transcript_words[0]["start"]), 3),
                "end_seconds": round(float(chunk_transcript_words[-1]["end"]), 3),
                "words": chunk_word_timings,
            }
            captions.append(caption_entry)
            scene_captions.append(caption_entry)

        scene_end = round(float(scene_captions[-1]["end_seconds"]), 3)
        timeline_scenes.append(
            {
                "scene_number": scene["scene_number"],
                "title": scene["title"],
                "filename": scene["filename"],
                "narration": scene["narration"],
                "caption_chunks": caption_chunks,
                "start_seconds": round(current_scene_start, 3),
                "end_seconds": scene_end,
                "duration_seconds": round(scene_end - current_scene_start, 3),
                "captions": scene_captions,
            }
        )
        current_scene_start = scene_end

    _extend_last_caption_to_audio_duration(captions, timeline_scenes, audio_duration)
    return {
        "audio_duration_seconds": round(audio_duration, 3),
        "scene_count": len(timeline_scenes),
        "alignment_source": "transcription_word_spans",
        "scenes": timeline_scenes,
        "captions": captions,
    }


def _build_timeline_from_segments(
    scene_payload: Dict[str, Any],
    audio_duration: float,
    transcript_payload: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    transcript_segments = _transcript_segments(transcript_payload)
    if not transcript_segments:
        return None

    scenes = scene_payload["scenes"]
    if not scenes:
        return None

    scene_weights = [max(1, len(extract_tokens(scene["narration"]))) for scene in scenes]
    timeline_scenes: List[Dict[str, Any]] = []
    captions: List[Dict[str, Any]] = []
    current_scene_start = 0.0
    segment_cursor = 0

    for scene_index, scene in enumerate(scenes):
        caption_chunks = _caption_chunks_for_transcript(scene.get("caption_chunks"), scene["narration"])
        if not caption_chunks:
            return None
        if segment_cursor >= len(transcript_segments):
            return None

        remaining_scene_count = len(scenes) - scene_index
        if scene_index == len(scenes) - 1:
            scene_segments = transcript_segments[segment_cursor:]
            segment_cursor = len(transcript_segments)
        else:
            remaining_segment_weight = sum(segment["weight"] for segment in transcript_segments[segment_cursor:])
            remaining_scene_weight = sum(scene_weights[scene_index:])
            target_weight = remaining_segment_weight * (scene_weights[scene_index] / remaining_scene_weight)
            max_end = len(transcript_segments) - (remaining_scene_count - 1)

            best_end = segment_cursor + 1
            consumed_weight = 0.0
            best_distance = None
            for end_index in range(segment_cursor, max_end):
                consumed_weight += transcript_segments[end_index]["weight"]
                candidate_end = end_index + 1
                distance = abs(consumed_weight - target_weight)
                if best_distance is None or distance < best_distance:
                    best_distance = distance
                    best_end = candidate_end

            scene_segments = transcript_segments[segment_cursor:best_end]
            segment_cursor = best_end

        scene_end = round(float(scene_segments[-1]["end"]), 3)
        scene_duration = max(0.0, scene_end - current_scene_start)
        chunk_weights = [word_count(chunk) for chunk in caption_chunks]
        chunk_durations = allocate_durations(scene_duration, chunk_weights, minimum_seconds=0.0)

        chunk_start = current_scene_start
        scene_captions: List[Dict[str, Any]] = []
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
            scene_captions.append(caption_entry)
            chunk_start = chunk_end

        timeline_scenes.append(
            {
                "scene_number": scene["scene_number"],
                "title": scene["title"],
                "filename": scene["filename"],
                "narration": scene["narration"],
                "caption_chunks": caption_chunks,
                "start_seconds": round(current_scene_start, 3),
                "end_seconds": scene_end,
                "duration_seconds": round(scene_end - current_scene_start, 3),
                "captions": scene_captions,
            }
        )
        current_scene_start = scene_end

    _extend_last_caption_to_audio_duration(captions, timeline_scenes, audio_duration)
    return {
        "audio_duration_seconds": round(audio_duration, 3),
        "scene_count": len(timeline_scenes),
        "alignment_source": "transcription_segments",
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
                    _format_caption_display_text(caption["text"]),
                ]
            )
        )
    return "\n\n".join(blocks) + "\n"


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def _karaoke_breakpoints(words: List[Dict[str, Any]], caption_end: float) -> List[float]:
    """Strictly increasing times so each word's Dialogue [b[i], b[i+1]) never overlaps the next event.

    Transcript words often share start times or have end > next start; the previous karaoke rule
    max(word.end, next.start) caused stacked simultaneous lines and vertical jumping.
    """
    n = len(words)
    if n == 0:
        return []
    end = float(caption_end)
    min_gap = 0.02
    breakpoints: List[float] = [float(words[0]["start_seconds"])]
    for i in range(1, n):
        t = float(words[i]["start_seconds"])
        t = max(t, breakpoints[-1] + min_gap)
        breakpoints.append(t)
    breakpoints.append(end)
    return breakpoints


def _build_highlight_text(words: List[Dict[str, Any]], active_index: int) -> str:
    """Word highlight uses color only (no scale/bold) to avoid reflow jitter when the active word changes."""
    rendered_words: List[str] = []
    for index, word in enumerate(words):
        escaped_word = _escape_ass_text(_format_caption_display_text(str(word["text"])))
        if index == active_index:
            rendered_words.append(rf"{{\c{ASS_HIGHLIGHT_COLOR}}}" + escaped_word + r"{\r}")
        else:
            rendered_words.append(escaped_word)

    if not rendered_words:
        return ""

    n = len(rendered_words)
    if n == 1:
        line1 = ASS_BOX_SIDE_PADDING + rendered_words[0] + ASS_BOX_SIDE_PADDING
        return ASS_NO_WRAP_PREFIX + line1 + r"\N" + ASS_INVISIBLE_SECOND_LINE

    if n == 2:
        line1 = ASS_BOX_SIDE_PADDING + " ".join(rendered_words) + ASS_BOX_SIDE_PADDING
        return ASS_NO_WRAP_PREFIX + line1 + r"\N" + ASS_INVISIBLE_SECOND_LINE

    mid = (n + 1) // 2
    line1 = ASS_BOX_SIDE_PADDING + " ".join(rendered_words[:mid]) + ASS_BOX_SIDE_PADDING
    line2 = ASS_BOX_SIDE_PADDING + " ".join(rendered_words[mid:]) + ASS_BOX_SIDE_PADDING
    return ASS_NO_WRAP_PREFIX + line1 + r"\N" + line2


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
            f"Style: {ASS_STYLE_NAME},{ASS_FONT_NAME},{ASS_FONT_SIZE},&H00FFFFFF,&H00FFFFFF,&H00000000,{ASS_BOX_COLOR},-1,0,0,0,100,100,0,0,3,{ASS_OUTLINE},0,2,{ASS_MARGIN_L},{ASS_MARGIN_R},{ASS_MARGIN_V},1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )

    events: List[str] = []
    # Sequential starts so no two Dialogue lines overlap (e.g. last word of chunk N and first word of N+1
    # at the same timestamp would stack and flicker).
    last_dialogue_end = 0.0
    for caption in captions:
        words = caption.get("words") or _build_heuristic_word_timings(
            caption["text"],
            float(caption["start_seconds"]),
            float(caption["end_seconds"]),
        )
        caption_end = float(caption["end_seconds"])
        b = _karaoke_breakpoints(words, caption_end)
        for index, _ in enumerate(words):
            start_seconds = max(b[index], last_dialogue_end)
            end_seconds = b[index + 1]
            if end_seconds <= start_seconds:
                end_seconds = start_seconds + 0.02
            last_dialogue_end = end_seconds
            events.append(
                "Dialogue: 0,"
                f"{format_ass_timestamp(start_seconds)},"
                f"{format_ass_timestamp(end_seconds)},"
                f"{ASS_STYLE_NAME},,0,0,0,,"
                f"{_build_highlight_text(words, index)}"
            )

    return header + ("\n" + "\n".join(events) if events else "") + "\n"
