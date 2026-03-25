from typing import Any, Literal

from pydantic import BaseModel, Field


class Heuristics(BaseModel):
    width: int
    height: int
    resolution: str
    file_size_bytes: int
    file_size_kb: float
    metadata_missing: bool
    resembles_screen: bool
    low_resolution: bool
    low_file_size: bool


class Metadata(BaseModel):
    exif_present: bool
    camera_model: str | None = None
    software: str | None = None
    tags_found: list[str] = Field(default_factory=list)


class OpenAISignals(BaseModel):
    ai_generated_probability: int = Field(ge=0, le=100)
    manipulation_probability: int = Field(ge=0, le=100)
    detected_flags: list[str] = Field(default_factory=list, max_length=10)
    concise_reasoning: list[str] = Field(default_factory=list, max_length=6)
    raw_openai_output: dict[str, Any] = Field(default_factory=dict)


class DetectedFlags(BaseModel):
    screenshot_detected: bool = False
    text_heavy_image: bool = False
    terminal_or_ui_capture: bool = False
    fallback_used: bool = False
    missing_metadata: bool = False
    low_resolution: bool = False
    low_file_size: bool = False
    no_real_world_context: bool = False
    synthetic_texture_suspected: bool = False
    manipulation_suspected: bool = False
    high_ai_risk: bool = False

    def active_flags(self) -> list[str]:
        return [name for name, enabled in self.model_dump().items() if enabled]


class InternalDebug(BaseModel):
    authenticity_risk_score: int = Field(ge=0, le=100)
    evidence_quality_score: int = Field(ge=0, le=100)
    hard_overrides_triggered: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)
    raw_openai_output: dict[str, Any] = Field(default_factory=dict)


class AIAssessment(BaseModel):
    ai_generated_probability: int = Field(ge=0, le=100)
    manipulation_probability: int = Field(ge=0, le=100)
    evidence_quality: int = Field(ge=0, le=100)
    trust_score: int = Field(ge=0, le=100)
    risk_level: Literal["Low", "Medium", "High"]
    key_reasons: list[str] = Field(min_length=1, max_length=5)
    recommendation: str
    internal_debug: InternalDebug


class AnalysisResponse(BaseModel):
    source_type: Literal["upload", "url"]
    filename: str
    mime_type: str
    heuristics: Heuristics
    metadata: Metadata
    assessment: AIAssessment
