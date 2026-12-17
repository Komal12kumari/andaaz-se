# Andaaz Se — Virasat AI

> Preserving generations of love, one recipe at a time.

Virasat AI turns videos of family members cooking into structured, evidence-backed recipes, by aligning what they say with what they do.

## For judges

**What it is.** In many Indian homes recipes are never written down. Dadi says "thoda sa namak" and "itna doodh", and when she is gone the recipe goes with her. Andaaz Se is a web app that turns a video of her cooking into a recipe, matching what she says to what her hands are doing, and it never invents an amount she didn't say.

**Where AWS is used.** Every AI step after speech-to-text is an [AWS Strands Agents](https://strandsagents.com) agent: describing the frames, writing the recipe, interpreting phrases like "thoda sa", answering questions while you cook, and comparing a photo of your pan. See [backend/app/ai/agents.py](backend/app/ai/agents.py). The agents run on Amazon Bedrock (`APP_MODE=aws`) or, so students can run it at no cost, on Google Gemini's free tier (`APP_MODE=free`).

**What has been tested.** The free mode has been run end to end with real Whisper and Gemini on a short English test video. The Bedrock, Transcribe and other AWS cloud integrations are tested against local stand-ins and have not been run on a real AWS account.

### Try it in 5 minutes

You need [Node.js 20.9+](https://nodejs.org) and [Python 3.12](https://python.org).

1. `git clone https://github.com/Komal12kumari/andaaz-se.git`
2. **To look around with sample recipes, no key needed:** double-click `start.bat` (Windows). The app opens at http://localhost:3000.
3. **To make a recipe from your own video:** get a free key at https://aistudio.google.com/apikey, create a file named `.env` in the project folder with the lines below, run `start.bat`, and upload a short MP4 of someone talking while they cook at http://localhost:3000/upload.

   ```
   APP_MODE=free
   GEMINI_API_KEY=your key
   GEMINI_MODEL_ID=gemini-3.5-flash-lite
   ```

The speech model (about 500 MB) downloads on the first video. More detail in [docs/FREE_SETUP.md](docs/FREE_SETUP.md). On macOS or Linux, use the manual commands under "Run locally".

## Requirements

- Node.js 20.9+ (developed on 24)
- Python 3.11+ (developed on 3.12)
- No AWS account needed for demo mode. For AI processing, see [docs/AWS_SETUP.md](docs/AWS_SETUP.md)
- No separate FFmpeg install: a build comes with the Python requirements

## Quick start (Windows)

- Double-click `start.bat` to run the app. It sets up anything missing, starts both servers and opens the browser.
- Double-click `test.bat` to run every test and a production build. About 10 minutes.

To do the same by hand, read on.

## Run locally (Windows PowerShell)

Both servers are needed. Backend, terminal 1:

```powershell
cd backend
python -m venv .venv                                   # first time only
.venv\Scripts\python -m pip install -r requirements-dev.txt   # first time only
.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

Frontend, terminal 2:

```powershell
cd frontend
npm install     # first time only
npm run dev
```

- App: http://localhost:3000
- Demo cookbook: http://localhost:3000/dashboard
- API health: http://localhost:8000/api/v1/health
- API docs: http://localhost:8000/docs

On macOS/Linux replace `.venv\Scripts\python` with `.venv/bin/python`.

The backend alone can also run in Docker: `docker compose up --build`. To run the production containers locally, or to deploy, see [docs/DEPLOY.md](docs/DEPLOY.md).

## Checks

```powershell
cd backend
.venv\Scripts\python -m pytest

cd ..\frontend
npm run lint
npm run typecheck
npm run build
npm run test:e2e   # builds and starts its own servers on 3100 and 8100-8102; uses Microsoft Edge (PW_CHANNEL=chrome for Chrome)
```

## How it fits together

```
Next.js (3000)  --  /api/v1/*, bearer token  -->  FastAPI (8000)
                                                    |-- repositories   SQLite         (backend/.data/virasat.db)
                                                    |-- media storage  local disk     (backend/.data/media/)
                                                    |-- derived data   local disk     (backend/.data/work/)
                                                    |-- auth           signed anonymous session
                                                    |-- assistant      text search over the recipe
                                                    `-- job worker     in-process, state persisted
```

### From video to recipe

| Stage | Where | What happens |
|---|---|---|
| 1. upload | local | Verify the stored file against its hash |
| 2. prepare | local, FFmpeg | A 10 fps proxy and 16 kHz audio, both starting at the same time zero. Length limit enforced |
| 3. scenes | local, PySceneDetect + OpenCV | Find cuts, sample key frames, drop near-identical ones |
| 4. listen | Amazon Transcribe | Word-level timestamps, Hindi and English |
| 5. align | local | Group words into moments. Pick frames at pointing words (*itna*, *aise*, *this*) and just after, bounded by scene cuts |
| 6. observe | Amazon Bedrock | Describe what is visible in each moment's frames |
| 7. generate | Strands agent on Bedrock | Draft ingredients and steps, citing moments by id |
| 8. andaaz | local + Bedrock | Find vague phrases in the word-level transcript, take frames before, during and after each, and ask the model twice with identical text: once without the frames, once with them |
| 9. validate | local | Resolve ids to timestamps, copy speech from the transcript, remove any amount, time or temperature that wasn't said (in the quantity fields and in all model-written text), validate against the Pydantic recipe contract |

The judge-facing walkthrough of this is in [docs/JUDGE_DEMO.md](docs/JUDGE_DEMO.md).

In demo mode a job runs stages 1 to 3 and stops. A retry resumes from the failed stage and does not repeat paid calls that already succeeded.

## Modes

`APP_MODE` decides whether AI runs. Where data lives and how people sign in are separate settings.

| Setting | Default, for your laptop | Hosted |
|---|---|---|
| `APP_MODE` | `demo`: no transcription or models; recipe questions are a plain text search | `aws`: Transcribe, and Strands + Bedrock for recipes, the Andaaz Engine, questions and photo checks |
| `DATABASE_BACKEND` | `sqlite` | `dynamodb` |
| `STORAGE_BACKEND` | `local` disk | `s3`, private bucket with presigned links |
| `AUTH_BACKEND` | `local`: anonymous session per browser. **Keep it on localhost** | `cognito`: email and password, invitation-only by default |

Demo mode constructs no AWS clients. AWS failures surface as errors and are never replaced with sample output.

To start over, stop the backend and delete `backend/.data`. That removes all uploaded videos and saved changes.

## Demo content

All recipes, people, quotes, timestamps and interpretations in `sample-data/` are hand-written and fictional. Illustrations are original SVGs. Food photos are Creative Commons licensed; attribution is in `frontend/src/lib/photo-credits.json` and shown at `/credits`.

