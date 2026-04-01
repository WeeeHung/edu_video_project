"""Centralized prompt registry for the EduVideo generator."""

from __future__ import annotations

import json
from textwrap import dedent
from typing import Any, Dict


DIGITAL_PAINTING_STYLE = (
    "soft painterly illustration, stylized digital painting, pastel color palette with warm–cool contrast, "
    "smooth gradient skies, expressive brush strokes, semi-abstract shapes, minimal fine detail, "
    "atmospheric lighting, cinematic composition, soft glow and light bloom, slightly exaggerated colors, "
    "dreamy and calm mood, matte texture, subtle grain, modern illustration style, wide landscape framing, "
    "high color harmony, gentle shadows, clean silhouettes"
)


BASE_SCRIPT_RULES = dedent(
    """
    You create short educational video assets about topics that affect people's lives
    but are rarely explained clearly.

    Style rules:
    - Factual, engaging, concise, and easy to follow.
    - Use plain English.
    - Never use hype, filler, or clickbait beyond the opening hook.
    - Keep the script useful for a 90 second narration.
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
        "main_point": "One clear central point or lesson for the whole video.",
        "explanation": "A compact section that explains the topic plainly and supports the main point.",
        "insight_takeaway": "A strong concluding takeaway that reinforces the main point.",
    },
}


SCENE_JSON_SPEC = {
    "style_preamble": DIGITAL_PAINTING_STYLE,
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
        Go beyond basic facts: Explain how the company fundamentally changed markets, behavior, or culture. 
        Dive deeper into the founding members and their context, but emphasize the strategic choices, innovations, 
        and mechanisms behind their advantage. Explore downstream effects on workers, customers, competitors, 
        and global industries. Highlight lessons and patterns that can inform modern entrepreneurship 
        or everyday decisions.
        """
    ).strip(),
    
    "historical_event": dedent(
        """
        Go deeper than the timeline: Explain how and why the event unfolded, including hidden pressures, 
        conflicting incentives, and overlooked causes. Describe escalation dynamics, institutional or 
        technological influences, and human behavior factors. Show how the event's outcomes shaped modern systems, 
        policies, or societal norms, and highlight lessons applicable to present-day life.
        """
    ).strip(),
    
    "artwork_history": dedent(
        """
        Explain why the artwork mattered beyond aesthetics. Include social, political, or cultural context, 
        artist intent, patronage, and symbolic layers. Analyze technique, style, and innovation, and how it 
        influenced subsequent art or visual culture. Show what modern audiences or creators can learn from it. 
        Include insights that make the work meaningful to non-art specialists.
        """
    ).strip(),
    
    "tech_concept": dedent(
        """
        Focus on the hidden mechanisms, origin story, and real-world impact. Explain when and why the
        technology emerged, who invented it or made major contributions to it, what problem it solves,
        the underlying principles, tradeoffs, and why it became widespread. Include examples of subtle
        ways people interact with it daily without realizing. Highlight risks, failure points, and
        lessons for critical thinking or productivity. Aim to turn abstract concepts into actionable
        understanding.
        """
    ).strip(),
}


AGGREGATOR_PROMPTS: Dict[str, str] = {
    "company_history": dedent(
        """
        In the first 15 seconds, focus on the founding story, the founders, and
        the original context that shaped the company. After that, aggregate the
        topic into a story about incentives, power, scale, and everyday
        consequences. Make the takeaway feel relevant to a person who uses
        products or services but never studied the company's history.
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
        In the first 30 seconds, focus on the history of the technology: when
        it emerged, who invented it or drove major breakthroughs, and what
        problem those people were trying to solve. After that, aggregate the
        topic into a story about invisible infrastructure. The takeaway should
        explain how the concept shapes convenience, risk, decision-making, or
        modern dependence.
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
        "sources": [
            {
                "title": "string",
                "url": "string",
            }
        ],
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
        - Use current web results when available rather than relying only on prior model knowledge.
        - Only include claims you can support from reliable sources.
        - Add 3 to 8 high-signal entries in `sources` with direct URLs.
        - Prefer official, primary, or strong secondary sources over low-quality summaries.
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
        - `main_point` must be exactly one clear, specific, educational point that the whole video builds around.
        - `explanation` should fit roughly 50 seconds of speech and should support or unpack the `main_point`.
        - Choose one main point rather than listing multiple competing lessons.
        - `insight_takeaway` should conclude strongly and reinforce the same `main_point` in a memorable, practical way.
        - Keep the total narration suitable for 90 seconds.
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
        - Keep the visual style consistent as a digital painting with richly layered brushwork, semi-realistic educational illustration, cinematic composition, atmospheric depth, expressive lighting, controlled color harmony, textured surfaces, soft but purposeful edges, a clear focal subject, visually readable storytelling, polished concept art finish, and modern editorial quality.
        - The full set of scene narrations must cover the spoken video from start to finish in order, including the hook, main point, explanation, and takeaway, without major omissions.
        - Every scene should support or reinforce the same single `main_point` chosen in the script.
        - Each `visual_focus` and `image_prompt` should closely reflect the specific claim, action, mechanism, or consequence described in that scene's narration.
        - Each scene must include 1 to 3 `caption_chunks` that follow the narration in spoken order.
        - `caption_chunks` should be short enough to read comfortably as subtitles and should not introduce any wording that is not already supported by the narration.
        - If the narration or topic includes a significant year, amount of money, count, or other number that materially improves the scene, include that exact number carefully and only if you are confident it is correct.
        - Do not invent statistics, dates, prices, or quantities that are not clearly supported by the topic or script payload.
        - Each `image_prompt` must be production-ready and should avoid generic stock-image compositions.
        - Spread the scenes across the hook, the development of the main point, supporting explanation, and the concluding takeaway.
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
        - Use a digital painting style with richly layered brushwork, semi-realistic educational illustration, cinematic composition, atmospheric depth, expressive lighting, controlled color harmony, textured surfaces, soft but purposeful edges, a clear focal subject, visually readable storytelling, polished concept art finish, and modern editorial quality.
        - Avoid generic stock-photo aesthetics.
        - Keep the composition clear with one obvious focal point.
        - Simple numerals are allowed only when they are significant and factually grounded in the scene.
        - Do not add extra numbers or claims that are not explicitly supported by the scene context.
        """
    ).strip()


def build_tts_instructions() -> str:
    return (
        "Use a clear, warm, and confident tone. Speak like an enthusiastic educator explaining something interesting. "
        "Start slightly energetic to hook attention, then maintain a steady, natural pace. "
        "Emphasize important words and key ideas. Keep it conversational, engaging, and easy to follow. "
        "Avoid sounding robotic, monotone, or overly dramatic."
    )
