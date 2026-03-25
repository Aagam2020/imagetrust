from __future__ import annotations

import base64
import json
import logging
import os
import re
from typing import Any

from openai import OpenAI
from pydantic import ValidationError

from app.schemas import Heuristics, Metadata, OpenAISignals

logger = logging.getLogger(__name__)

PROMPT = """You are analyzing whether an image is safe to rely on as evidence in a marketplace buying decision.

Your task is limited to estimating authenticity-related signals and evidence-quality flags.

Return JSON only with this shape:
{
  "ai_generated_probability": number,
  "manipulation_probability": number,
  "detected_flags": [
    "screenshot_detected",
    "terminal_or_ui_capture",
    "text_heavy_image",
    "missing_metadata",
    "low_resolution",
    "low_file_size",
    "no_real_world_context",
    "synthetic_texture_suspected",
    "manipulation_suspected",
    "high_ai_risk"
  ],
  "concise_reasoning": [
    "short evidence-grounded sentence"
  ]
}

Rules:
- Do not compute trust_score, risk_level, or recommendation
- Do not broadly describe the image
- Do not use filler such as "looks normal" or "appears trustworthy"
- Prioritize marketplace decision relevance
- Focus on authenticity signals separately from whether the image is useful purchase evidence
- Only include flags that are supported by visible evidence or by the provided metadata/heuristics
- If the image contains UI chrome, app windows, terminals, browser frames, gallery layouts, or chat bubbles, include "screenshot_detected" and "terminal_or_ui_capture" when appropriate
- If the image lacks real-world photographic context such as environment, lighting, depth, or physical placement, include "no_real_world_context"
- If textures, reflections, edges, or surfaces look unnaturally synthetic, include "synthetic_texture_suspected"
- Keep concise_reasoning concrete, non-generic, and limited to 2-5 items
- When authenticity risk seems low but buying evidence is weak, say so explicitly in concise_reasoning
- You must return ONLY valid JSON. Do not include any explanation, text, or formatting outside the JSON. No markdown, no code blocks.
- Respond with JSON only"""


class OpenAIAssessmentError(RuntimeError):
    pass


def assess_image(
    image_bytes: bytes,
    mime_type: str,
    heuristics: Heuristics,
    metadata: Metadata,
) -> OpenAISignals:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.error("OPENAI_API_KEY is not configured. Using fallback OpenAI assessment.")
        return _fallback_signals(
            raw_output="",
            parse_error="OPENAI_API_KEY is not configured.",
        )

    client = OpenAI(api_key=api_key)
    model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
    image_data_url = _to_data_url(image_bytes, mime_type)

    try:
        response = client.responses.create(
            model=model,
            input=[
                {
                    "role": "system",
                    "content": [{"type": "input_text", "text": PROMPT}],
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": (
                                "Image metadata and heuristics:\n"
                                f"{json.dumps({'metadata': metadata.model_dump(), 'heuristics': heuristics.model_dump()}, indent=2)}\n\n"
                                "You must return ONLY valid JSON. Do not include any explanation, text, or formatting outside the JSON. No markdown, no code blocks."
                            ),
                        },
                        {
                            "type": "input_image",
                            "image_url": image_data_url,
                        },
                    ],
                },
            ],
        )
    except Exception as exc:
        logger.exception("OpenAI request failed. Using fallback assessment.")
        return _fallback_signals(
            raw_output="",
            parse_error=f"OpenAI request failed: {exc}",
        )

    raw_output = (response.output_text or "").strip()
    logger.info("Raw OpenAI response: %s", raw_output)

    if not raw_output:
        logger.error("OpenAI returned an empty response. Using fallback assessment.")
        return _fallback_signals(
            raw_output=raw_output,
            parse_error="OpenAI returned an empty response.",
        )

    try:
        parsed = _extract_json(raw_output)
    except OpenAIAssessmentError as exc:
        logger.exception("Failed to parse OpenAI response JSON. Using fallback assessment.")
        return _fallback_signals(
            raw_output=raw_output,
            parse_error=str(exc),
        )

    if isinstance(parsed.get("concise_reasoning"), str):
        parsed["concise_reasoning"] = [parsed["concise_reasoning"]]
    raw_parsed_response = parsed.copy()
    _normalize_probability_fields(parsed)
    parsed["raw_openai_output"] = {
        "raw_response": raw_output,
        "parsed_response": raw_parsed_response,
    }

    try:
        return OpenAISignals.model_validate(parsed)
    except ValidationError as exc:
        logger.exception("OpenAI returned invalid assessment JSON. Using fallback assessment.")
        return _fallback_signals(
            raw_output=raw_output,
            parse_error=f"OpenAI returned invalid assessment JSON: {exc}",
        )


def _to_data_url(image_bytes: bytes, mime_type: str) -> str:
    encoded = base64.b64encode(image_bytes).decode("utf-8")
    return f"data:{mime_type};base64,{encoded}"


def _extract_json(raw_output: str) -> dict[str, Any]:
    try:
        return json.loads(raw_output)
    except json.JSONDecodeError as exc:
        logger.warning("Direct OpenAI JSON parsing failed: %s", exc)
        match = re.search(r"\{.*\}", raw_output, re.DOTALL)
        if not match:
            raise OpenAIAssessmentError("Could not parse JSON from OpenAI response.") from exc

        extracted = match.group()
        try:
            return json.loads(extracted)
        except json.JSONDecodeError as nested_exc:
            logger.warning("Extracted OpenAI JSON parsing failed: %s", nested_exc)
            raise OpenAIAssessmentError("Could not parse JSON from OpenAI response.") from nested_exc


def _normalize_probability_fields(parsed: dict[str, Any]) -> None:
    for field in ("ai_generated_probability", "manipulation_probability"):
        if field not in parsed:
            continue
        parsed[field] = _normalize_probability_value(parsed[field])


def _normalize_probability_value(value: Any) -> Any:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return value

    normalized = float(value)
    if 0 <= normalized <= 1:
        normalized *= 100

    return max(0, min(100, round(normalized)))


def _fallback_signals(raw_output: str, parse_error: str) -> OpenAISignals:
    return OpenAISignals(
        ai_generated_probability=50,
        manipulation_probability=50,
        detected_flags=[],
        concise_reasoning=[
            "Unable to reliably parse AI analysis. Proceeding with conservative fallback."
        ],
        raw_openai_output={
            "raw_response": raw_output,
            "parse_error": parse_error,
            "used_fallback": True,
        },
    )
