"""Raw Python asset-generation pipeline for EduVideo."""

from __future__ import annotations

import argparse
import base64
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from dotenv import load_dotenv
from openai import OpenAI

from prompts import (
    DIGITAL_PAINTING_STYLE,
    build_image_prompt,
    build_research_prompt,
    build_scene_prompt,
    build_script_prompt,
    build_tts_instructions,
)
from timing import build_ass, build_srt, build_timeline, ensure_caption_chunks, extract_tokens, ffprobe_duration
from utils import (
    approx_tokens,
    collect_existing_scene_images,
    ensure_dir,
    flatten_scene_narrations,
    format_script_txt,
    load_json,
    maybe_float,
    parse_json_response,
    retry_call,
    safe_bool,
    safe_float,
    safe_int,
    save_json,
    save_text,
    topic_output_dir_name,
    utc_timestamp,
)


TEXT_MODEL_PRICING = {
    "gpt-4.1-mini": {"input_per_1m": 0.40, "output_per_1m": 1.60},
    "gpt-4o-mini": {"input_per_1m": 0.15, "output_per_1m": 0.60},
}


@dataclass
class PipelineConfig:
    project_root: Path
    topics_file: Path
    output_dir: Path
    script_model: str
    image_model: str
    tts_model: str
    transcription_model: str
    tts_voice: str
    image_size: str
    image_quality: str
    image_format: str
    image_count_per_scene: int
    topic_workers: int
    text_stage_limit: int
    image_stage_limit: int
    audio_stage_limit: int
    max_retries: int
    transcription_retries: int
    retry_base_delay: float
    min_scenes: int
    max_scenes: int
    research_use_web_search: bool
    est_image_cost_usd_per_image: Optional[float]
    est_tts_cost_usd_per_1k_chars: Optional[float]

    @classmethod
    def from_env(cls, project_root: Optional[Path] = None) -> "PipelineConfig":
        root = project_root or Path(__file__).resolve().parent
        load_dotenv(root / ".env")
        return cls(
            project_root=root,
            topics_file=(root / os.getenv("EDU_TOPICS_FILE", "topics.json")).resolve(),
            output_dir=(root / os.getenv("EDU_OUTPUT_DIR", "generated_videos")).resolve(),
            script_model=os.getenv("EDU_SCRIPT_MODEL", "gpt-4.1-mini"),
            image_model=os.getenv("EDU_IMAGE_MODEL", "gpt-image-1"),
            tts_model=os.getenv("EDU_TTS_MODEL", "gpt-4o-mini-tts"),
            transcription_model=os.getenv("EDU_TRANSCRIPTION_MODEL", "whisper-1"),
            tts_voice=os.getenv("EDU_TTS_VOICE", "marin"),
            image_size=os.getenv("EDU_IMAGE_SIZE", "1024x1024"),
            image_quality=os.getenv("EDU_IMAGE_QUALITY", "medium"),
            image_format=os.getenv("EDU_IMAGE_FORMAT", "png"),
            image_count_per_scene=safe_int(os.getenv("EDU_IMAGE_COUNT_PER_SCENE"), 1),
            topic_workers=safe_int(os.getenv("EDU_TOPIC_WORKERS"), 8),
            text_stage_limit=safe_int(os.getenv("EDU_TEXT_STAGE_LIMIT"), 8),
            image_stage_limit=safe_int(os.getenv("EDU_IMAGE_STAGE_LIMIT"), 3),
            audio_stage_limit=safe_int(os.getenv("EDU_AUDIO_STAGE_LIMIT"), 1),
            max_retries=safe_int(os.getenv("EDU_MAX_RETRIES"), 4),
            transcription_retries=safe_int(os.getenv("EDU_TRANSCRIPTION_RETRIES"), 5),
            retry_base_delay=safe_float(os.getenv("EDU_RETRY_BASE_DELAY"), 2.0),
            min_scenes=safe_int(os.getenv("EDU_DEFAULT_SCENE_MIN"), 4),
            max_scenes=safe_int(os.getenv("EDU_DEFAULT_SCENE_MAX"), 6),
            research_use_web_search=safe_bool(os.getenv("EDU_RESEARCH_USE_WEB_SEARCH"), True),
            est_image_cost_usd_per_image=maybe_float(os.getenv("EDU_EST_IMAGE_COST_USD_PER_IMAGE")),
            est_tts_cost_usd_per_1k_chars=maybe_float(os.getenv("EDU_EST_TTS_COST_USD_PER_1K_CHARS")),
        )


