# Andaaz Se — Virasat AI

> Preserving generations of love, one recipe at a time.

Virasat AI turns videos of family members cooking into structured, evidence-backed recipes, by aligning what they say with what they do.

**Current state: Phase 8 of 9.** Upload a short cooking video and the backend extracts audio and frames with FFmpeg, OpenCV and PySceneDetect. With AWS switched on, it transcribes the speech with Amazon Transcribe, aligns the words with the frames, writes a recipe with a Strands agent on Amazon Bedrock, and goes back to every "thoda sa", "itna" and "jab aisa ho jaye" to work out from the video what the cook meant (the Andaaz Engine). You can then cook from it, ask it questions and compare a photo of your pan with theirs. It runs locally with no account, or hosted with Cognito, DynamoDB and S3. **The AWS integrations have only been tested against local stand-ins; nothing has been run against a real AWS account.** See [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md).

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

