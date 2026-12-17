# Development progress

## Phase 1: Foundation
- [x] Monorepo, Next.js frontend, FastAPI backend
- [x] Design system (palette, typography, shadcn/ui)
- [x] Landing page
- [x] Dashboard foundation (search, filters, favourites, collections)
- [x] Six sample recipes + Pydantic recipe contract
- [x] Basic read-only recipe view
- [x] `GET /api/v1/health`
- [x] Pytest and Playwright suites

## Phase 2: Complete frontend on sample data
- [x] Upload page (dropzone, camera recording, metadata form, consent). Local only, nothing is uploaded
- [x] Processing page UI (labelled timed walkthrough, with failure and retry)
- [x] Full recipe details (player, checklist, timestamp navigation, checkpoints, edit, soft delete)
- [x] "See What AI Understood" with evidence scrubber and confirm / correct / unknown
- [x] Guided cooking mode (timers, voice, replay, local pan photo)
- [x] AI assistant interface (deterministic recipe search, no model connected)
- [x] Family vault (members, collections, favourites, recently deleted)
- [x] Authentication screens (validation only, no accounts)
- [x] Dashboard wired to family state
- [x] Licensed food photography with credits page

## Phase 3: Backend APIs
- [x] Repository and storage interfaces, SQLite and local-disk adapters
- [x] Anonymous signed sessions with ownership checks
- [x] Recipe CRUD, soft and permanent delete, favourites, checklist, measurement confirmation, collections
- [x] Presigned uploads with size and file-signature validation, signed playback URLs
- [x] Persistent jobs: status, retry, duplicate prevention, recovery of interrupted jobs
- [x] Frontend reads and writes everything through the API
- [x] Pytest API/job tests and Playwright journeys against the real backend

Known gaps: video duration is not limited server-side (needs ffprobe, Phase 4); `/compare` returns 501 (Phase 7); abandoned uploads that never became a recipe are not swept; the Docker image has not been built or run.

## Phase 4: Media pipeline
- [x] FFmpeg (bundled via imageio-ffmpeg): proxy video and audio on a shared timeline, duration limit
- [x] Scene detection (PySceneDetect), timestamp-based frame extraction (OpenCV), duplicate frame filtering
- [x] Temporal alignment of words to frames, with pointing-word anchors and scene-cut bounds
- [x] Tested on generated videos with known content, and run on real cooking footage (20 s and 76 s)

## Phase 5: AWS AI
- [x] Amazon Transcribe adapter with S3 staging and cleanup
- [x] Strands agents on Bedrock: frame observation and recipe drafting, Pydantic structured output
- [x] Grounding validator between model output and the saved recipe
- [x] UI for real recipes: stored video, extracted frames, stage status, AWS disclosure
- [x] CloudFormation template, least-privilege policy, `python -m app.check_aws`, `docs/AWS_SETUP.md`
- [x] Full pipeline tested over HTTP and in the browser against a local fake AWS
- [ ] **Run against a real AWS account** (needs the owner's setup and approval)
- [ ] Evaluate Transcribe on real Hinglish recordings; tune alignment windows and prompts on real output

Known gaps: cloud integrations are unverified against real AWS; the Docker image has not been built or run; media storage is local disk (hosted storage moves to Phase 8); `/compare` returns 501 (Phase 7).

## Phase 6: Andaaz Engine
- [x] Deterministic detection of vague phrases (Devanagari and Latin) with word-level timestamps
- [x] Before / as-said / after frames per moment, bounded by scene cuts
- [x] Controlled comparison: the same text sent to the model without and with frames
- [x] Measurement guard over all model-written text. This also closes a Phase 5 gap, where only the quantity and timer fields were checked and an amount written into a step instruction was not
- [x] Four-column interface with words-only / words + video switch, evidence player, editable measurements
- [x] Tested over HTTP and in the browser against the local fake AWS; samples updated and held to the same rule by a test
- [ ] **Judge the quality of real model readings on a real recording** (needs the AWS setup)

Known gaps: the phrase list is finite; the guard catches a number next to a known unit, so bare counts ("5 pods") and unusual units pass; it checks that an amount was said, not that it was said about the right ingredient; recipes generated before this phase are not re-analysed.

## Phase 7: Cooking experience
- [x] Recipe-grounded assistant on Bedrock (aws mode): answers cite steps, pass through the measurement guard, and never fall back to text search on failure
- [x] Progress photo comparison against the family's own frame for that step; photos are re-encoded (EXIF dropped), not stored, and safety or doneness claims are filtered
- [x] Guided cooking: resumes at the saved step, shows the step's Andaaz moments and family decisions, keeps the screen awake
- [x] Daily per-person and server-wide ceilings on videos, questions and photo checks
- [ ] **Judge answers and photo comparisons from a real model** (needs the AWS setup)

## Phase 8: Accounts, persistence, deployment
- [x] Cognito sign-in, invitation-only by default, password reset, server-side sign-out (`AUTH_BACKEND=cognito`)
- [x] DynamoDB repositories, held to the same contract tests as SQLite (`DATABASE_BACKEND=dynamodb`)
- [x] S3 media storage with presigned upload and playback; derived frames and results mirrored to the bucket (`STORAGE_BACKEND=s3`)
- [x] Production images and compose stack, built and smoke-tested locally including video processing in the Linux image
- [x] CloudFormation template (`cfn-lint` clean) and `docs/DEPLOY.md`
- [x] Independent security, privacy, cost and reliability review; findings fixed with regression tests or documented
- [ ] **Deploy to a real AWS account** (needs the owner's approval)

Verification: 537 backend tests, 110 browser tests, including one end-to-end test of the production configuration (Cognito + DynamoDB + S3 + AI pipeline together, with the server replaced halfway through). `test.bat` runs all checks. DynamoDB and S3 are tested against moto, Cognito, Transcribe and Bedrock against a local fake. None of it has run against real AWS.

Known gaps: one backend process only (the job worker assumes it); no account deletion; long-open playback links may expire early on EC2; Step Functions was not used, the in-process worker with persisted state was enough.

## Free mode (added 17 Dec)
- [x] `APP_MODE=free`: Whisper on-device for speech, Strands agents on Gemini for the model. See `docs/FREE_SETUP.md`
- [x] Whisper word timestamps checked locally on generated English speech
- [ ] **Run a real cooking video end to end with a Gemini key**; judge Hindi/Hinglish quality

## Phase 9: Demo readiness
- [ ] UI polish, evaluation runs, docs, architecture diagrams, pitch
