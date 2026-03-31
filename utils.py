"""Utility helpers for the EduVideo asset pipeline."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Optional, TypeVar


T = TypeVar("T")


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def slugify(text: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return normalized or "topic"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, payload: Any) -> None:
    ensure_dir(path.parent)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def save_text(path: Path, payload: str) -> None:
    ensure_dir(path.parent)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(payload, encoding="utf-8")
    tmp_path.replace(path)


def save_bytes(path: Path, payload: bytes) -> None:
    ensure_dir(path.parent)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_bytes(payload)
    tmp_path.replace(path)


def utc_timestamp() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def approx_tokens(text: str) -> int:
    return max(1, round(len(text) / 4))


def strip_code_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 3:
            cleaned = "\n".join(lines[1:-1]).strip()
    return cleaned


def parse_json_response(text: str) -> Any:
    cleaned = strip_code_fences(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    object_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if object_match:
        return json.loads(object_match.group(0))

    array_match = re.search(r"\[.*\]", cleaned, re.DOTALL)
    if array_match:
        return json.loads(array_match.group(0))

    raise ValueError("Could not parse JSON from model response.")


def retry_call(
    operation: Callable[[], T],
    *,
    retries: int,
    base_delay: float,
    operation_name: str,
) -> T:
    last_error: Optional[Exception] = None
    for attempt in range(1, retries + 1):
        try:
            return operation()
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt >= retries:
                break
            sleep_seconds = base_delay * (2 ** (attempt - 1))
            print(f"[retry] {operation_name} failed on attempt {attempt}/{retries}: {exc}")
            time.sleep(sleep_seconds)
    assert last_error is not None
    raise last_error


def flatten_script_for_tts(script_payload: Dict[str, Any]) -> str:
    script = script_payload["script"]
    segments = [
        script["hook"].strip(),
        script["explanation"].strip(),
        " ".join(item.strip() for item in script["five_whys_analysis"]),
        script["insight_takeaway"].strip(),
    ]
    return "\n\n".join(segment for segment in segments if segment)


def format_script_txt(script_payload: Dict[str, Any]) -> str:
    script = script_payload["script"]
    lines = [
        f"HOOK (0-3s): {script['hook'].strip()}",
        "",
        f"EXPLANATION (3-30s): {script['explanation'].strip()}",
        "",
        "5WHYS ANALYSIS (30-60s):",
    ]
    lines.extend(f"- Why {index}: {item.strip()}" for index, item in enumerate(script["five_whys_analysis"], start=1))
    lines.extend(
        [
            "",
            f"INSIGHT / TAKEAWAY (60-90s): {script['insight_takeaway'].strip()}",
            "",
        ]
    )
    return "\n".join(lines)


def collect_existing_scene_images(topic_dir: Path) -> Iterable[Path]:
    return sorted(topic_dir.glob("scene_*.png"))


def maybe_float(value: str | None) -> Optional[float]:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    return float(value)


def safe_int(value: str | None, default: int) -> int:
    if value is None or not value.strip():
        return default
    return int(value)


def safe_float(value: str | None, default: float) -> float:
    if value is None or not value.strip():
        return default
    return float(value)
