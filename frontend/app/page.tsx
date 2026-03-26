"use client";

import { ChangeEvent, FormEvent, useEffect, useState } from "react";

type AnalysisResponse = {
  source_type: "upload" | "url";
  filename: string;
  mime_type: string;
  heuristics: {
    width: number;
    height: number;
    resolution: string;
    file_size_bytes: number;
    file_size_kb: number;
    metadata_missing: boolean;
    resembles_screen: boolean;
    low_resolution: boolean;
    low_file_size: boolean;
  };
  metadata: {
    exif_present: boolean;
    camera_model: string | null;
    software: string | null;
    tags_found: string[];
  };
  assessment: {
    ai_generated_probability: number;
    manipulation_probability: number;
    evidence_quality: number;
    trust_score: number;
    risk_level: "Low" | "Medium" | "High";
    key_reasons: string[];
    recommendation: string;
  };
};

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

const FAQ_ITEMS = [
  {
    question: "What does High Risk mean?",
    answer:
      "High Risk means the image is a weak basis for a buying decision. It may be a screenshot, lack useful provenance, or show signs that reduce confidence.",
  },
  {
    question: "Does high risk mean fake?",
    answer:
      "No. High Risk does not automatically mean the image is fake. It means the image is not dependable enough on its own when you are deciding whether to buy.",
  },
  {
    question: "What is Evidence Quality?",
    answer:
      "Evidence Quality reflects how useful the image is as proof of the actual product. Real-world photos with visible detail and stronger provenance score better than screenshots or heavily compressed images.",
  },
  {
    question: "Why are screenshots risky?",
    answer:
      "Screenshots often show listing pages, chats, or UI elements instead of the real product in context. That makes them poor evidence of ownership, condition, or authenticity.",
  },
  {
    question: "What should I do next?",
    answer:
      "Use the verdict as a filter, not the final word. If the image is risky or weak, ask for multiple real photos of the actual product from different angles before you proceed.",
  },
  {
    question: "What is metadata?",
    answer:
      "Metadata is background information embedded in an image file, such as device details or software tags. It can help with provenance, but missing metadata alone does not prove an image is fake.",
  },
] as const;

function getEvidenceLabel(score: number): "High" | "Medium" | "Low" {
  if (score >= 70) {
    return "High";
  }
  if (score >= 40) {
    return "Medium";
  }
  return "Low";
}

function getVerdict(riskLevel: AnalysisResponse["assessment"]["risk_level"]) {
  if (riskLevel === "Low") {
    return {
      tone: "positive",
      headline: "Looks reliable for decision-making",
      supporting: "This image appears useful for evaluating the product, though it should still be one input among others.",
    } as const;
  }

  if (riskLevel === "Medium") {
    return {
      tone: "caution",
      headline: "Use caution before relying on this image",
      supporting: "There are enough weak signals here that you should ask for stronger product evidence before buying.",
    } as const;
  }

  return {
    tone: "warning",
    headline: "Not reliable for a buying decision",
    supporting: "The image may still be real, but it is not strong enough evidence to trust on its own.",
  } as const;
}

function getRecommendation(result: AnalysisResponse) {
  if (result.assessment.risk_level === "Low") {
    return result.assessment.recommendation;
  }

  return "Ask the seller for multiple real photos of the actual product before proceeding.";
}

