# Running the AI for free

`APP_MODE=free` runs the same pipeline as `APP_MODE=aws` with two parts swapped:

- Speech to text: Whisper (faster-whisper) on this computer. The model, about 500 MB, is downloaded once into `backend/.data/models/`.
- The model behind the Strands agents: Google Gemini, with a key from https://aistudio.google.com/apikey.

In `.env` at the project root:

```
APP_MODE=free
GEMINI_API_KEY=your key
GEMINI_MODEL_ID=gemini-3.5-flash-lite
```

Then run `start.bat`. If the packages were installed before this mode existed, run
`backend\.venv\Scripts\python -m pip install -r backend\requirements-dev.txt` once.

The transcript and selected frames are sent to Google. The free tier has rate and daily limits, and Google may use
free-tier content to improve its products, so don't use a video that is private. Keep the key in `.env` only.
