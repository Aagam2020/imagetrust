from __future__ import annotations

from app.schemas import AIAssessment, DetectedFlags, Heuristics, InternalDebug, Metadata, OpenAISignals
from app.services.flagging import build_detected_flags


def build_assessment(
    heuristics: Heuristics,
    metadata: Metadata,
    ai_signals: OpenAISignals,
) -> AIAssessment:
    flags = build_detected_flags(heuristics, ai_signals)
    authenticity_risk_score, evidence_quality, scoring_reasons = _score_image(flags, ai_signals)
    evidence_quality_score = evidence_quality
    trust_score = _compute_trust_score(authenticity_risk_score, evidence_quality_score)
    risk_level = _determine_risk_level(trust_score, evidence_quality_score)
    trust_score, risk_level, overrides = _apply_final_overrides(
        trust_score,
        risk_level,
        evidence_quality_score,
        flags,
        ai_signals,
    )
    key_reasons = _build_key_reasons(flags, ai_signals, metadata, scoring_reasons)
    recommendation = _build_recommendation(risk_level, evidence_quality_score, flags)

    return AIAssessment(
        ai_generated_probability=ai_signals.ai_generated_probability,
        manipulation_probability=ai_signals.manipulation_probability,
        evidence_quality=evidence_quality_score,
        trust_score=trust_score,
        risk_level=risk_level,
        key_reasons=key_reasons,
        recommendation=recommendation,
        internal_debug=InternalDebug(
            authenticity_risk_score=authenticity_risk_score,
            evidence_quality_score=evidence_quality_score,
            hard_overrides_triggered=overrides,
            flags=flags.active_flags(),
            raw_openai_output=ai_signals.raw_openai_output,
        ),
    )


def _score_image(flags: DetectedFlags, ai_signals: OpenAISignals) -> tuple[int, int, list[str]]:
    authenticity_risk_score = 0
    evidence_quality_score = 100
    internal_reasons: list[str] = []

    if flags.missing_metadata:
        evidence_quality_score -= 10
        internal_reasons.append("Authenticity remains uncertain because metadata is missing")

    if flags.screenshot_detected:
        evidence_quality_score -= 40
        internal_reasons.append("Evidence quality is reduced because the image appears to be a screenshot")
    if flags.terminal_or_ui_capture:
        evidence_quality_score -= 30
        internal_reasons.append("Evidence quality is reduced because terminal or UI elements dominate the image")
    if flags.no_real_world_context:
        evidence_quality_score -= 30
        internal_reasons.append("Evidence quality is reduced because no real-world product context is visible")
    if flags.low_resolution:
        evidence_quality_score -= 15
        internal_reasons.append("Evidence quality is reduced because low resolution limits inspection of product details")

    if ai_signals.ai_generated_probability >= 70:
        authenticity_risk_score += 35
    elif ai_signals.ai_generated_probability >= 45:
        authenticity_risk_score += 20

    if ai_signals.manipulation_probability >= 70:
        authenticity_risk_score += 35
    elif ai_signals.manipulation_probability >= 45:
        authenticity_risk_score += 20

    if flags.synthetic_texture_suspected:
        authenticity_risk_score += 20

    authenticity_risk_score = _clamp(authenticity_risk_score)
    evidence_quality_score = _clamp(evidence_quality_score)
    return authenticity_risk_score, evidence_quality_score, internal_reasons


def _compute_trust_score(authenticity_risk_score: int, evidence_quality_score: int) -> int:
    trust_score = round((0.55 * evidence_quality_score) + (0.45 * (100 - authenticity_risk_score)))
    return _clamp(trust_score)


def _determine_risk_level(trust_score: int, evidence_quality_score: int) -> str:
    if evidence_quality_score < 25:
        return "High"
    if evidence_quality_score < 40:
        return "Medium"
    if trust_score >= 75:
        return "Low"
    if trust_score >= 50:
        return "Medium"
    return "High"