export default function Home() {
  const [mode, setMode] = useState<"upload" | "url">("upload");
  const [file, setFile] = useState<File | null>(null);
  const [imageUrl, setImageUrl] = useState("");
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [result, setResult] = useState<AnalysisResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    return () => {
      if (previewUrl?.startsWith("blob:")) {
        URL.revokeObjectURL(previewUrl);
      }
    };
  }, [previewUrl]);

  const onFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const nextFile = event.target.files?.[0] ?? null;
    if (previewUrl?.startsWith("blob:")) {
      URL.revokeObjectURL(previewUrl);
    }
    setFile(nextFile);
    setResult(null);
    setError(null);
    setPreviewUrl(nextFile ? URL.createObjectURL(nextFile) : null);
  };

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const formData = new FormData();

      if (mode === "upload") {
        if (!file) {
          throw new Error("Select an image file to analyze.");
        }
        formData.append("file", file);
      } else {
        if (!imageUrl.trim()) {
          throw new Error("Paste an image URL to analyze.");
        }
        formData.append("image_url", imageUrl.trim());
        setPreviewUrl(imageUrl.trim());
      }

      const response = await fetch(`${API_BASE_URL}/analyze`, {
        method: "POST",
        body: formData,
      });

      const payload = await response.json().catch(() => null);
      if (!response.ok) {
        throw new Error(payload?.detail ?? "Analysis failed.");
      }

      setResult(payload);
    } catch (submissionError) {
      setError(submissionError instanceof Error ? submissionError.message : "Unexpected error.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="page-shell">
      <section className="hero">
        <div className="hero-copy">
          <div className="eyebrow">ImageTrust</div>
          <h1>Don&apos;t trust every product image.</h1>
          <p className="hero-subheadline">
            We check if an image is actually useful or just misleading.
          </p>
          <p className="hero-helper">Upload a product image. Get a clear verdict in seconds.</p>
        </div>
        <div className="hero-aside">
          <div className="hero-note">
            <span className="hero-note-label">Built for real buying decisions</span>
            <p>
              Separate authenticity signals from trustworthiness, so you can tell whether the image is
              helpful, not just whether it looks synthetic.
            </p>
          </div>
        </div>
      </section>

      <section className="intake-section">
        <div className="section-head">
          <div>
            <div className="section-label">Check this image</div>
            <p className="section-intro">Upload a photo or paste a listing image URL to get a fast verdict.</p>
          </div>
        </div>

        <div className="mode-toggle" role="tablist" aria-label="Input mode">
          <button
            type="button"
            className={mode === "upload" ? "active" : ""}
            onClick={() => {
              setMode("upload");
              setError(null);
              setImageUrl("");
            }}
          >
            Upload image
          </button>
          <button
            type="button"
            className={mode === "url" ? "active" : ""}
            onClick={() => {
              setMode("url");
              setError(null);
              setFile(null);
              if (previewUrl?.startsWith("blob:")) {
                URL.revokeObjectURL(previewUrl);
              }
              setPreviewUrl(null);
            }}
          >
            Paste image URL
          </button>
        </div>

        <form className="analysis-form" onSubmit={onSubmit}>
          {mode === "upload" ? (
            <label className="upload-zone">
              <span>Select a product image</span>
              <input className="sr-only-file-input" accept="image/*" type="file" onChange={onFileChange} />
              <div className="upload-zone-inner">
                <div className="upload-trigger-row">
                  <span className="upload-trigger">Choose image</span>
                  <span className="upload-hint desktop-only">or drag and drop into this area</span>
                </div>
                <p className="upload-supporting">
                  Uses visual, metadata, and provenance-style signals to assess whether an image is dependable for a
                  buying decision.
                </p>
                <small className="upload-file-name">
                  {file ? file.name : "No image selected yet. PNG, JPG, WEBP, and similar formats supported."}
                </small>
              </div>
            </label>
          ) : (
            <label className="field url-field">
              <span>Image URL</span>
              <input
                type="url"
                placeholder="https://example.com/product-image.jpg"
                value={imageUrl}
                onChange={(event) => setImageUrl(event.target.value)}
              />
              <small className="field-helper">
                Uses visual, metadata, and provenance-style signals to assess whether an image is dependable for a
                buying decision.
              </small>
            </label>
          )}

          <button className="submit-button" type="submit" disabled={loading}>
            {loading ? "Checking..." : "Check image trust"}
          </button>
        </form>

        {error ? <div className="error-banner">{error}</div> : null}
      </section>

      <section className="results-grid">
        <div className="preview-column">
          <div className="section-head">
            <div className="section-label">Preview</div>
          </div>
          {previewUrl ? (
            <div className="preview-frame">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={previewUrl} alt="Preview of submitted image" />
            </div>
          ) : (
            <div className="empty-state">Your selected image preview will appear here.</div>
          )}
        </div>

        <div className="report-column">
          <div className="section-head">
            <div className="section-label">Result</div>
          </div>
          {result ? (
            <>
              {(() => {
                const verdict = getVerdict(result.assessment.risk_level);
                const evidenceLabel = getEvidenceLabel(result.assessment.evidence_quality);

                return (
                  <>
                    <div className={`verdict-banner ${verdict.tone}`}>
                      <div className="verdict-kicker">Verdict</div>
                      <h2>{verdict.headline}</h2>
                      <p>{verdict.supporting}</p>
                    </div>

                    <div className="score-row">
                      <div>
                        <div className="metric-label">Trust Score</div>
                        <div className="trust-score">{result.assessment.trust_score}</div>
                      </div>
                      <span className={`risk-badge ${result.assessment.risk_level.toLowerCase()}`}>
                        {result.assessment.risk_level} risk
                      </span>
                    </div>

                    <div className="detail-header">
                      <h2>How useful this image is</h2>
                      <p>
                        This is the buying-decision layer. AI and manipulation probabilities are separate
                        supporting signals.
                      </p>
                    </div>

                    <div className="metric-grid">
                      <div className="metric-item">
                        <span>AI probability</span>
                        <strong>{result.assessment.ai_generated_probability}%</strong>
                      </div>
                      <div className="metric-item">
                        <span>Manipulation probability</span>
                        <strong>{result.assessment.manipulation_probability}%</strong>
                      </div>
                      <div className="metric-item">
                        <span>Evidence Quality</span>
                        <strong>{evidenceLabel}</strong>
                        <span>{result.assessment.evidence_quality}/100 evidence score</span>
                      </div>
                      <div className="metric-item">
                        <span>Image source</span>
                        <strong>{result.source_type === "upload" ? "Uploaded file" : "Image URL"}</strong>
                        <span>{result.filename}</span>
                      </div>
                    </div>

                    <div className="detail-stack">
                      <div className="detail-section">
                        <h2>Why we flagged this</h2>
                        <ul className="key-reason-list">
                          {result.assessment.key_reasons.map((reason) => (
                            <li key={reason}>{reason}</li>
                          ))}
                        </ul>
                      </div>

                      <div className="detail-section">
                        <h2>Recommendation</h2>
                        <p>{getRecommendation(result)}</p>
                      </div>
                    </div>

                    <details className="analysis-details">
                      <summary>See how this was analyzed</summary>
                      <div className="analysis-breakdown">
                        <div className="detail-section">
                          <h2>Metadata</h2>
                          <p className="analysis-summary">
                            This metadata helps show whether the file carries useful provenance clues.
                          </p>
                          <dl className="detail-grid">
                            <div className="detail-list">
                              <dt>EXIF present</dt>
                              <dd>{result.metadata.exif_present ? "Yes" : "No"}</dd>
                            </div>
                            <div className="detail-list">
                              <dt>Camera</dt>
                              <dd>{result.metadata.camera_model ?? "Unavailable"}</dd>
                            </div>
                            <div className="detail-list">
                              <dt>Software</dt>
                              <dd>{result.metadata.software ?? "Unavailable"}</dd>
                            </div>
                            <div className="detail-list">
                              <dt>Tags</dt>
                              <dd>
                                {result.metadata.tags_found.length > 0
                                  ? result.metadata.tags_found.join(", ")
                                  : "None"}
                              </dd>
                            </div>
                          </dl>
                        </div>

                        <div className="detail-section">
                          <h2>Technical signals</h2>
                          <p className="analysis-summary">
                            These technical checks support the verdict by describing file quality and likely source.
                          </p>
                          <dl className="detail-grid">
                            <div className="detail-list">
                              <dt>Resolution</dt>
                              <dd>{result.heuristics.resolution}</dd>
                            </div>
                            <div className="detail-list">
                              <dt>File size</dt>
                              <dd>{result.heuristics.file_size_kb} KB</dd>
                            </div>
                            <div className="detail-list">
                              <dt>Metadata missing</dt>
                              <dd>{result.heuristics.metadata_missing ? "Yes" : "No"}</dd>
                            </div>
                            <div className="detail-list">
                              <dt>Screen-like image</dt>
                              <dd>{result.heuristics.resembles_screen ? "Yes" : "No"}</dd>
                            </div>
                            <div className="detail-list">
                              <dt>Low resolution</dt>
                              <dd>{result.heuristics.low_resolution ? "Yes" : "No"}</dd>
                            </div>
                            <div className="detail-list">
                              <dt>Low file size</dt>
                              <dd>{result.heuristics.low_file_size ? "Yes" : "No"}</dd>
                            </div>
                            <div className="detail-list">
                              <dt>MIME type</dt>
                              <dd>{result.mime_type}</dd>
                            </div>
                          </dl>
                        </div>
                      </div>
                    </details>
                  </>
                );
              })()}
            </>
          ) : (
            <div className="empty-state">
              Submit an image to see a clear verdict, supporting signals, and what to ask for next.
            </div>
          )}
        </div>
      </section>

      <section className="faq-section">
        <div className="section-label">FAQ</div>
        <h2>Questions buyers usually have</h2>
        <div className="faq-list">
          {FAQ_ITEMS.map((item) => (
            <details key={item.question} className="faq-item">
              <summary>
                <span>{item.question}</span>
                <span className="faq-icon" aria-hidden="true" />
              </summary>
              <p>{item.answer}</p>
            </details>
          ))}
        </div>
      </section>

      <footer className="page-attribution" aria-label="Site attribution">
        <p>
          Built by{" "}
          <a
            href="https://github.com/Aagam2020"
            target="_blank"
            rel="noreferrer"
            className="page-attribution-link"
          >
            Aagam Shah
          </a>
        </p>
      </footer>
    </main>
  );
}
