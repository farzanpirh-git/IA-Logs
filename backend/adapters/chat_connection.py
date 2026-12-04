"""Bounded completion requests to the deployment-configured origin."""
from http.client import HTTPConnection, HTTPSConnection, HTTPException
import json
import os
from urllib.parse import urlsplit

from backend.application.settings import ChatEndpoint


def configured_endpoint():
    return ChatEndpoint("deployment-chat", os.environ["CHAT_BASE_URL"].rstrip("/"))


def complete(messages, *, probe=False):
    endpoint = configured_endpoint()
    url = urlsplit(endpoint.base_url)
    model = os.environ.get("CHAT_MODEL_ID")
    if not model:
        raise ValueError("Configure CHAT_MODEL_ID on the API.")
    if url.scheme not in ("https", "http") or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError("Invalid deployment chat URL")
    client = HTTPSConnection if url.scheme == "https" else HTTPConnection
    headers = {"Content-Type": "application/json"}
    if token := os.environ.get("CHAT_API_TOKEN"):
        headers["Authorization"] = "Bearer " + token
    body = json.dumps(dict(model=model, messages=messages, max_tokens=16 if probe else 256, temperature=0))
    connection = client(url.hostname, url.port, timeout=15 if probe else 90)
    try:
        connection.request("POST", url.path.rstrip("/") + "/chat/completions", body, headers)
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"Chat server returned HTTP {response.status}")
        data = response.read(65537)
        if len(data) > 65536:
            raise ValueError("Chat response exceeded size limit")
        reply = json.loads(data)["choices"][0]["message"]["content"]
        if not isinstance(reply, str) or not reply.strip():
            raise ValueError("Chat server returned an empty completion")
        return reply.strip()
    except (HTTPException, OSError, KeyError, IndexError, TypeError) as error:
        raise ValueError("Chat server failed to return a completion") from error
    finally:
        connection.close()


def test_connection(endpoint):
    if endpoint != configured_endpoint():
        return dict(status="unreachable", message="Chat endpoint is no longer approved.")
    try:
        complete([{"role": "user", "content": "Reply with OK."}], probe=True)
        return dict(status="reachable")
    except ValueError as error:
        return dict(status="unreachable", message=str(error))
