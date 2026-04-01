"""Create timestamps, captions, and a stitched captioned video for a topic."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List

from timing import build_ass, build_srt, build_timeline, ffprobe_duration
from utils import save_json, save_text


PROJECT_ROOT = Path(__file__).resolve().parent
VIDEO_FPS = 25
VIDEO_SIZE = 1024


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def run_ffmpeg(
    topic_dir: Path,
    timeline: Dict[str, Any],
    audio_path: Path,
    output_path: Path,
    *,
    transition_duration: float,
) -> None:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is required but was not found on PATH.")

    command: List[str] = ["ffmpeg", "-y"]
    scenes = timeline["scenes"]
    if not scenes:
        raise ValueError("No scenes available for stitching.")

    video_filter_parts: List[str] = []
    for index, scene in enumerate(scenes):
        scene_duration = float(scene["duration_seconds"])
        clip_duration = scene_duration + (transition_duration if index < len(scenes) - 1 else 0.0)
        command.extend(
            [
                "-loop",
                "1",
                "-t",
                f"{clip_duration:.3f}",
                "-i",
                str(topic_dir / scene["filename"]),
            ]
        )
        video_filter_parts.append(
            f"[{index}:v]scale={VIDEO_SIZE}:{VIDEO_SIZE}:force_original_aspect_ratio=increase,"
            f"crop={VIDEO_SIZE}:{VIDEO_SIZE},fps={VIDEO_FPS},format=yuv420p[v{index}]"
        )

    audio_input_index = len(scenes)
    command.extend(["-i", str(audio_path)])
    if len(scenes) == 1:
        video_filter_parts.append("[v0]null[video]")
    else:
        cumulative_offset = float(scenes[0]["duration_seconds"])
        video_filter_parts.append(
            f"[v0][v1]xfade=transition=fade:duration={transition_duration:.3f}:offset={cumulative_offset:.3f}[x1]"
        )
        for index in range(2, len(scenes)):
            cumulative_offset += float(scenes[index - 1]["duration_seconds"])
            video_filter_parts.append(
                f"[x{index - 1}][v{index}]xfade=transition=fade:duration={transition_duration:.3f}:offset={cumulative_offset:.3f}[x{index}]"
            )
        video_filter_parts.append(f"[x{len(scenes) - 1}]null[video]")

    command.extend(
        [
            "-filter_complex",
            ";".join(video_filter_parts),
            "-map",
            "[video]",
            "-map",
            f"{audio_input_index}:a",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(output_path),
        ]
    )
    subprocess.run(command, check=True)


def burn_captions(base_video_path: Path, ass_captions_path: Path, output_path: Path) -> None:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is required but was not found on PATH.")

    fonts_dir = (PROJECT_ROOT / "assets" / "fonts").resolve()
    ass_filter = f"ass={ass_captions_path}"
    if fonts_dir.exists():
        ass_filter += f":fontsdir={fonts_dir}"

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(base_video_path),
            "-vf",
            ass_filter,
            "-c:a",
            "copy",
            str(output_path),
        ],
        check=True,
    )


def resolve_topic_dir(*, slug: str | None, topic_dir: str | None) -> Path:
    if topic_dir:
        return Path(topic_dir).expanduser().resolve()
    if slug:
        output_root = (PROJECT_ROOT / "generated_videos").resolve()
        preferred_matches = sorted(path for path in output_root.glob(f"*-{slug}") if path.is_dir())
        if len(preferred_matches) == 1:
            return preferred_matches[0]
        if len(preferred_matches) > 1:
            raise ValueError(f"Multiple topic directories matched slug `{slug}`.")
        legacy_dir = output_root / slug
        if legacy_dir.exists():
            return legacy_dir
        return (output_root / slug).resolve()
    raise ValueError("Provide either --slug or --topic-dir.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Create captions and a stitched captioned video for one topic.")
    parser.add_argument("--slug", type=str, default=None, help="Topic slug under generated_videos/<topic-id>-<slug>/.")
    parser.add_argument("--topic-dir", type=str, default=None, help="Explicit path to a topic output directory.")
    parser.add_argument(
        "--output-name",
        type=str,
        default="final_video_captioned.mp4",
        help="Filename for the stitched captioned MP4 inside the topic directory.",
    )
    parser.add_argument(
        "--transition-duration",
        type=float,
        default=0.8,
        help="Crossfade duration in seconds between scenes.",
    )
    args = parser.parse_args()

    topic_dir = resolve_topic_dir(slug=args.slug, topic_dir=args.topic_dir)
    scene_manifest_path = topic_dir / "scene_manifest.json"
    audio_path = topic_dir / "audio.mp3"
    transcript_path = topic_dir / "transcript_verbose.json"
    timeline_path = topic_dir / "timing_manifest.json"
    captions_path = topic_dir / "captions.srt"
    ass_captions_path = topic_dir / "captions.ass"
    output_path = topic_dir / args.output_name

    if not scene_manifest_path.exists():
        raise FileNotFoundError(f"Missing scene manifest: {scene_manifest_path}")
    if not audio_path.exists():
        raise FileNotFoundError(f"Missing audio file: {audio_path}")

    scene_payload = load_json(scene_manifest_path)
    transcript_payload = load_json(transcript_path) if transcript_path.exists() else None
    audio_duration = ffprobe_duration(audio_path)
    timeline = build_timeline(scene_payload, audio_duration, transcript_payload=transcript_payload)
    if transcript_payload and timeline.get("alignment_source") != "transcript_locked":
        raise ValueError(
            "Transcript-locked caption timing could not be created from transcript words."
        )

    save_json(timeline_path, timeline)
    save_text(captions_path, build_srt(timeline["captions"]))
    save_text(ass_captions_path, build_ass(timeline["captions"], play_res_x=VIDEO_SIZE, play_res_y=VIDEO_SIZE))
    temp_output_path = output_path.with_name(f"{output_path.stem}.tmp_uncaptioned{output_path.suffix}")
    try:
        run_ffmpeg(
            topic_dir,
            timeline,
            audio_path,
            temp_output_path,
            transition_duration=max(0.1, args.transition_duration),
        )
        burn_captions(temp_output_path, ass_captions_path, output_path)
    finally:
        if temp_output_path.exists():
            temp_output_path.unlink()

    result: Dict[str, Any] = {
        "topic_dir": str(topic_dir),
        "audio_duration_seconds": timeline["audio_duration_seconds"],
        "alignment_source": timeline.get("alignment_source"),
        "timing_manifest_path": str(timeline_path),
        "captions_path": str(captions_path),
        "ass_captions_path": str(ass_captions_path),
        "video_path": str(output_path),
    }

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
