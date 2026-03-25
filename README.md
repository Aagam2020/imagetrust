# ImageTrust

ImageTrust is a local-first MVP that evaluates whether a marketplace product image appears trustworthy, AI-generated, or manipulated. It combines image metadata, simple heuristics, and OpenAI vision reasoning into a single trust assessment.

## Stack

- Frontend: Next.js App Router with TypeScript
- Backend: FastAPI, Pillow, exifread
- AI: OpenAI API via `OPENAI_API_KEY`

## Project Structure

- `frontend/`: Next.js UI for uploads, URL input, and results
- `backend/`: FastAPI API for image processing and OpenAI assessment

## Backend Setup

1. Create a virtual environment and install dependencies:

   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Configure environment variables:

   ```bash
   cp .env.example .env
   ```

3. Add your OpenAI API key to `backend/.env`.

4. Start the API:

   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

5. Verify health:

   ```bash
   curl http://localhost:8000/health
   ```

## Frontend Setup

1. Install dependencies:

   ```bash
   cd frontend
   npm install
   ```

2. Configure the frontend environment:

   ```bash
   cp .env.local.example .env.local
   ```

3. Start the frontend:

   ```bash
   npm run dev
   ```

4. Open `http://localhost:3000`.

## How It Works

1. Submit either a local image upload or a remote image URL.
2. The backend extracts EXIF metadata and computes heuristics like resolution, file size, and whether metadata is missing.
3. The backend sends the image plus those signals to OpenAI for a structured forensic assessment.
4. The API applies a small local penalty model so missing metadata and obvious editing traces reduce the final trust score.
5. The frontend renders the trust score, risk level, AI/manipulation probabilities, reasons, and recommendation.

## API

### `POST /analyze`

Multipart form request. Provide one of:

- `file`: uploaded image file
- `image_url`: remote image URL

Example with a URL:

```bash
curl -X POST http://localhost:8000/analyze \
  -F "image_url=https://example.com/product.jpg"
```

## Error Handling

- Invalid or non-image uploads return `400`
- Invalid or unreachable image URLs return `400`
- Missing OpenAI configuration or malformed model output returns `502`

## Notes

- No authentication or database is included.
- The app is designed to run entirely locally, apart from OpenAI API calls and remote image fetches when you submit a URL.