def _apply_final_overrides(
    trust_score: int,
    risk_level: str,
    evidence_quality_score: int,
    flags: DetectedFlags,
    ai_signals: OpenAISignals,
) -> tuple[int, str, list[str]]:
    overrides: list[str] = []

    low_risk_blocked = any(
        [
            flags.screenshot_detected,
            flags.terminal_or_ui_capture,
            flags.text_heavy_image and flags.no_real_world_context,
            ai_signals.ai_generated_probability >= 70,
            ai_signals.manipulation_probability >= 70,
        ]
    )
    if low_risk_blocked and risk_level == "Low":
        risk_level = "Medium"
        overrides.append("low_risk_blocked_by_marketplace_evidence_rule")

    if evidence_quality_score < 25 and risk_level != "High":
        risk_level = "High"
        overrides.append("evidence_quality_below_25_forces_high")

    if evidence_quality_score < 40 and risk_level == "Low":
        risk_level = "Medium"
        overrides.append("evidence_quality_below_40_blocks_low")

    if flags.screenshot_detected and flags.terminal_or_ui_capture and risk_level != "High":
        risk_level = "High"
        overrides.append("screenshot_and_terminal_or_ui_capture_force_high")

    screenshot_companion_weakness = any(
        [
            flags.text_heavy_image,
            flags.fallback_used,
            flags.missing_metadata,
            flags.low_resolution,
        ]
    )
    if flags.screenshot_detected and screenshot_companion_weakness and risk_level != "High":
        risk_level = "High"
        overrides.append("screenshot_plus_weak_signal_forces_high")

    if any(
        [
            ai_signals.ai_generated_probability >= 80,
            ai_signals.manipulation_probability >= 80,
        ]
    ) and risk_level != "High":
        risk_level = "High"
        overrides.append("extreme_authenticity_signal_forces_high")

    if flags.screenshot_detected and trust_score > 65:
        trust_score = 65
        overrides.append("screenshot_trust_score_cap_65")

    if flags.screenshot_detected and flags.terminal_or_ui_capture and trust_score > 35:
        trust_score = 35
        overrides.append("screenshot_and_terminal_or_ui_capture_trust_score_cap_35")

    return trust_score, risk_level, overrides


