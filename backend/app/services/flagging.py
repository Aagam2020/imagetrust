from __future__ import annotations

from app.schemas import DetectedFlags, Heuristics, OpenAISignals

KNOWN_FLAGS = {
    "screenshot_detected",
    "text_heavy_image",
    "terminal_or_ui_capture",
    "fallback_used",
    "missing_metadata",
    "low_resolution",
    "low_file_size",
    "no_real_world_context",
    "synthetic_texture_suspected",
    "manipulation_suspected",
    "high_ai_risk",
}


def build_detected_flags(heuristics: Heuristics, ai_signals: OpenAISignals) -> DetectedFlags:
    normalized = {flag.strip().lower() for flag in ai_signals.detected_flags if flag.strip()}
    valid_flags = normalized & KNOWN_FLAGS
    used_fallback = bool(ai_signals.raw_openai_output.get("used_fallback"))

    return DetectedFlags(
        screenshot_detected=("screenshot_detected" in valid_flags) or heuristics.resembles_screen,
        text_heavy_image="text_heavy_image" in valid_flags,
        terminal_or_ui_capture="terminal_or_ui_capture" in valid_flags,
        fallback_used=used_fallback or ("fallback_used" in valid_flags),
        missing_metadata=heuristics.metadata_missing or ("missing_metadata" in valid_flags),
        low_resolution=heuristics.low_resolution or ("low_resolution" in valid_flags),
        low_file_size=heuristics.low_file_size or ("low_file_size" in valid_flags),
        no_real_world_context="no_real_world_context" in valid_flags,
        synthetic_texture_suspected="synthetic_texture_suspected" in valid_flags,
        manipulation_suspected=("manipulation_suspected" in valid_flags)
        or ai_signals.manipulation_probability >= 70,
        high_ai_risk=("high_ai_risk" in valid_flags) or ai_signals.ai_generated_probability >= 70,
    )
