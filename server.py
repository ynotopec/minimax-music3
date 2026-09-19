"""FastAPI backend for MiniMax Music3 music generation."""

import os
import uuid
import asyncio
from pathlib import Path
from typing import Optional

import torch
import soundfile as sf
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

app = FastAPI(title="MiniMax Music3", version="0.1.0")

# ── Configuration ───────────────────────────────────────────────────────────

MODEL_DIR = os.getenv("MODEL_PATH", "/home/ai-agent/.cache/huggingface/hub/models--MiniMaxAI--MiniMax-Music3")
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "/tmp/minimax-music3/outputs"))
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ── Model ──────────────────────────────────────────────────────────────────

model = None
tokenizer = None


def load_model():
    """Lazy-load the MiniMax Music3 model."""
    global model, tokenizer
    if model is not None:
        return model

    try:
        from diffusers import MiniMaxMusic3Pipeline
        model = MiniMaxMusic3Pipeline.from_pretrained(MODEL_DIR)
        model = model.to("cuda" if torch.cuda.is_available() else "cpu")
        tokenizer = model.tokenizer
        print(f"✅ Model loaded from {MODEL_DIR}")
    except Exception as e:
        print(f"❌ Failed to load model: {e}")
        print(f"   Make sure you run: python3 -c \"from diffusers import MiniMaxMusic3Pipeline; pipeline = MiniMaxMusic3Pipeline.from_pretrained('{MODEL_DIR}')\"")
        raise

    return model


# ── Pydantic models ────────────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    prompt: str
    duration: float = 10.0  # seconds
    negative_prompt: Optional[str] = None


# ── Routes ─────────────────────────────────────────────────────────────────

@app.get("/")
def index():
    return FileResponse(str(Path(__file__).parent / "static" / "index.html"))


@app.get("/health")
def health():
    return {"status": "ok", "model_loaded": model is not None}


@app.post("/generate")
async def generate(request: GenerateRequest):
    """Generate music from text prompt."""
    try:
        pipe = load_model()
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Model not loaded: {e}")

    # Generate audio
    try:
        audio = pipe(
            prompt=request.prompt,
            duration=request.duration,
            negative_prompt=request.negative_prompt,
        )

        # Save to file
        filename = f"{uuid.uuid4().hex}.wav"
        filepath = OUTPUT_DIR / filename
        samplerate = getattr(model, 'samplerate', 32000)  # default 32kHz for MiniMax
        sf.write(str(filepath), audio[0].cpu().numpy(), samplerate)

        return {
            "status": "success",
            "audio_url": f"/audio/{filename}",
            "prompt": request.prompt,
            "duration": request.duration,
            "filename": filename,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Generation failed: {str(e)}")


@app.get("/audio/{filename}")
def get_audio(filename: str):
    """Serve generated audio file."""
    filepath = OUTPUT_DIR / filename
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="Audio file not found")
    return FileResponse(str(filepath), media_type="audio/wav")


# ── Entrypoint ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=HOST, port=PORT)
