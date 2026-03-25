from __future__ import annotations

import os
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image, UnidentifiedImageError

from app.schemas import AnalysisResponse
from app.services.analyzer import build_assessment
from app.services.image_analysis import InvalidImageError, analyze_image
from app.services.openai_assessor import assess_image

load_dotenv()

app = FastAPI(title="ImageTrust API", version="0.1.0")

frontend_origins_env = os.getenv(
    "FRONTEND_ORIGINS",
    "http://localhost:3000,https://imagetruust.vercel.app"
)

frontend_origins = [origin.strip() for origin in frontend_origins_env.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)



@app.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/analyze", response_model=AnalysisResponse)
async def analyze(file: UploadFile | None = File(default=None), image_url: str | None = Form(default=None)) -> AnalysisResponse:
    if not file and not image_url:
        raise HTTPException(status_code=400, detail="Provide either an image file or an image URL.")

    if file and image_url:
        raise HTTPException(status_code=400, detail="Provide only one input source at a time.")

    try:
        if file:
            image_bytes = await file.read()
            filename = file.filename or "uploaded-image"
            mime_type = file.content_type or _detect_mime_type(image_bytes)
            source_type = "upload"
        else:
            image_bytes, mime_type, filename = await _download_image(image_url or "")
            source_type = "url"

        heuristics, metadata = analyze_image(image_bytes)
        ai_signals = assess_image(image_bytes, mime_type, heuristics, metadata)
        assessment = build_assessment(heuristics, metadata, ai_signals)
    except InvalidImageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=400, detail=f"Unable to fetch image URL: {exc}") from exc

    return AnalysisResponse(
        source_type=source_type,
        filename=filename,
        mime_type=mime_type,
        heuristics=heuristics,
        metadata=metadata,
        assessment=assessment,
    )


async def _download_image(image_url: str) -> tuple[bytes, str, str]:
    parsed = urlparse(image_url)
    if parsed.scheme not in {"http", "https"}:
        raise HTTPException(status_code=400, detail="Image URL must start with http:// or https://.")

    async with httpx.AsyncClient(follow_redirects=True, timeout=20.0) as client:
        response = await client.get(image_url)
        response.raise_for_status()
        image_bytes = response.content
        mime_type = response.headers.get("content-type", "").split(";")[0] or _detect_mime_type(image_bytes)

    filename = Path(parsed.path).name or "remote-image"
    return image_bytes, mime_type, filename


def _detect_mime_type(image_bytes: bytes) -> str:
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            image_format = (image.format or "").lower()
    except UnidentifiedImageError as exc:
        raise InvalidImageError("Unable to determine image type.") from exc

    if not image_format:
        raise InvalidImageError("Unable to determine image type.")

    format_to_mime = {
        "jpeg": "image/jpeg",
        "jpg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
        "gif": "image/gif",
        "bmp": "image/bmp",
        "tiff": "image/tiff",
    }
    return format_to_mime.get(image_format, f"image/{image_format}")
