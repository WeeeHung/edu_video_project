# EduVideo Generator

Raw Python pipeline for generating educational video assets per topic:

- `script.txt`
- `audio.mp3`
- `scene_01.png` ... `scene_06.png`
- `scene_manifest.json`
- `metadata.json`

The project is designed for fast overnight generation with niche-aware prompting, resumable runs, bounded parallelism, and a single-provider OpenAI workflow.

## Project Layout

```text
edu_video_project/
├─ .env.example
├─ README.md
├─ pipeline.py
├─ prompts.py
├─ requirements.txt
├─ run_all.py
├─ run_single_topic.py
├─ topics.json
├─ topics_builder.py
├─ utils.py
└─ generated_videos/
```

All generated assets live in `generated_videos/<topic_id>-<topic_slug>/`.

## What The Pipeline Does

For each topic, the pipeline runs these stages:

1. `research_agent`
2. `script_agent`
3. `scene_agent`
4. `image_agent`
5. `audio_agent`
6. `qa_agent`

The pipeline is agentic in structure, but implemented as plain Python functions and workers rather than a framework like CrewAI.

## Prompt Strategy

Prompt logic is centralized in `prompts.py`.

- Shared base instructions enforce tone, structure, and JSON output shape.
- A niche-based prompt picker changes only the research and aggregation framing.
- Current niches:
  - `company_history`
  - `historical_event`
  - `artwork_history`
  - `tech_concept`

## Setup

Create a virtual environment and install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create your env file:

```bash
cp .env.example .env
```

Required env var:

- `OPENAI_API_KEY`

Recommended first-run defaults are already in `.env.example`.

## Models

Default model config:

- Script generation: `gpt-4.1-mini`
- Image generation: `gpt-image-1`
- Audio generation: `gpt-4o-mini-tts`
- Word-level transcription: `whisper-1` with `verbose_json` word timestamps

Research defaults:

- Research uses OpenAI Responses API web search by default for faster source-grounded drafting.
- Set `EDU_RESEARCH_USE_WEB_SEARCH=false` if you want the older model-only research mode.

You can change these in `.env`.

## Output Format

For a topic with id `company-001` and slug `apple`, the main output folder looks like:

```text
generated_videos/company-001-apple/
├─ research.json
├─ script_payload.json
├─ script.txt
├─ scene_manifest.json
├─ scene_01.png
├─ scene_02.png
├─ scene_03.png
├─ scene_04.png
├─ scene_05.png
├─ audio.mp3
└─ metadata.json
```

`metadata.json` stores:

- topic metadata
- stage status
- artifact paths
- usage counters
- estimated cost fields
- QA warnings

`research.json` now includes a top-level `sources` list when web search citations are available.

Optional stitched outputs can also be created in the same folder:

- `transcript_verbose.json`
- `timing_manifest.json`
- `captions.srt`
- `captions.ass`
- `final_video_captioned.mp4`

## Single Topic Test

Use this before any larger run:

```bash
python3 run_single_topic.py --topic-id company-001
```

Or by slug:

```bash
python3 run_single_topic.py --slug apple
```

Force regeneration:

```bash
python3 run_single_topic.py --slug apple --force
```

## Stitching And Captions

Create timestamps, captions, and a stitched captioned MP4 for an existing topic output:

```bash
python3 stitch_video.py --slug apple
```

Tune the scene crossfade length if needed:

```bash
python3 stitch_video.py --slug apple --transition-duration 1.0
```

The stitcher prefers `transcript_verbose.json` word timestamps when available, and otherwise falls back to inferred timings from the scene narration. It also adds crossfades between scenes so the final video does not feel like a hard-cut slideshow.

When word timestamps are present, the caption pipeline now:

- keeps timing data for each spoken word in `timing_manifest.json`
- auto-splits long subtitle lines into short chunks (up to about 6 words / 28 characters per line) for Shorts/TikTok pacing
- writes both `captions.srt` for compatibility and `captions.ass` for highlight-ready styling
- burns captions from the ASS track so the currently spoken word is highlighted on screen

## Small Smoke Batch

Run 5 topics first:

```bash
python3 run_all.py --limit 5
```

Run a later slice:

```bash
python3 run_all.py --start-index 100 --limit 10
```

## Overnight Run

Once the first few outputs look good:

```bash
python3 run_all.py
```

The runner uses resume mode by default, so rerunning it will skip fully completed topics.

If you want to disable resume mode:

```bash
python3 run_all.py --no-resume
```

## Throughput Controls

These env vars are the main levers for overnight runs:

- `EDU_TOPIC_WORKERS`
- `EDU_TEXT_STAGE_LIMIT`
- `EDU_IMAGE_STAGE_LIMIT`
- `EDU_AUDIO_STAGE_LIMIT`
- `EDU_MAX_RETRIES`
- `EDU_RETRY_BASE_DELAY`
- `EDU_RESEARCH_USE_WEB_SEARCH`

Suggested workflow:

1. Test `run_single_topic.py`.
2. Run `python3 run_all.py --limit 5`.
3. Inspect quality and cost trends.
4. Tune worker counts if needed.
5. Run `python3 run_all.py` overnight.

## Cost Guardrails

Text costs are estimated automatically for known text models.

Image and TTS costs are configurable because pricing can change and may vary by account or model selection. To enable fuller cost estimates, set:

- `EDU_EST_IMAGE_COST_USD_PER_IMAGE`
- `EDU_EST_TTS_COST_USD_PER_1K_CHARS`

Image generation is likely the biggest budget driver.

Practical recommendations:

- Start with a single topic.
- Then run 5 topics.
- If image spend is too high, reduce concurrency or switch validation runs to a cheaper image model in `.env`.

## Rebuilding The Topic File

If you want to regenerate the topic scaffold:

```bash
python3 topics_builder.py
```

This recreates `topics.json` with:

- 300 company topics
- 300 historical event topics
- 200 artwork topics
- 200 tech concept topics

## Notes

- The default research path now uses OpenAI web search for faster source-grounded drafting.
- Deep research is still not enabled because it is much slower per topic and is a poor fit for high-throughput batch runs.
- Video stitching is intentionally deferred.
- The first implementation optimizes for throughput, consistency, resumability, and easy prompt editing.
