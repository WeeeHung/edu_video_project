"""Centralized prompt registry for the EduVideo generator."""

from __future__ import annotations

import json
from textwrap import dedent
from typing import Any, Dict


BASE_SCRIPT_RULES = dedent(
    """
    You create short educational video assets about topics that affect people's lives
    but are rarely explained clearly.

    Style rules:
    - Factual, concise, and easy to follow.
    - Use plain English at roughly an ELI5 + 5 Whys level.
    - Never use hype, filler, or clickbait beyond the opening hook.
    - Keep the script useful for a 60-90 second narration.
    - Prefer concrete mechanisms, tradeoffs, and consequences over trivia.
    - If a fact is uncertain or debated, mention the uncertainty briefly.
    """
).strip()


SCRIPT_JSON_SPEC = {
    "research_summary": {
        "topic_frame": "One sentence on what this topic is really about.",
        "key_facts": ["4 to 8 concise factual bullets."],
        "causal_chain": ["3 to 5 bullets showing why the thing happened or matters."],
        "life_impact": ["2 to 4 bullets on why a normal person should care."],
        "uncertainty_notes": ["Optional caveats or nuance."],
    },
    "script": {
        "hook": "1 to 2 short lines.",
        "explanation": "A compact section that explains the topic plainly.",
        "five_whys_analysis": ["Exactly 5 bullets, one for each why."],
        "insight_takeaway": "A strong concluding takeaway.",
    },
}


SCENE_JSON_SPEC = {
    "style_preamble": "Appealing cinematic oil painting, rich lighting, expressive brushwork, clear focal point, story-driven composition.",
    "scenes": [
        {
            "scene_number": 1,
            "title": "Short scene title",
            "narration": "1 to 3 sentences taken from or aligned to the script.",
            "caption_chunks": ["1 to 3 short subtitle-sized chunks that match the narration in spoken order."],
            "visual_focus": "What should be shown in the image.",
            "image_prompt": "Direct, production-ready prompt for the image model.",
        }
    ],
}


RESEARCH_PROMPTS: Dict[str, str] = {
    "company_history": dedent(
        """
        Focus on how the company became important in ordinary life. Start with background of founding members.
        Prioritize the founding problem, the business model, the turning point,
        the mechanism behind its advantage, and the downstream effects on people,
        workers, markets, or technology.
        """
    ).strip(),
    "historical_event": dedent(
        """
        Focus on cause and effect. Prioritize what changed before the event,
        what triggered it, why it escalated, what institutions or technologies
        shaped the outcome, and how that still affects modern life.
        """
    ).strip(),
    "artwork_history": dedent(
        """
        Focus on why the artwork mattered beyond aesthetics. Prioritize the
        social context, artist intent, patronage or institutions, technique or
        symbolism, and why the work still shapes visual culture today.
        """
    ).strip(),
    "tech_concept": dedent(
        """
        Focus on the hidden system people rely on without understanding.
        Prioritize what problem the technology solves, the core mechanism,
        the tradeoffs, why it spread, and where it shows up in everyday life.
        """
    ).strip(),
}


AGGREGATOR_PROMPTS: Dict[str, str] = {
    "company_history": dedent(
        """
        Aggregate the topic into a story about incentives, power, scale, and
        everyday consequences. Make the takeaway feel relevant to a person who
        uses products or services but never studied the company's history.
        """
    ).strip(),
    "historical_event": dedent(
        """
        Aggregate the topic into a story about systems, decisions, and ripple
        effects. The takeaway should connect the event to institutions, norms,
        or conditions people still live inside today.
        """
    ).strip(),
    "artwork_history": dedent(
        """
        Aggregate the topic into a story about meaning, context, and influence.
        The takeaway should explain why this artwork changed how people see the
        world, power, beauty, religion, class, or modern media.
        """
    ).strip(),
    "tech_concept": dedent(
        """
        Aggregate the topic into a story about invisible infrastructure. The
        takeaway should explain how the concept shapes convenience, risk,
        decision-making, or modern dependence.
        """
    ).strip(),
}


DEFAULT_RESEARCH_PROMPT = dedent(
    """
    Focus on what the topic is, why it emerged, how it works or unfolded,
    and why it affects ordinary life now.
    """
).strip()


DEFAULT_AGGREGATOR_PROMPT = dedent(
    """
    Aggregate the topic into a concise story that feels practical, causal,
    and surprising without becoming sensational.
    """
).strip()