def _build_key_reasons(
    flags: DetectedFlags,
    ai_signals: OpenAISignals,
    metadata: Metadata,
    scoring_reasons: list[str],
) -> list[str]:
    reasons: list[str] = []
    low_authenticity_risk = (
        ai_signals.ai_generated_probability < 45 and ai_signals.manipulation_probability < 45
    )
    low_evidence_quality = any(
        [
            flags.screenshot_detected,
            flags.terminal_or_ui_capture,
            flags.no_real_world_context,
            flags.low_resolution,
            flags.missing_metadata,
        ]
    )

    if low_authenticity_risk and low_evidence_quality:
        _append_reason(
            reasons,
            "This image is not strongly flagged as AI-generated or manipulated, but it provides weak evidence for a buying decision",
        )
    elif not low_authenticity_risk and not low_evidence_quality:
        _append_reason(
            reasons,
            "The image may have authenticity issues even though it otherwise looks usable as buying evidence",
        )
    elif not low_authenticity_risk and low_evidence_quality:
        _append_reason(
            reasons,
            "The image has both authenticity concerns and weak evidence value for a buying decision",
        )
    else:
        _append_reason(
            reasons,
            "The image does not show strong authenticity warnings and is more useful as buying evidence than a screenshot or UI capture",
        )

    if flags.screenshot_detected or flags.terminal_or_ui_capture:
        prioritized = [
            (flags.screenshot_detected, "Image appears to be a screenshot rather than a real product photo"),
            (flags.terminal_or_ui_capture, "Visible terminal/UI elements reduce evidentiary value"),
            (
                flags.screenshot_detected or flags.terminal_or_ui_capture or flags.no_real_world_context,
                "No real-world product context is visible",
            ),
        ]
        for include, reason in prioritized:
            if include:
                _append_reason(reasons, reason)

    candidates = [
        (flags.screenshot_detected, "Image appears to be a screenshot rather than a real product photo"),
        (flags.terminal_or_ui_capture, "Visible terminal/UI elements reduce evidentiary value"),
        (
            flags.text_heavy_image and flags.no_real_world_context,
            "Text-heavy screen content is weak evidence of product ownership or condition",
        ),
        (flags.no_real_world_context, "No real-world product context is visible"),
        (flags.fallback_used, "Fallback analysis was used, which reduces confidence in the assessment"),
        (flags.missing_metadata, "Missing metadata weakens provenance even if the image is otherwise authentic"),
        (flags.low_resolution, "Low resolution limits inspection of product details"),
        (flags.low_file_size, "Small file size suggests compression or reposting rather than original capture"),
        (
            ai_signals.ai_generated_probability >= 70,
            "Visual patterns are consistent with AI-generated imagery",
        ),
        (
            45 <= ai_signals.ai_generated_probability < 70,
            "Some visual patterns are consistent with synthetic image generation",
        ),
        (
            ai_signals.manipulation_probability >= 70,
            "Signals suggest the image may have been edited or composited",
        ),
        (
            45 <= ai_signals.manipulation_probability < 70,
            "There are moderate signals of editing or compositing",
        ),
        (
            flags.synthetic_texture_suspected,
            "Surface details appear unnaturally synthetic for a real product photo",
        ),
        (
            bool(metadata.software and _is_editing_software(metadata.software)),
            f"Metadata references image editing or generative software ({metadata.software})",
        ),
    ]

    for include, reason in candidates:
        if include:
            _append_reason(reasons, reason)

    for reason in ai_signals.concise_reasoning:
        if _reason_is_concrete(reason):
            _append_reason(reasons, reason)

    for reason in scoring_reasons:
        _append_reason(reasons, reason)

    if not reasons:
        return ["Evidence is limited, so the image should not be treated as strong proof on its own"]
    return reasons[:5]


def _build_recommendation(risk_level: str, evidence_quality_score: int, flags: DetectedFlags) -> str:
    if evidence_quality_score < 40:
        return "Ask the seller for multiple real photos of the actual product before proceeding."

    if flags.screenshot_detected or flags.terminal_or_ui_capture:
        return (
            "This image is a screenshot/UI capture rather than a real product photo, so it is weak evidence for a buying decision. "
            "Ask for multiple real-world photos before proceeding."
        )

    if risk_level == "Low":
        return "This image appears reasonably usable as supporting evidence, but verify the seller for high-value purchases."
    if risk_level == "Medium":
        return "Ask the seller for multiple real photos of the actual product before proceeding."
    return "Ask the seller for multiple real photos of the actual product before proceeding."


def _append_reason(reasons: list[str], reason: str) -> None:
    normalized = " ".join(reason.split()).strip().rstrip(".")
    if not normalized:
        return

    comparable = normalized.lower()
    if comparable in {existing.lower().rstrip(".") for existing in reasons}:
        return

    reasons.append(normalized)


def _reason_is_concrete(reason: str) -> bool:
    normalized = " ".join(reason.split()).strip()
    if not normalized:
        return False

    generic_phrases = {
        "looks normal",
        "appears trustworthy",
        "nothing seems wrong",
        "image looks normal",
        "no obvious artifacts",
    }
    lowered = normalized.lower()
    return lowered not in generic_phrases and len(normalized.split()) >= 4


def _is_editing_software(software: str) -> bool:
    lowered = software.lower()
    suspicious_markers = ("photoshop", "gimp", "canva", "midjourney", "stable diffusion")
    return any(marker in lowered for marker in suspicious_markers)


def _clamp(value: int) -> int:
    return max(0, min(100, value))
