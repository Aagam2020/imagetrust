import unittest

from app.schemas import Heuristics, Metadata, OpenAISignals
from app.services.analyzer import build_assessment


def _heuristics() -> Heuristics:
    return Heuristics(
        width=1080,
        height=1920,
        resolution="1080x1920",
        file_size_bytes=250_000,
        file_size_kb=244.14,
        metadata_missing=False,
        resembles_screen=False,
        low_resolution=False,
        low_file_size=False,
    )


def _metadata() -> Metadata:
    return Metadata(exif_present=True, camera_model="iPhone", software=None, tags_found=["Image Model"])


class BuildAssessmentTests(unittest.TestCase):
    def test_screenshot_without_ai_flags_is_medium_with_low_evidence_language(self) -> None:
        assessment = build_assessment(
            _heuristics(),
            _metadata(),
            OpenAISignals(
                ai_generated_probability=10,
                manipulation_probability=10,
                detected_flags=["screenshot_detected"],
                concise_reasoning=[],
                raw_openai_output={},
            ),
        )

        self.assertEqual(assessment.evidence_quality, 60)
        self.assertEqual(assessment.risk_level, "Medium")
        self.assertIn("not strongly flagged as AI-generated or manipulated", assessment.key_reasons[0])

    def test_screenshot_and_ui_capture_force_high_risk(self) -> None:
        assessment = build_assessment(
            _heuristics(),
            _metadata(),
            OpenAISignals(
                ai_generated_probability=15,
                manipulation_probability=15,
                detected_flags=["screenshot_detected", "terminal_or_ui_capture"],
                concise_reasoning=[],
                raw_openai_output={},
            ),
        )

        self.assertEqual(assessment.evidence_quality, 30)
        self.assertEqual(assessment.risk_level, "High")
        self.assertEqual(
            assessment.recommendation,
            "Ask the seller for multiple real photos of the actual product before proceeding.",
        )


if __name__ == "__main__":
    unittest.main()