def get_prompt_bundle(niche: str) -> Dict[str, str]:
    return {
        "research": RESEARCH_PROMPTS.get(niche, DEFAULT_RESEARCH_PROMPT),
        "aggregator": AGGREGATOR_PROMPTS.get(niche, DEFAULT_AGGREGATOR_PROMPT),
    }


def build_research_prompt(topic: Dict[str, Any]) -> str:
    bundle = get_prompt_bundle(topic["niche"])
    schema = {
        "topic_frame": "string",
        "key_facts": ["string"],
        "causal_chain": ["string"],
        "life_impact": ["string"],
        "uncertainty_notes": ["string"],
    }
    return dedent(
        f"""
        {BASE_SCRIPT_RULES}

        Research framing for this niche:
        {bundle["research"]}

        Topic:
        {json.dumps(topic, indent=2, ensure_ascii=True)}

        Return JSON only, matching this shape:
        {json.dumps(schema, indent=2)}

        Requirements:
        - Use 4 to 8 `key_facts`.
        - Use 3 to 5 `causal_chain` bullets.
        - Use 2 to 4 `life_impact` bullets.
        - Keep each bullet short, factual, and non-redundant.
        """
    ).strip()


def build_script_prompt(topic: Dict[str, Any], research_payload: Dict[str, Any]) -> str:
    bundle = get_prompt_bundle(topic["niche"])
    return dedent(
        f"""
        {BASE_SCRIPT_RULES}

        Aggregation framing for this niche:
        {bundle["aggregator"]}

        Topic:
        {json.dumps(topic, indent=2, ensure_ascii=True)}

        Research payload:
        {json.dumps(research_payload, indent=2, ensure_ascii=True)}

        Return JSON only using this schema:
        {json.dumps(SCRIPT_JSON_SPEC, indent=2)}

        Requirements:
        - `hook` should be punchy but factual.
        - `explanation` should fit roughly 20-30 seconds of speech.
        - `five_whys_analysis` must contain exactly 5 bullets.
        - `insight_takeaway` should sound memorable and practical.
        - Keep the total narration suitable for 60-90 seconds.
        """
    ).strip()


def build_scene_prompt(topic: Dict[str, Any], script_payload: Dict[str, Any], min_scenes: int, max_scenes: int) -> str:
    return dedent(
        f"""
        You are planning scene assets for a short educational video.

        Topic:
        {json.dumps(topic, indent=2, ensure_ascii=True)}

        Script payload:
        {json.dumps(script_payload, indent=2, ensure_ascii=True)}

        Return JSON only using this schema:
        {json.dumps(SCENE_JSON_SPEC, indent=2)}

        Requirements:
        - Create between {min_scenes} and {max_scenes} scenes.
        - Keep the visual style consistent as an appealing cinematic oil painting with rich lighting and expressive brushwork.
        - The full set of scene narrations must cover the spoken video from start to finish in order, including the hook, explanation, five whys, and takeaway, without major omissions.
        - Each `visual_focus` and `image_prompt` should closely reflect the specific claim, action, mechanism, or consequence described in that scene's narration.
        - Each scene must include 1 to 3 `caption_chunks` that follow the narration in spoken order.
        - `caption_chunks` should be short enough to read comfortably as subtitles and should not introduce any wording that is not already supported by the narration.
        - If the narration or topic includes a significant year, amount of money, count, or other number that materially improves the scene, include that exact number carefully and only if you are confident it is correct.
        - Do not invent statistics, dates, prices, or quantities that are not clearly supported by the topic or script payload.
        - Each `image_prompt` must be production-ready and should avoid generic stock-image compositions.
        - Spread the scenes across the hook, explanation, 5 whys, and takeaway.
        - The visuals should be factual, symbolic, emotionally engaging, and easy to understand quickly.
        """
    ).strip()


def build_image_prompt(style_preamble: str, scene: Dict[str, Any]) -> str:
    return dedent(
        f"""
        {style_preamble}

        Scene title: {scene["title"]}
        Visual focus: {scene["visual_focus"]}
        Scene prompt: {scene["image_prompt"]}

        Constraints:
        - No watermarks.
        - Use an appealing cinematic oil painting style with rich lighting and expressive brushwork.
        - Avoid generic stock-photo aesthetics.
        - Keep the composition clear with one obvious focal point.
        - Simple numerals are allowed only when they are significant and factually grounded in the scene.
        - Do not add extra numbers or claims that are not explicitly supported by the scene context.
        """
    ).strip()


def build_tts_instructions() -> str:
    return (
        "Speak clearly, warmly, and confidently. Keep the pace steady for a short "
        "educational explainer. Avoid dramatic performance."
    )
