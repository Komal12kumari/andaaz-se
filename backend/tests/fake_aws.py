"""A local stand-in for the AWS endpoints the app talks to. For tests only.

It speaks enough of the S3, Transcribe, Bedrock Runtime (Converse) and Cognito wire protocols for the real boto3
clients and the real Strands agent to run against it. The "transcript" and "model output" are canned, so
this verifies our code and its use of the SDKs. It says nothing about AWS itself or about model quality.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit


CODE = "123456"


def word(text: str, start: float, end: float) -> dict:
    return {"type": "pronunciation", "start_time": str(start), "end_time": str(end),
            "alternatives": [{"content": text}]}


def punctuation(text: str) -> dict:
    return {"type": "punctuation", "alternatives": [{"content": text}]}


TRANSCRIPT = {"results": {"items": [
    word("दो", 1.0, 1.3), word("चम्मच", 1.35, 1.8), word("घी", 1.85, 2.1), word("डालो", 2.15, 2.6), punctuation("।"),
    word("अब", 5.0, 5.3), word("इतनी", 5.35, 5.8), word("चीनी", 5.85, 6.3), word("डालो", 6.35, 6.9), punctuation("।"),
]}}

OBSERVATIONS = {"observations": [
    {"utterance_id": "u001", "visible": "A red screen fills the frame."},
    {"utterance_id": "u002", "visible": "A blue screen fills the frame."},
]}

DRAFT = {
    "is_cooking": True,
    "summary": "Ghee and sugar, added in that order.",
    "title_hi": None,
    "ingredients": [
        {"name": "Ghee", "name_hi": "घी", "utterance_ids": ["u001"], "quantity_source": "spoken", "quantity_quote": "दो चम्मच"},
        # The model made this amount up. It must not survive validation.
        {"name": "Sugar", "name_hi": "चीनी", "utterance_ids": ["u002"], "quantity_source": "spoken", "quantity_quote": "100 grams"},
    ],
    "steps": [
        {"instruction": "Add two spoons of ghee.", "utterance_ids": ["u001"],
         "hinglish": "Do chammach ghee daalo.", "english": "Add two spoons of ghee."},
        {"instruction": "Add the sugar.", "utterance_ids": ["u002"],
         "hinglish": "Ab itni cheeni daalo.", "english": "Now add this much sugar.",
         "timer_quote": "ten minutes", "timer_minutes": 10},
    ],
}


WORDS_READINGS = {"readings": [{
    "moment_id": "m01", "ingredient": "Sugar", "translation_en": "Now add this much sugar.",
    "understanding": "Sugar is added. \"Itni\" points at an amount, but the words don't say which.",
}]}

VISUAL_READINGS = {"readings": [{
    "moment_id": "m01", "ingredient": "Sugar",
    "seen": ["One heaped scoop is held over the pan.", "The scoop is a small steel spoon."],
    "frames_used": [1, 2],
    "answer": "One heaped scoop from a small steel spoon",
    # The model slipped an amount into its explanation. It must not survive validation.
    "understanding": "\"Itni\" refers to the scoop in hand. That is probably 100 grams.",
    "question": "Is the steel spoon the one your family always uses for sugar?",
    "confidence": "medium",
}]}


ANSWER = {
    "answered": True,
    # The amount and time at the end were never said. They must not reach the person asking.
    "answer": "Add the ghee first, two spoons of it. Then fry it for 7 minutes with 40 grams of sugar.",
    "step_orders": [1, 99],
}

COMPARISON = {
    "verdict": "looks_different",
    "similar": ["Both are in the same kind of light."],
    "different": ["The video frame is blue and your pan is paler."],
    "suggestion": "Give it a little longer and compare the colour again. It is safe to eat now.",
}


class FakeAws:
    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.jobs: dict[str, dict] = {}
        self.calls: list[str] = []
        self.converse_requests: list[dict] = []
        self.transcript = TRANSCRIPT
        # A tiny user pool. Every emailed code is CODE.
        self.users: dict[str, dict] = {}
        self.tool_outputs = {
            "Observations": OBSERVATIONS, "DraftRecipe": DRAFT,
            "WordsReadings": WORDS_READINGS, "VisualReadings": VISUAL_READINGS,
            "RecipeAnswer": ANSWER, "PanComparison": COMPARISON,
        }
        # Set to an AWS error code to make the next Bedrock call fail with it.
        self.bedrock_error: str | None = None
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def _body(self) -> bytes:
                if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
                    out = b""
                    while size := int(self.rfile.readline().split(b";")[0], 16):
                        out += self.rfile.read(size)
                        self.rfile.readline()
                    while self.rfile.readline() not in (b"\r\n", b""):
                        pass
                else:
                    out = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if "aws-chunked" in self.headers.get("Content-Encoding", ""):
                    decoded, rest = b"", out
                    while rest:
                        header, _, rest = rest.partition(b"\r\n")
                        size = int(header.split(b";")[0], 16)
                        if not size:
                            break
                        decoded, rest = decoded + rest[:size], rest[size + 2:]
                    out = decoded
                return out

            def _send(self, status: int, body: bytes = b"", content_type: str = "application/json", headers=None):
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)

            def do_PUT(self):
                key = unquote(urlsplit(self.path).path).lstrip("/")
                fake.calls.append("s3:PutObject")
                fake.objects[key] = self._body()
                self._send(200, content_type="application/xml")

            def do_GET(self):
                key = unquote(urlsplit(self.path).path).lstrip("/")
                fake.calls.append("s3:GetObject")
                if key in fake.objects:
                    self._send(200, fake.objects[key], "application/octet-stream")
                else:
                    self._send(404, b"<Error><Code>NoSuchKey</Code></Error>", "application/xml")

            def do_DELETE(self):
                fake.calls.append("s3:DeleteObject")
                fake.objects.pop(unquote(urlsplit(self.path).path).lstrip("/"), None)
                self.send_response(204)
                self.end_headers()

            def do_POST(self):
                body = json.loads(self._body() or b"{}")
                target = self.headers.get("X-Amz-Target", "")
                if target.startswith("Transcribe."):
                    self._transcribe(target.split(".", 1)[1], body)
                elif target.startswith("AWSCognitoIdentityProviderService."):
                    self._cognito(target.split(".", 1)[1], body)
                elif self.path.endswith("/converse"):
                    self._converse(body)
                else:
                    self._send(404)

            def _cognito(self, action: str, body: dict):
                fake.calls.append(f"cognito:{action}")

                def fail(code: str):
                    self._aws_json(400, {"__type": code, "message": code})

                name = body.get("Username") or body.get("AuthParameters", {}).get("USERNAME")
                user = fake.users.get(name)
                if action == "SignUp":
                    if user:
                        return fail("UsernameExistsException")
                    if len(body["Password"]) < 8:
                        return fail("InvalidPasswordException")
                    fake.users[name] = {"password": body["Password"], "confirmed": False, "sub": f"sub-{len(fake.users) + 1}"}
                    return self._aws_json(200, {"UserConfirmed": False, "UserSub": fake.users[name]["sub"]})
                if action == "ConfirmSignUp":
                    if not user or body["ConfirmationCode"] != CODE:
                        return fail("CodeMismatchException")
                    user["confirmed"] = True
                    return self._aws_json(200, {})
                if action == "InitiateAuth":
                    if not user or user["password"] != body["AuthParameters"]["PASSWORD"]:
                        return fail("NotAuthorizedException")
                    if not user["confirmed"]:
                        return fail("UserNotConfirmedException")
                    return self._aws_json(200, {"AuthenticationResult": {"AccessToken": f"access:{name}"}})
                if action == "GetUser":
                    name = body["AccessToken"].removeprefix("access:")
                    return self._aws_json(200, {"Username": name, "UserAttributes": [
                        {"Name": "sub", "Value": fake.users[name]["sub"]}, {"Name": "email", "Value": name},
                    ]})
                if action == "ForgotPassword":
                    return self._aws_json(200, {}) if user else fail("UserNotFoundException")
                if action == "ConfirmForgotPassword":
                    if not user or body["ConfirmationCode"] != CODE:
                        return fail("CodeMismatchException")
                    if len(body["Password"]) < 8:
                        return fail("InvalidPasswordException")
                    user["password"] = body["Password"]
                    return self._aws_json(200, {})
                self._send(404)

            def _aws_json(self, status: int, payload: dict):
                self._send(status, json.dumps(payload).encode(), "application/x-amz-json-1.1")

            def _transcribe(self, action: str, body: dict):
                fake.calls.append(f"transcribe:{action}")
                name = body["TranscriptionJobName"]
                if action == "GetTranscriptionJob":
                    if name not in fake.jobs:
                        return self._aws_json(400, {"__type": "BadRequestException",
                                                    "Message": "The requested job couldn't be found."})
                elif action == "StartTranscriptionJob":
                    fake.jobs[name] = body
                    bucket = body["OutputBucketName"]
                    fake.objects[f"{bucket}/{body['OutputKey']}"] = json.dumps(fake.transcript).encode()
                elif action == "DeleteTranscriptionJob":
                    fake.jobs.pop(name, None)
                    return self._aws_json(200, {})
                self._aws_json(200, {"TranscriptionJob": {"TranscriptionJobName": name, "TranscriptionJobStatus": "COMPLETED"}})

            def _converse(self, body: dict):
                fake.calls.append("bedrock:Converse")
                fake.converse_requests.append(body)
                if fake.bedrock_error:
                    code, fake.bedrock_error = fake.bedrock_error, None
                    return self._send(403, json.dumps({"message": "denied for arn:aws:iam::123456789012:user/x"}).encode(),
                                      headers={"x-amzn-ErrorType": code})
                tools = body.get("toolConfig", {}).get("tools", [])
                name = next(t["toolSpec"]["name"] for t in tools if t["toolSpec"]["name"] in fake.tool_outputs)
                reply = {
                    "output": {"message": {"role": "assistant", "content": [{"toolUse": {
                        "toolUseId": f"call-{len(fake.calls)}", "name": name, "input": fake.tool_outputs[name],
                    }}]}},
                    "stopReason": "tool_use",
                    "usage": {"inputTokens": 1, "outputTokens": 1, "totalTokens": 2},
                    "metrics": {"latencyMs": 1},
                }
                self._send(200, json.dumps(reply).encode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def env(self) -> dict[str, str]:
        """Environment that points every AWS SDK call here and keeps real credentials out of reach."""
        return {
            "AWS_ENDPOINT_URL": self.url,
            "AWS_ACCESS_KEY_ID": "fake",
            "AWS_SECRET_ACCESS_KEY": "fake",
            "AWS_CONFIG_FILE": "does-not-exist",
            "AWS_SHARED_CREDENTIALS_FILE": "does-not-exist",
            "AWS_EC2_METADATA_DISABLED": "true",
        }

    def start(self) -> "FakeAws":
        self.thread.start()
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
