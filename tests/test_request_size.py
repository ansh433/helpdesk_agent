import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from helpdesk.request_size import LimitRequestSize

MAX_MESSAGE_LENGTH = 50
TOO_BIG = b"x" * 1601


@pytest.fixture
def client():
    app = FastAPI()
    app.add_middleware(
        LimitRequestSize,
        max_message_length=MAX_MESSAGE_LENGTH,
        paths_with_own_limit=frozenset({"/voice"}),
    )

    @app.post("/{path}")
    async def count_bytes(path: str, request: Request) -> int:
        return len(await request.body())

    return TestClient(app)


def send_in_pieces(body):
    """Without a content-length header."""
    yield body[:1000]
    yield body[1000:]


@pytest.mark.parametrize("body", [TOO_BIG, send_in_pieces(TOO_BIG)])
def test_a_big_request_is_refused(client, body):
    response = client.post("/chat", content=body)

    assert response.status_code == 413
    assert response.json()["detail"] == "Please keep your message under 50 characters."


def test_the_longest_allowed_message_arrives_whole(client):
    # The client writes each emoji as 12 bytes, the most that a character can take.
    response = client.post("/chat", json={"message": "\N{GRINNING FACE}" * MAX_MESSAGE_LENGTH})

    assert response.status_code == 200
    assert response.json() > MAX_MESSAGE_LENGTH * 4
    assert client.post("/chat", content=send_in_pieces(TOO_BIG[1:])).json() == len(TOO_BIG) - 1


def test_a_recording_has_its_own_limit(client):
    assert client.post("/voice", content=TOO_BIG).json() == len(TOO_BIG)
