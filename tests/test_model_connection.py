import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx2
import pytest
from pydantic import BaseModel

from helpdesk import model_connection
from helpdesk.chat.models import create_chat_model
from helpdesk.model_connection import ATTEMPTS, retry_connection
from helpdesk.policy_search.embeddings import create_policy_embedder
from helpdesk.voice.speech_models import create_speech_models


class Verdict(BaseModel):
    label: str


class UnreliableProvider(ThreadingHTTPServer):
    """Stands in for Gemini: drops the first connections, then answers."""

    drops_left = 0
    received = 0


class DropThenAnswer(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.server.received += 1
        self.close_connection = True
        if self.server.drops_left:
            self.server.drops_left -= 1
            return
        part = {"text": '{"label": "allowed"}'}
        body = json.dumps(
            {
                "candidates": [{"content": {"role": "model", "parts": [part]}}],
                "embedding": {"values": [0.5]},
                "embeddings": [{"values": [0.5]}],
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *arguments):
        pass


@pytest.fixture
def provider(monkeypatch):
    server = UnreliableProvider(("127.0.0.1", 0), DropThenAnswer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("GEMINI_API_KEY", "not-a-real-key")
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setattr(model_connection, "FIRST_WAIT_SECONDS", 0)
    yield server
    server.shutdown()
    server.server_close()


def transcribe():
    models = create_speech_models("google_genai:a", "google_genai:b", "Kore", timeout_seconds=10)
    return asyncio.run(models.transcribe(b"recording", "audio/webm"))


def reply():
    model = create_chat_model("google_genai:gemini-3.5-flash-lite", timeout_seconds=10)
    return asyncio.run(model.reply_or_call_tools([("human", "Hello")], tools=[])).text


def check_message():
    model = create_chat_model("google_genai:gemini-3.5-flash-lite", timeout_seconds=10)
    return asyncio.run(model.ask_for(Verdict, [("human", "Hello")])).label


def embed_question():
    return create_policy_embedder("google_genai:gemini-embedding-2").embed_question("Hello")


def embed_sections():
    return create_policy_embedder("google_genai:gemini-embedding-2").embed_formatted_sections(["A"])


@pytest.mark.parametrize(
    "call_model", [transcribe, reply, check_message, embed_question, embed_sections]
)
def test_a_dropped_connection_is_tried_again(provider, call_model):
    provider.drops_left = 2

    assert call_model()
    assert provider.received == 3


@pytest.mark.parametrize("call_model", [transcribe, reply, embed_question])
def test_it_gives_up_when_every_connection_is_dropped(provider, call_model):
    provider.drops_left = 100

    with pytest.raises(Exception):
        call_model()

    assert provider.received == ATTEMPTS


def test_speech_is_tried_again(provider):
    # The stand-in answers without audio, which must not be asked for again.
    provider.drops_left = 1
    models = create_speech_models("google_genai:a", "google_genai:b", "Kore", timeout_seconds=10)

    with pytest.raises(ValueError, match="no audio"):
        asyncio.run(models.speak("Hello"))

    assert provider.received == 2


@pytest.mark.parametrize(
    ("error", "expected_attempts"),
    [(httpx2.ConnectError("no network"), ATTEMPTS), (ValueError("bad request"), 1)],
)
def test_only_connection_errors_are_tried_again(monkeypatch, error, expected_attempts):
    monkeypatch.setattr(model_connection, "FIRST_WAIT_SECONDS", 0)
    attempts = []

    async def fail():
        attempts.append(1)
        raise error

    with pytest.raises(type(error)):
        asyncio.run(retry_connection(fail))

    assert len(attempts) == expected_attempts
