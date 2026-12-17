# Deploying Virasat AI

How to put the app on the internet, in your own AWS account, for your family to use.

**Nothing here has been run against a real AWS account.** The containers have been built and run locally, the template passes `cfn-lint`, and the DynamoDB, S3 and Cognito code is tested against local stand-ins. Expect to fix a small thing or two the first time.

**Step 2 is the first step that costs money.** Everything before it is free.

## What you get

```
browser ──HTTPS──▶ EC2 t3.small ── Caddy ──┬── /api/*  FastAPI ──▶ DynamoDB   recipes, jobs
   │                                       └── /*      Next.js  ├─▶ Cognito    sign-in
   │                                                            ├─▶ Transcribe speech to text
   └──── presigned upload and playback ──▶ private S3 bucket    └─▶ Bedrock    frames to recipe
```

One small server runs three containers. Videos go from the browser straight to a private bucket through links that expire in ten minutes. There is no load balancer, NAT gateway or managed database, which are the things that usually make a small AWS bill large.

## What it costs

Approximate, for Mumbai (`ap-south-1`). Check the [AWS Pricing Calculator](https://calculator.aws/) before you start.

| | Running all month | Instance stopped |
|---|---|---|
| EC2 t3.small | about $16 | $0 |
| Public IPv4 address | about $4 | about $4 |
| 30 GB disk | about $3 | about $3 |
| DynamoDB, S3, Cognito at family scale | under $2 | under $1 |
| **Fixed total** | **about $25** | **about $8** |

On top of that, you pay per use for Transcribe (per minute of audio) and Bedrock (per token; images are tokens). The app caps how often it will call them:

| Per UTC day | One person | Everyone together | Setting |
|---|---|---|---|
| Videos processed or retried | 10 | 40 | `AI_DAILY_VIDEOS`, `AI_DAILY_VIDEOS_TOTAL` |
| Questions to the assistant | 60 | 400 | `AI_DAILY_QUESTIONS`, `AI_DAILY_QUESTIONS_TOTAL` |
| Photos compared | 20 | 100 | `AI_DAILY_PHOTOS`, `AI_DAILY_PHOTOS_TOTAL` |
| Videos uploaded to S3 (up to 500 MB each) | 30 | 120 | `AI_DAILY_UPLOADS`, `AI_DAILY_UPLOADS_TOTAL` |

For a hackathon demo, set them much lower. The template also creates a budget that emails you at 50% of `MonthlyBudgetUsd` and when the forecast passes 100%. **A budget sends an email. It does not stop spending.**

## 0. Try the production containers on your laptop (free)

This runs exactly what the server will run, in demo mode, with no AWS. You need Docker Desktop.

```powershell
copy deploy\env.example deploy\.env
docker compose -f deploy/compose.yml --env-file deploy/.env up -d --build
# open http://localhost:8080
docker compose -f deploy/compose.yml --env-file deploy/.env down
```

## 1. Before you create anything (free)

1. Do **step 1 of [AWS_SETUP.md](AWS_SETUP.md#1-make-sure-claude-works-in-your-account)** so Claude Haiku works in your account, and note the inference profile ID.
2. Install the [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) and sign in as an administrator.
3. Note your default VPC ID and one of its public subnet IDs: **VPC > Your VPCs** and **VPC > Subnets** in the console, region Mumbai.
4. Pick a globally unique bucket name, such as `virasat-media-yourname-2026`.
5. Look up the current Amazon Linux image ID, and keep it:

   ```powershell
   aws ssm get-parameter --region ap-south-1 --query Parameter.Value --output text `
     --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64
   ```

6. Decide on an address. With your own domain, pass it as `SiteDomain`. Without one, leave that out and you get a free name like `13-233-10-20.sslip.io`, with a real HTTPS certificate.
7. **Decide whether Amazon may use your family's audio to improve its services.** AWS's service terms allow Transcribe (and some other AI services) to retain and use content for service improvement unless the account opts out, and deleting the files afterwards is not an opt-out. To opt out, apply an [AI services opt-out policy](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_ai-opt-out.html) to the account before the first real upload.

## 2. Create the AWS resources (paid from here on)

From the project folder. Replace the values in capitals.

```powershell
aws cloudformation deploy `
  --region ap-south-1 `
  --stack-name virasat `
  --template-file infra/aws/virasat-prod.yaml `
  --capabilities CAPABILITY_IAM `
  --parameter-overrides `
    BucketName=YOUR-BUCKET-NAME `
    AlertEmail=YOUR-EMAIL `
    AmiId=ami-XXXXXXXX `
    VpcId=vpc-XXXXXXXX `
    SubnetId=subnet-XXXXXXXX
```

It takes about five minutes. Then read the outputs:

```powershell
aws cloudformation describe-stacks --region ap-south-1 --stack-name virasat `
  --query "Stacks[0].Outputs" --output table
```

If you update the stack later, keep the same `AmiId`. **Changing it replaces the server and erases its disk.** Videos and recipes are safe in S3 and DynamoDB, but you would have to repeat steps 3 and 4.

Keep the outputs: you need `InstanceId`, `UserPoolId` and the text of `EnvFile`. If you used your own domain, point its A record at `PublicIp` now.

Sign-up is closed by default: only people you add in step 5 can get in. Leave it that way unless you want strangers creating accounts that spend your Bedrock quota.

## 3. Copy the code to the server

On your laptop, from the project folder:

```powershell
tar -czf $env:TEMP\virasat.tar.gz `
  --exclude node_modules --exclude .venv --exclude .next --exclude ".data*" `
  --exclude .env --exclude ".env.local" --exclude test-results --exclude playwright-report --exclude __pycache__ `
  backend frontend deploy sample-data

aws s3 cp $env:TEMP\virasat.tar.gz s3://YOUR-BUCKET-NAME/deploy/virasat.tar.gz --region ap-south-1
```

## 4. Start the app

Open a shell on the server from the console: **EC2 > Instances > your instance > Connect > Session Manager > Connect**. There is no SSH port and no key pair.

```bash
sudo -i
cloud-init status --wait          # first boot installs Docker; wait for "done"
cd /opt/virasat
aws s3 cp s3://YOUR-BUCKET-NAME/deploy/virasat.tar.gz .
tar -xzf virasat.tar.gz
nano deploy/.env                  # paste the EnvFile output, save with Ctrl+O, Enter, Ctrl+X
docker compose -f deploy/compose.yml --env-file deploy/.env up -d --build
```

The first build takes around ten minutes on a t3.small. Then check:

```bash
docker compose -f deploy/compose.yml --env-file deploy/.env ps
docker compose -f deploy/compose.yml --env-file deploy/.env exec backend python -m app.check_aws --model
```

All three containers should be up, and every line of the second command should say `ok`.

## 5. Add the people who may sign in

On your laptop. Use the `UserPoolId` output. The password needs 10 characters with upper case, lower case and a number.

```powershell
$pool = "ap-south-1_XXXXXXXXX"
$email = "someone@example.com"

aws cognito-idp admin-create-user --region ap-south-1 --user-pool-id $pool --username $email `
  --user-attributes Name=email,Value=$email Name=email_verified,Value=true --message-action SUPPRESS

aws cognito-idp admin-set-user-password --region ap-south-1 --user-pool-id $pool --username $email `
  --password "ChooseSomething123" --permanent
```

Tell them the password privately. They can change it themselves with **Forgot password?**, which emails them a code.

## 6. Check it as a user

1. Open `https://YOUR-ADDRESS`. It should ask you to sign in.
2. Upload a one-minute cooking video. This exercises S3 and its CORS rule, FFmpeg, Transcribe and Bedrock in one go.
3. Open the recipe, play the video, ask the assistant a question, and compare a photo in cooking mode.
4. Delete the recipe, then delete it permanently from the vault. In the S3 console, `uploads/` and `work/` should be empty again.
5. Sign out, and confirm the cookbook is closed.

## Day to day

| To do this | Do this |
|---|---|
| Read the logs | `docker compose -f deploy/compose.yml --env-file deploy/.env logs -f backend` |
| Ship new code | Repeat step 3, then step 4 without the `nano` line |
| Change a limit | Edit `deploy/.env` on the server, then run the `up -d` command again |
| Stop paying for the server between demos | Stop the instance in the EC2 console. Start it again and the app comes back by itself, at the same address |
| Remove someone | `aws cognito-idp admin-disable-user`. A session they already have lasts up to 12 hours; to end it immediately, also change `SESSION_SECRET` in `deploy/.env` and restart, which signs everyone out |
| Switch AI off in a hurry | Set `APP_MODE=demo` in `deploy/.env` and run the `up -d` command again |

## If something fails

| Symptom | Look at |
|---|---|
| Stack fails on `Server` | The subnet must belong to the VPC and be a public one, in an availability zone that offers t3.small |
| Browser certificate error | DNS doesn't point at `PublicIp` yet, or port 80 is blocked. `docker compose ... logs caddy` says which |
| Upload fails at 0% | The bucket's CORS origin must equal the address in the browser bar exactly. If you changed `SiteDomain`, run step 2 again |
| Backend restarts in a loop | `logs backend`. A missing setting is named in the first error |
| Job fails at "listen" or "observe" | Run the `check_aws --model` command from step 4 |

## Taking it down

```powershell
aws cloudformation delete-stack --region ap-south-1 --stack-name virasat
```

This removes the server, its disk and the IP address, which is nearly all of the cost. **It deliberately keeps the videos, the recipes and the accounts.** To remove those too, in the console: empty and delete the S3 bucket; turn off deletion protection on the DynamoDB table and delete it; turn off deletion protection on the Cognito user pool and delete it.

## Limits of this setup

- **One server.** The job worker assumes it is the only backend process. Don't run a second instance or scale the backend container.
- **If the server is down, the app is down.** Videos, recipes and accounts live in S3, DynamoDB and Cognito and survive losing it.
- **No database backups are configured.** Turn on point-in-time recovery for the DynamoDB table if the recipes matter to you. It costs extra, and deleted recipes remain in the backup window.
- **A video left open for a long time may stop playing** before its link's stated hour is up, because links signed with a server role expire when the role's credentials rotate. Reloading the page fixes it. Not observed yet; it can't be reproduced without real AWS.
- **There is no "delete my account" button.** Each recipe can be permanently deleted in the app; removing a person entirely is a manual job in Cognito and DynamoDB.
- **Sign-in emails come from Cognito's built-in sender**, which is limited to about 50 a day. Fine for a family, not for a launch.