class EduVideoPipeline:
    def __init__(self, config: PipelineConfig) -> None:
        self.config = config
        self.client = OpenAI()
        self.text_stage_sem = threading.BoundedSemaphore(config.text_stage_limit)
        self.image_stage_sem = threading.BoundedSemaphore(config.image_stage_limit)
        self.audio_stage_sem = threading.BoundedSemaphore(config.audio_stage_limit)
        self.speech_stage_lock = threading.Lock()
        self.stats_lock = threading.Lock()
        self.stats: Dict[str, Any] = {
            "topics_total": 0,
            "topics_completed": 0,
            "topics_failed": 0,
            "topics_skipped": 0,
            "images_generated": 0,
            "audio_generated": 0,
            "estimated_cost_usd": 0.0,
        }
        self._ensure_layout()

    def _ensure_layout(self) -> None:
        ensure_dir(self.config.project_root)
        ensure_dir(self.config.output_dir)

    def load_topics(self) -> List[Dict[str, Any]]:
        payload = load_json(self.config.topics_file)
        if isinstance(payload, dict):
            topics = payload.get("topics", [])
        else:
            topics = payload
        if not isinstance(topics, list):
            raise ValueError("topics.json must contain a list or a top-level {'topics': [...]} object.")
        return topics

    def select_topics(
        self,
        *,
        limit: Optional[int] = None,
        start_index: int = 0,
        topic_id: Optional[str] = None,
        slug: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        topics = self.load_topics()
        if topic_id:
            topics = [topic for topic in topics if topic.get("id") == topic_id]
        if slug:
            topics = [topic for topic in topics if topic.get("slug") == slug]
        if start_index:
            topics = topics[start_index:]
        if limit is not None:
            topics = topics[:limit]
        return topics

    def run_all(
        self,
        *,
        limit: Optional[int] = None,
        start_index: int = 0,
        resume: bool = True,
        force: bool = False,
    ) -> Dict[str, Any]:
        topics = self.select_topics(limit=limit, start_index=start_index)
        self.stats["topics_total"] = len(topics)
        if not topics:
            return {"message": "No topics selected.", "stats": self.stats}

        results: List[Dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=self.config.topic_workers) as executor:
            futures = {
                executor.submit(self.generate_topic_assets, topic, resume=resume, force=force): topic
                for topic in topics
            }
            for future in as_completed(futures):
                topic = futures[future]
                try:
                    result = future.result()
                    results.append(result)
                except Exception as exc:  # noqa: BLE001
                    with self.stats_lock:
                        self.stats["topics_failed"] += 1
                    print(f"[error] topic {topic.get('id')} failed: {exc}")
        return {"results": results, "stats": self.stats}

    def run_single(
        self,
        *,
        topic_id: Optional[str] = None,
        slug: Optional[str] = None,
        resume: bool = True,
        force: bool = False,
    ) -> Dict[str, Any]:
        topics = self.select_topics(topic_id=topic_id, slug=slug, limit=1)
        if not topics:
            raise ValueError("Could not find a matching topic in topics.json.")
        return self.generate_topic_assets(topics[0], resume=resume, force=force)

    def generate_topic_assets(self, topic: Dict[str, Any], *, resume: bool, force: bool) -> Dict[str, Any]:
        topic_dir = self._resolve_topic_dir(topic)
        metadata_path = topic_dir / "metadata.json"
        research_path = topic_dir / "research.json"
        script_payload_path = topic_dir / "script_payload.json"
        script_txt_path = topic_dir / "script.txt"
        scene_manifest_path = topic_dir / "scene_manifest.json"
        audio_path = topic_dir / "audio.mp3"
        transcript_path = topic_dir / "transcript_verbose.json"
        timing_manifest_path = topic_dir / "timing_manifest.json"
        captions_path = topic_dir / "captions.srt"
        ass_captions_path = topic_dir / "captions.ass"

        metadata = self._load_or_initialize_metadata(topic, metadata_path)
        metadata["run"]["updated_at"] = utc_timestamp()
        save_json(metadata_path, metadata)

        required_complete_stages = [
            "research",
            "script",
            "scene_plan",
            "images",
            "audio",
            "transcription",
            "timing",
            "qa",
            "overall",
        ]
        if resume and not force and all(metadata["status"].get(stage_name) == "complete" for stage_name in required_complete_stages):
            with self.stats_lock:
                self.stats["topics_skipped"] += 1
            return metadata

        try:
            research_payload = self._maybe_generate_research(topic, metadata, metadata_path, research_path, resume, force)
            script_payload = self._maybe_generate_script(
                topic, research_payload, metadata, metadata_path, script_payload_path, script_txt_path, resume, force
            )
            scene_payload = self._maybe_generate_scene_plan(
                topic, script_payload, metadata, metadata_path, scene_manifest_path, resume, force
            )
            self._maybe_generate_images(topic_dir, scene_payload, metadata, metadata_path, resume, force)
            self._maybe_generate_audio(scene_payload, metadata, metadata_path, audio_path, resume, force)
            transcript_payload = self._maybe_generate_transcription(
                scene_payload,
                metadata,
                metadata_path,
                audio_path,
                transcript_path,
                resume,
                force,
            )
            self._write_timing_assets(
                scene_payload,
                metadata,
                metadata_path,
                audio_path,
                timing_manifest_path,
                captions_path,
                ass_captions_path,
                transcript_payload,
            )
            self._run_qa(topic_dir, scene_payload, metadata, metadata_path, audio_path)

            metadata["status"]["overall"] = "complete"
            metadata["run"]["updated_at"] = utc_timestamp()
            metadata["run"]["last_error"] = None
            save_json(metadata_path, metadata)
            with self.stats_lock:
                self.stats["topics_completed"] += 1
            return metadata
        except Exception as exc:  # noqa: BLE001
            metadata["status"]["overall"] = "failed"
            metadata["run"]["updated_at"] = utc_timestamp()
            metadata["run"]["last_error"] = str(exc)
            save_json(metadata_path, metadata)
            raise

    def _resolve_topic_dir(self, topic: Dict[str, Any]) -> Path:
        preferred_dir = self.config.output_dir / topic_output_dir_name(str(topic["id"]), str(topic["slug"]))
        legacy_dir = self.config.output_dir / str(topic["slug"])
        if preferred_dir.exists():
            return ensure_dir(preferred_dir)
        if legacy_dir.exists():
            legacy_dir.rename(preferred_dir)
            return ensure_dir(preferred_dir)
        return ensure_dir(preferred_dir)

    def _load_or_initialize_metadata(self, topic: Dict[str, Any], metadata_path: Path) -> Dict[str, Any]:
        if metadata_path.exists():
            metadata = load_json(metadata_path)
        else:
            metadata = {
                "topic": topic,
                "status": {
                    "research": "pending",
                    "script": "pending",
                    "scene_plan": "pending",
                    "images": "pending",
                    "audio": "pending",
                    "transcription": "pending",
                    "timing": "pending",
                    "qa": "pending",
                    "overall": "pending",
                },
                "artifacts": {},
                "usage": {
                    "text_input_tokens": 0,
                    "text_output_tokens": 0,
                    "estimated_cost_usd": 0.0,
                    "stage_costs_usd": {},
                },
                "qa": {"warnings": [], "checks": {}},
                "run": {"started_at": utc_timestamp(), "updated_at": utc_timestamp()},
            }
        metadata.setdefault("status", {})
        for stage_name in ["research", "script", "scene_plan", "images", "audio", "transcription", "timing", "qa", "overall"]:
            metadata["status"].setdefault(stage_name, "pending")
        metadata.setdefault("artifacts", {})
        return metadata

    def _maybe_generate_research(
        self,
        topic: Dict[str, Any],
        metadata: Dict[str, Any],
        metadata_path: Path,
        research_path: Path,
        resume: bool,
        force: bool,
    ) -> Dict[str, Any]:
        if resume and not force and research_path.exists() and metadata["status"]["research"] == "complete":
            return load_json(research_path)

        prompt = build_research_prompt(topic)
        payload, response = self._json_completion(prompt, operation_name=f"research:{topic['id']}", use_research=True)
        payload["sources"] = self._merge_research_sources(
            payload.get("sources"),
            self._extract_url_citations(response),
        )
        save_json(research_path, payload)
        metadata["status"]["research"] = "complete"
        metadata["artifacts"]["research_path"] = str(research_path)
        self._capture_text_usage(metadata, response, stage_name="research")
        save_json(metadata_path, metadata)
        return payload

    def _maybe_generate_script(
        self,
        topic: Dict[str, Any],
        research_payload: Dict[str, Any],
        metadata: Dict[str, Any],
        metadata_path: Path,
        script_payload_path: Path,
        script_txt_path: Path,
        resume: bool,
        force: bool,
    ) -> Dict[str, Any]:
        if resume and not force and script_payload_path.exists() and metadata["status"]["script"] == "complete":
            payload = load_json(script_payload_path)
            try:
                self._validate_script_payload(payload)
            except (KeyError, TypeError, ValueError):
                pass
            else:
                save_text(script_txt_path, format_script_txt(payload))
                return payload

        prompt = build_script_prompt(topic, research_payload)
        payload, response = self._json_completion(
            prompt,
            operation_name=f"script:{topic['id']}",
            validator=self._validate_script_payload,
        )
        save_json(script_payload_path, payload)
        save_text(script_txt_path, format_script_txt(payload))
        metadata["status"]["script"] = "complete"
        metadata["artifacts"]["script_payload_path"] = str(script_payload_path)
        metadata["artifacts"]["script_txt_path"] = str(script_txt_path)
        self._capture_text_usage(metadata, response, stage_name="script")
        save_json(metadata_path, metadata)
        return payload

    def _maybe_generate_scene_plan(
        self,
        topic: Dict[str, Any],
        script_payload: Dict[str, Any],
        metadata: Dict[str, Any],
        metadata_path: Path,
        scene_manifest_path: Path,
        resume: bool,
        force: bool,
    ) -> Dict[str, Any]:
        if resume and not force and scene_manifest_path.exists() and metadata["status"]["scene_plan"] == "complete":
            payload = load_json(scene_manifest_path)
            payload = self._finalize_scene_payload(payload)
            save_json(scene_manifest_path, payload)
            return payload

        prompt = build_scene_prompt(topic, script_payload, self.config.min_scenes, self.config.max_scenes)
        payload, response = self._json_completion(
            prompt,
            operation_name=f"scene_plan:{topic['id']}",
            validator=self._validate_scene_payload,
        )
        payload = self._finalize_scene_payload(payload)
        save_json(scene_manifest_path, payload)
        metadata["status"]["scene_plan"] = "complete"
        metadata["artifacts"]["scene_manifest_path"] = str(scene_manifest_path)
        self._capture_text_usage(metadata, response, stage_name="scene_plan")
        save_json(metadata_path, metadata)
        return payload

    @staticmethod
    def _finalize_scene_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
        payload.setdefault("style_preamble", DIGITAL_PAINTING_STYLE)
        for index, scene in enumerate(payload["scenes"], start=1):
            scene["scene_number"] = index
            scene["filename"] = f"scene_{index:02d}.png"
            scene["caption_chunks"] = ensure_caption_chunks(scene.get("caption_chunks"), scene["narration"])
        return payload

    def _maybe_generate_images(
        self,
        topic_dir: Path,
        scene_payload: Dict[str, Any],
        metadata: Dict[str, Any],
        metadata_path: Path,
        resume: bool,
        force: bool,
    ) -> None:
        style_preamble = scene_payload["style_preamble"]
        generated_files: List[str] = []
        for scene in scene_payload["scenes"]:
            filename = scene["filename"]
            image_path = topic_dir / filename
            if resume and not force and image_path.exists():
                generated_files.append(str(image_path))
                continue

            prompt = build_image_prompt(style_preamble, scene)
            image_bytes = self._image_generation(prompt, operation_name=f"image:{metadata['topic']['id']}:{filename}")
            image_path.write_bytes(image_bytes)
            generated_files.append(str(image_path))
            with self.stats_lock:
                self.stats["images_generated"] += 1
            self._capture_estimated_image_cost(metadata, count=1)
            save_json(metadata_path, metadata)

        metadata["status"]["images"] = "complete"
        metadata["artifacts"]["scene_images"] = generated_files
        save_json(metadata_path, metadata)

    def _maybe_generate_audio(
        self,
        scene_payload: Dict[str, Any],
        metadata: Dict[str, Any],
        metadata_path: Path,
        audio_path: Path,
        resume: bool,
        force: bool,
    ) -> None:
        if resume and not force and audio_path.exists() and metadata["status"]["audio"] == "complete":
            return

        narration = flatten_scene_narrations(scene_payload)
        self._audio_generation(narration, audio_path, operation_name=f"audio:{metadata['topic']['id']}")
        metadata["status"]["audio"] = "complete"
        metadata["artifacts"]["audio_path"] = str(audio_path)
        metadata["artifacts"]["audio_characters"] = len(narration)
        self._capture_estimated_tts_cost(metadata, len(narration))
        with self.stats_lock:
            self.stats["audio_generated"] += 1
        save_json(metadata_path, metadata)

    def _run_qa(
        self,
        topic_dir: Path,
        scene_payload: Dict[str, Any],
        metadata: Dict[str, Any],
        metadata_path: Path,
        audio_path: Path,
    ) -> None:
        warnings: List[str] = []
        scene_images = list(collect_existing_scene_images(topic_dir))
        scenes = scene_payload["scenes"]
        if len(scenes) < self.config.min_scenes or len(scenes) > self.config.max_scenes:
            warnings.append("Scene count fell outside configured range.")
        if len(scene_images) != len(scenes):
            warnings.append("Generated image count does not match scene count.")
        if not audio_path.exists():
            warnings.append("Audio file is missing.")
        if metadata["status"].get("transcription") != "complete":
            warnings.append("Timestamped transcription is missing.")
        for scene in scenes:
            if len(scene.get("image_prompt", "").split()) < 8:
                warnings.append(f"Scene {scene['scene_number']} image prompt looks too short.")
            if not scene.get("caption_chunks"):
                warnings.append(f"Scene {scene['scene_number']} is missing caption chunks.")

        metadata["qa"] = {
            "warnings": warnings,
            "checks": {
                "scene_count": len(scenes),
                "image_count": len(scene_images),
                "audio_exists": audio_path.exists(),
            },
        }
        metadata["status"]["qa"] = "complete"
        save_json(metadata_path, metadata)

    def _maybe_generate_transcription(
        self,
        scene_payload: Dict[str, Any],
        metadata: Dict[str, Any],
        metadata_path: Path,
        audio_path: Path,
        transcript_path: Path,
        resume: bool,
        force: bool,
    ) -> Dict[str, Any]:
        if resume and not force and transcript_path.exists() and metadata["status"]["transcription"] == "complete":
            cached_payload = load_json(transcript_path)
            if self._has_word_timestamps(cached_payload):
                return cached_payload

        narration = flatten_scene_narrations(scene_payload)
        def operation() -> Dict[str, Any]:
            with self.speech_stage_lock:
                with self.audio_stage_sem:
                    client = OpenAI()
                    with audio_path.open("rb") as audio_file:
                        response = client.audio.transcriptions.create(
                            file=audio_file,
                            model=self.config.transcription_model,
                            language="en",
                            prompt=narration,
                            response_format="verbose_json",
                            timestamp_granularities=["word", "segment"],
                            temperature=0,
                        )

            if hasattr(response, "model_dump"):
                payload = response.model_dump(mode="json")
            else:
                payload = json.loads(str(response))

            if not self._has_word_timestamps(payload):
                raise ValueError(
                    f"Transcription model `{self.config.transcription_model}` did not return word timestamps. "
                    "Configure EDU_TRANSCRIPTION_MODEL to a verbose_json-compatible OpenAI STT model with word timestamps."
                )
            return payload

        payload = retry_call(
            operation,
            retries=self.config.transcription_retries,
            base_delay=self.config.retry_base_delay,
            operation_name=f"transcription:{metadata['topic']['id']}",
        )

        save_json(transcript_path, payload)
        metadata["status"]["transcription"] = "complete"
        metadata["artifacts"]["transcript_path"] = str(transcript_path)
        save_json(metadata_path, metadata)
        return payload

    def _write_timing_assets(
        self,
        scene_payload: Dict[str, Any],
        metadata: Dict[str, Any],
        metadata_path: Path,
        audio_path: Path,
        timing_manifest_path: Path,
        captions_path: Path,
        ass_captions_path: Path,
        transcript_payload: Optional[Dict[str, Any]],
    ) -> None:
        if not audio_path.exists():
            return

        audio_duration = ffprobe_duration(audio_path)
        timeline = build_timeline(scene_payload, audio_duration, transcript_payload=transcript_payload)
        if transcript_payload and timeline.get("alignment_source") != "transcript_locked":
            raise ValueError(
                "Transcript-locked caption timing could not be created from transcript words."
            )
        save_json(timing_manifest_path, timeline)
        save_text(captions_path, build_srt(timeline["captions"]))
        save_text(ass_captions_path, build_ass(timeline["captions"]))
        metadata["status"]["timing"] = "complete"
        metadata["artifacts"]["timing_manifest_path"] = str(timing_manifest_path)
        metadata["artifacts"]["captions_path"] = str(captions_path)
        metadata["artifacts"]["ass_captions_path"] = str(ass_captions_path)
        save_json(metadata_path, metadata)

    def _text_completion(self, prompt: str, *, operation_name: str) -> Any:
        def operation() -> Any:
            with self.text_stage_sem:
                return self.client.responses.create(
                    model=self.config.script_model,
                    input=prompt,
                    text={"format": {"type": "json_object"}},
                )

        return retry_call(
            operation,
            retries=self.config.max_retries,
            base_delay=self.config.retry_base_delay,
            operation_name=operation_name,
        )

    def _research_completion(self, prompt: str, *, operation_name: str) -> Any:
        def operation() -> Any:
            with self.text_stage_sem:
                # Web search and JSON text format cannot be combined on the Responses API
                # (400: "Web Search cannot be used with JSON mode."). Prompt still asks for
                # JSON-only; _json_completion parses it with parse_json_response.
                request_kwargs: Dict[str, Any] = {
                    "model": self.config.script_model,
                    "input": prompt,
                }
                if self.config.research_use_web_search:
                    request_kwargs["tools"] = [{"type": "web_search"}]
                    # gpt-5.x may default to JSON output when `text` is omitted; that
                    # conflicts with web search (400: "Web Search cannot be used with JSON mode").
                    request_kwargs["text"] = {"format": {"type": "text"}}
                else:
                    request_kwargs["text"] = {"format": {"type": "json_object"}}
                return self.client.responses.create(**request_kwargs)

        return retry_call(
            operation,
            retries=self.config.max_retries,
            base_delay=self.config.retry_base_delay,
            operation_name=operation_name,
        )

    def _image_generation(self, prompt: str, *, operation_name: str) -> bytes:
        def operation() -> bytes:
            with self.image_stage_sem:
                response = self.client.images.generate(
                    model=self.config.image_model,
                    prompt=prompt,
                    size=self.config.image_size,
                    quality=self.config.image_quality,
                    n=self.config.image_count_per_scene,
                )
            data = response.data[0]
            if getattr(data, "b64_json", None):
                return base64.b64decode(data.b64_json)
            raise ValueError("Image response did not contain b64_json data.")

        return retry_call(
            operation,
            retries=self.config.max_retries,
            base_delay=self.config.retry_base_delay,
            operation_name=operation_name,
        )

    def _json_completion(
        self,
        prompt: str,
        *,
        operation_name: str,
        validator: Optional[Callable[[Dict[str, Any]], None]] = None,
        use_research: bool = False,
    ) -> tuple[Dict[str, Any], Any]:
        completion = self._research_completion if use_research else self._text_completion

        def operation() -> tuple[Dict[str, Any], Any]:
            response = completion(prompt, operation_name=operation_name)
            payload = parse_json_response(self._response_text(response))
            if validator is not None:
                validator(payload)
            return payload, response

        return retry_call(
            operation,
            retries=self.config.max_retries,
            base_delay=self.config.retry_base_delay,
            operation_name=operation_name,
        )

    def _audio_generation(self, narration: str, audio_path: Path, *, operation_name: str) -> None:
        def operation() -> None:
            with self.speech_stage_lock:
                with self.audio_stage_sem:
                    client = OpenAI()
                    with client.audio.speech.with_streaming_response.create(
                        model=self.config.tts_model,
                        voice=self.config.tts_voice,
                        input=narration,
                        instructions=build_tts_instructions(),
                    ) as response:
                        response.stream_to_file(audio_path)

        retry_call(
            operation,
            retries=self.config.max_retries,
            base_delay=self.config.retry_base_delay,
            operation_name=operation_name,
        )

    def _response_text(self, response: Any) -> str:
        output_text = getattr(response, "output_text", None)
        if output_text:
            return output_text
        return str(response)

    def _response_json(self, response: Any) -> Dict[str, Any]:
        if hasattr(response, "model_dump"):
            return response.model_dump(mode="json")
        if isinstance(response, dict):
            return response
        raise TypeError("Unsupported response type for JSON extraction.")

    def _extract_url_citations(self, response: Any) -> List[Dict[str, str]]:
        response_payload = self._response_json(response)
        citations: List[Dict[str, str]] = []
        seen_urls: set[str] = set()
        for output_item in response_payload.get("output", []):
            for content_item in output_item.get("content", []):
                for annotation in content_item.get("annotations", []):
                    if annotation.get("type") != "url_citation":
                        continue
                    url = str(annotation.get("url", "")).strip()
                    if not url or url in seen_urls:
                        continue
                    seen_urls.add(url)
                    citations.append(
                        {
                            "title": str(annotation.get("title", "")).strip() or url,
                            "url": url,
                        }
                    )
        return citations

    @staticmethod
    def _merge_research_sources(
        payload_sources: Any,
        citation_sources: List[Dict[str, str]],
    ) -> List[Dict[str, str]]:
        merged_sources: List[Dict[str, str]] = []
        seen_urls: set[str] = set()
        if isinstance(payload_sources, list):
            for source in payload_sources:
                if not isinstance(source, dict):
                    continue
                url = str(source.get("url", "")).strip()
                if not url or url in seen_urls:
                    continue
                seen_urls.add(url)
                merged_sources.append(
                    {
                        "title": str(source.get("title", "")).strip() or url,
                        "url": url,
                    }
                )
        for source in citation_sources:
            url = source["url"]
            if url in seen_urls:
                continue
            seen_urls.add(url)
            merged_sources.append(source)
        return merged_sources

    @staticmethod
    def _has_word_timestamps(payload: Dict[str, Any]) -> bool:
        words = payload.get("words")
        return isinstance(words, list) and bool(words)

    def _capture_text_usage(self, metadata: Dict[str, Any], response: Any, *, stage_name: str) -> None:
        usage = getattr(response, "usage", None)
        input_tokens = getattr(usage, "input_tokens", None) if usage else None
        output_tokens = getattr(usage, "output_tokens", None) if usage else None
        if input_tokens is None:
            input_tokens = 0
        if output_tokens is None:
            output_tokens = approx_tokens(self._response_text(response))
        metadata["usage"]["text_input_tokens"] += input_tokens
        metadata["usage"]["text_output_tokens"] += output_tokens

        price = TEXT_MODEL_PRICING.get(self.config.script_model)
        stage_cost = 0.0
        if price:
            stage_cost = (input_tokens / 1_000_000) * price["input_per_1m"]
            stage_cost += (output_tokens / 1_000_000) * price["output_per_1m"]
        metadata["usage"]["stage_costs_usd"][stage_name] = round(stage_cost, 6)
        metadata["usage"]["estimated_cost_usd"] = round(
            metadata["usage"]["estimated_cost_usd"] + stage_cost,
            6,
        )
        with self.stats_lock:
            self.stats["estimated_cost_usd"] = round(self.stats["estimated_cost_usd"] + stage_cost, 6)

    def _capture_estimated_image_cost(self, metadata: Dict[str, Any], *, count: int) -> None:
        per_image = self.config.est_image_cost_usd_per_image
        if per_image is None:
            return
        stage_cost = per_image * count
        metadata["usage"]["stage_costs_usd"]["images"] = round(
            metadata["usage"]["stage_costs_usd"].get("images", 0.0) + stage_cost,
            6,
        )
        metadata["usage"]["estimated_cost_usd"] = round(metadata["usage"]["estimated_cost_usd"] + stage_cost, 6)
        with self.stats_lock:
            self.stats["estimated_cost_usd"] = round(self.stats["estimated_cost_usd"] + stage_cost, 6)

    def _capture_estimated_tts_cost(self, metadata: Dict[str, Any], characters: int) -> None:
        per_1k_chars = self.config.est_tts_cost_usd_per_1k_chars
        if per_1k_chars is None:
            return
        stage_cost = (characters / 1000) * per_1k_chars
        metadata["usage"]["stage_costs_usd"]["audio"] = round(stage_cost, 6)
        metadata["usage"]["estimated_cost_usd"] = round(metadata["usage"]["estimated_cost_usd"] + stage_cost, 6)
        with self.stats_lock:
            self.stats["estimated_cost_usd"] = round(self.stats["estimated_cost_usd"] + stage_cost, 6)

    @staticmethod
    def _validate_script_payload(payload: Dict[str, Any]) -> None:
        script = payload["script"]
        required_keys = {"hook", "main_point", "explanation", "insight_takeaway"}
        missing = required_keys.difference(script)
        if missing:
            raise ValueError(f"Script payload missing keys: {sorted(missing)}")
        for key in required_keys:
            value = script[key]
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Script field `{key}` must be a non-empty string.")

    def _validate_scene_payload(self, payload: Dict[str, Any]) -> None:
        if "scenes" not in payload:
            raise ValueError("Scene payload missing `scenes`.")
        scene_count = len(payload["scenes"])
        if scene_count < self.config.min_scenes or scene_count > self.config.max_scenes:
            raise ValueError(
                f"Scene payload must contain between {self.config.min_scenes} and {self.config.max_scenes} scenes."
            )


def build_pipeline(project_root: Optional[Path] = None) -> EduVideoPipeline:
    return EduVideoPipeline(PipelineConfig.from_env(project_root))


def _cli() -> None:
    parser = argparse.ArgumentParser(description="EduVideo asset pipeline CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_all_parser = subparsers.add_parser("run-all", help="Run the pipeline for many topics")
    run_all_parser.add_argument("--limit", type=int, default=None)
    run_all_parser.add_argument("--start-index", type=int, default=0)
    run_all_parser.add_argument("--no-resume", action="store_true")
    run_all_parser.add_argument("--force", action="store_true")

    run_single_parser = subparsers.add_parser("run-single", help="Run the pipeline for one topic")
    run_single_parser.add_argument("--topic-id", type=str, default=None)
    run_single_parser.add_argument("--slug", type=str, default=None)
    run_single_parser.add_argument("--no-resume", action="store_true")
    run_single_parser.add_argument("--force", action="store_true")

    args = parser.parse_args()
    pipeline = build_pipeline()
    if args.command == "run-all":
        result = pipeline.run_all(
            limit=args.limit,
            start_index=args.start_index,
            resume=not args.no_resume,
            force=args.force,
        )
    else:
        result = pipeline.run_single(
            topic_id=args.topic_id,
            slug=args.slug,
            resume=not args.no_resume,
            force=args.force,
        )
    print(result)


if __name__ == "__main__":
    _cli()
