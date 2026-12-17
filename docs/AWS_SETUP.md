# AWS setup

What you need to do to turn on AI processing. Allow about half an hour; most of it is waiting for AWS.

Demo mode needs none of this. It stores videos, runs FFmpeg and extracts frames entirely on your machine.

## What will use AWS

| Service | What is sent | What stays behind |
|---|---|---|
| Amazon S3 | The extracted audio (not the video), for the minutes a transcription takes | Nothing. The app deletes it, and a lifecycle rule deletes leftovers after a day |
| Amazon Transcribe | That audio | Nothing. The app deletes the job after reading the result |
| Amazon Bedrock | Up to 60 small frames per video, plus the transcript | See the [Bedrock data protection docs](https://docs.aws.amazon.com/bedrock/latest/userguide/data-protection.html) |

If you ask the assistant a question, the question and that recipe's text go to Bedrock. If you compare a photo in cooking mode, the photo and one frame from your video do.

This guide turns on AI for the app running on your machine: the video file, the database and the finished recipes stay in `backend/.data`. To host the app, with DynamoDB, S3 storage and sign-in, see [DEPLOY.md](DEPLOY.md).

## What it costs

You pay per use: Transcribe per second of audio, Bedrock per token (images count as tokens), S3 close to nothing at this volume. A short video makes about four Bedrock calls: frame observation, the recipe draft, and two for the Andaaz Engine (none for those two if no vague phrases are found). The engine handles up to 12 moments of 3 frames each, in batches of 6, so it makes at most four calls with at most 36 images. A short video is small money, but check the current rates for your region before you start: [Transcribe](https://aws.amazon.com/transcribe/pricing/), [Bedrock](https://aws.amazon.com/bedrock/pricing/).

**Set a budget alert first.** Billing and Cost Management > Budgets > Create budget > a monthly cost budget with a limit you are comfortable with, and your email. It alerts; it does not stop spending.

## Steps

Use region **Asia Pacific (Mumbai), `ap-south-1`** throughout. Select it in the top-right of the console before each step.

### 1. Make sure Claude works in your account

Do this signed in as an administrator, because the first use of a model creates an AWS Marketplace subscription and the app's own policy deliberately cannot do that. Your account needs a valid payment method.

1. Open **Amazon Bedrock > Model catalog** and choose **Claude Haiku 5.5**.
2. If it asks for Anthropic's first-time use-case details, fill them in. (AWS documents this form for models older than Claude Opus 4.7.)
3. Open the model in the **playground** and send it any message. There is no separate "request access" step; the first invocation subscribes you. If you get `AccessDeniedException`, wait 15 minutes and try again.
4. On the model's page, find **Inference profile IDs**. From Mumbai you call Claude through a profile, not the bare model ID:
   - `in.anthropic.claude-haiku-5-5` keeps processing in India (Mumbai and Hyderabad). **Recommended for family recordings.**
   - `global.anthropic.claude-haiku-5-5` can process the request anywhere in the world.

Haiku is the suggested starting point: it accepts images and is cheap to iterate with. To use another Claude model, substitute its model ID and profile ID in step 2.

### 2. Create the bucket and the permissions

1. Open **CloudFormation > Create stack > With new resources**.
2. **Upload a template file** and choose [`infra/aws/virasat-dev.yaml`](../infra/aws/virasat-dev.yaml).
3. Stack name: `virasat-dev`. Parameters:
   - `BucketName`: any globally unique name, e.g. `virasat-dev-yourname-2026`
   - `BedrockModelId`: `anthropic.claude-haiku-5-5`
   - `BedrockInferenceProfileId`: `in.anthropic.claude-haiku-5-5`
4. Tick the acknowledgement that the template creates IAM resources, and submit.
5. When it says `CREATE_COMPLETE`, open the **Outputs** tab. You will need both values.

This creates one private, encrypted bucket and one IAM policy. It creates no users or keys.

### 3. Give the backend credentials

1. **IAM > Users > Create user**, name `virasat-dev`, no console access.
2. **Attach policies directly** and pick the policy from the stack's `PolicyArn` output. Attach nothing else.
3. Open the user > **Security credentials > Create access key > Command Line Interface**.
4. Put the key in an AWS profile on your machine. With the [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) installed:

   ```powershell
   aws configure --profile virasat
   # paste the access key and secret when asked; region: ap-south-1
   ```

Keys belong in the AWS profile, **never in `.env`, the code, or a chat window**. If you already use IAM Identity Center, a profile backed by it is better than an access key.

### 4. Configure the app

Create `.env` in the project root (next to `.env.example`) with the lines from the stack's `EnvFile` output:

```ini
APP_MODE=aws
AWS_PROFILE=virasat
AWS_REGION=ap-south-1
S3_MEDIA_BUCKET=virasat-dev-yourname-2026
BEDROCK_MODEL_ID=in.anthropic.claude-haiku-5-5
```

### 5. Check it before uploading anything

```powershell
cd backend
.venv\Scripts\python -m app.check_aws            # S3 and Transcribe permissions
.venv\Scripts\python -m app.check_aws --model    # plus two tiny Bedrock calls
```

Every line should say `ok`. A `FAIL` line names the service and prints what AWS said.

### 6. Run a real video

Restart the backend, open http://localhost:3000/upload, and use a clip that is:

- **one to two minutes long** (the limit is 5 minutes; change it with `MAX_VIDEO_DURATION_SECONDS`)
- **at least 30 seconds of actual talking**, which is what AWS recommends for language identification
- someone cooking and saying what they do, with the pan and their hands in frame

Videos you uploaded while in demo mode are not sent automatically. Open the job and press **Continue with AI processing** if you want one processed.

## Before you show this to anyone else

With the default `AUTH_BACKEND=local`, sessions are anonymous. **In aws mode, anyone who can open the app can spend money in your account**, up to the daily ceilings listed in `.env.example`. Keep it on localhost. To let other people use it, deploy it with sign-in as described in [DEPLOY.md](DEPLOY.md).

## If something fails

| Message | Likely cause |
|---|---|
| `no usable AWS credentials` | `AWS_PROFILE` doesn't match the profile name from step 3 |
| `denied access to Amazon Bedrock` | Step 1 not finished, or the profile ID in `.env` differs from the one given to the stack |
| `denied access to Amazon Transcribe` / `Amazon S3` | Policy not attached to the user, wrong region, or wrong bucket name |
| `rejected the request. Check the region and BEDROCK_MODEL_ID` | Bare model ID used instead of the `in.` or `global.` profile ID |
| Transcribe job fails mentioning the output bucket | See the note below |

**One unverified detail:** Transcribe is known to write a small `.write_access_check_file.temp` into an output bucket before a job, and the template allows that, but I could not find it in the current AWS docs and it has not been run against a real account. If a job fails on output-bucket access, this statement in the template is the first place to look.

## Turning it off

Set `APP_MODE=demo` and restart. To remove everything from AWS: empty the bucket, delete the `virasat-dev` stack (detach the policy from the user first), then delete the IAM user.
