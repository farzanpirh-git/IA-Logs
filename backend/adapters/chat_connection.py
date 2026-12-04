"""Probe only the deployment-configured origin; never use the request URL for I/O."""
from http.client import HTTPConnection, HTTPSConnection, HTTPException
import json
import os
from urllib.parse import urlsplit

from backend.application.settings import ChatEndpoint


def configured_endpoint():
    return ChatEndpoint("deployment-chat", os.environ["CHAT_BASE_URL"].rstrip("/"))


def test_connection(endpoint):
    url = urlsplit(endpoint.base_url)
    model = os.environ.get("CHAT_MODEL_ID")
    if not model:
        return dict(status="unreachable", message="Configure CHAT_MODEL_ID on the API to test this server.")
    if url.scheme not in ("https", "http") or not url.hostname or url.username or url.password or url.query or url.fragment:
        return dict(status="unreachable", message="Check the deployment chat URL.")
    client = HTTPSConnection if url.scheme == "https" else HTTPConnection
    headers = {"Content-Type": "application/json"}
    if token := os.environ.get("CHAT_API_TOKEN"):
        headers["Authorization"] = "Bearer " + token
    body = json.dumps(dict(model=model, messages=[{"role": "user", "content": "Reply with OK."}], max_tokens=16))
    connection = None
    try:
        connection = client(url.hostname, url.port, timeout=5)
        connection.request("POST", url.path.rstrip("/") + "/chat/completions", body, headers)
        response = connection.getresponse()
        if response.status == 200:
            data = response.read(65537)
            if len(data) <= 65536:
                reply = json.loads(data)["choices"][0]["message"]["content"]
                if isinstance(reply, str) and reply.strip():
                    return dict(status="reachable")
    except (HTTPException, OSError, ValueError, KeyError, IndexError, TypeError):
        pass
    finally:
        if connection:
            connection.close()
    return dict(status="unreachable", message="The configured chat server did not return a completion.")
