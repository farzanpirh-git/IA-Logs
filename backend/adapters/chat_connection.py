"""Bounded completions to the deployment-approved origin, with upstream generation metadata."""
from http.client import HTTPConnection, HTTPSConnection, HTTPException
import json
import math
import os
from urllib.parse import urlsplit

from backend.application.chat import Completion
from backend.application.chat_grounding import check_plan, render_plan
from backend.application.settings import ChatEndpoint


def configured_endpoint():
    return ChatEndpoint("deployment-chat", os.environ["CHAT_BASE_URL"].rstrip("/"))


def request_json(path, payload=None, *, root=False, probe=False, timeout=None):
    url = urlsplit(configured_endpoint().base_url)
    if url.scheme not in ("https", "http") or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError("Invalid deployment chat URL")
    base = url.path.rstrip("/")
    if root:
        base = base.removesuffix("/v1")
    headers = {"Content-Type":"application/json"}
    if token := os.environ.get("CHAT_API_TOKEN"):
        headers["Authorization"] = "Bearer " + token
    client = HTTPSConnection if url.scheme == "https" else HTTPConnection
    connection = client(url.hostname, url.port, timeout=timeout if timeout is not None else (15 if probe else 90))
    try:
        connection.request("POST" if payload is not None else "GET", base + path,
                           json.dumps(payload) if payload is not None else None, headers)
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"Chat server returned HTTP {response.status}")
        data = response.read(1048577)
        if len(data) > 1048576:
            raise ValueError("Chat response exceeded size limit")
        return json.loads(data)
    except (HTTPException, OSError, json.JSONDecodeError) as error:
        raise ValueError("Chat server failed to return a valid response") from error
    finally:
        connection.close()


def measure_tokens(messages):
    applied = request_json('/apply-template',dict(messages=messages,add_generation_prompt=True),root=True)
    tokenized = request_json('/tokenize',dict(content=applied['prompt'],add_special=False,parse_special=True),root=True)
    return len(tokenized['tokens'])


def completion_request(messages, *, probe=False):
    model = os.environ.get("CHAT_MODEL_ID")
    if not model:
        raise ValueError("Configure CHAT_MODEL_ID on the API.")
    context = int(os.environ.get('CHAT_CONTEXT_TOKENS','2048'))
    output = 16 if probe else int(os.environ.get('CHAT_MAX_OUTPUT_TOKENS','512'))
    if not 16 <= output <= 1024 or context < output + 128:
        raise ValueError('Invalid chat context/output budget configuration')
    exact = model.startswith('gemma') and not probe
    outbound = list(messages)
    if exact:
        props = request_json('/props',root=True)
        actual = props.get('default_generation_settings',{}).get('n_ctx')
        if isinstance(actual,int) and actual > 0:
            context = min(context,actual)
    def count():
        if exact:
            return measure_tokens(outbound)
        return math.ceil(sum(len(m['content']) for m in outbound)/3) + 12*len(outbound)
    tokens = count()
    while tokens + output + 64 > context and len(outbound) > 2:
        del outbound[1:-1]
        tokens = count()
    if tokens + output + 64 > context:
        raise ValueError('Chat instructions and selected evidence exceed the model context budget. Shorten the instructions or question.')
    return dict(model=model,messages=outbound,max_tokens=output,temperature=0), context, tokens


def complete(messages, *, probe=False):
    try:
        body, context, tokens = completion_request(messages,probe=probe)
        plan = check_plan(body['messages']) if not probe else None
        if plan:
            body['response_format'] = dict(type='json_schema',json_schema=dict(name='grounded_checks',strict=True,schema=plan['schema']))
        raw = request_json('/chat/completions',body,probe=probe)
        choice = raw['choices'][0]
        reply = choice['message']['content']
        if not isinstance(reply,str) or not reply.strip():
            raise ValueError('Chat server returned an empty completion')
        usage = raw.get('usage')
        usage = ({key:usage.get(field) for key,field in (
            ('promptTokens','prompt_tokens'),('completionTokens','completion_tokens'),('totalTokens','total_tokens'))}
            if isinstance(usage,dict) else None)
        finish = choice.get('finish_reason')
        generation = dict(finishReason=finish,usage=usage,requestedMaxTokens=body['max_tokens'],
                          contextTokens=context,inputTokens=tokens,truncated=finish=='length')
        if plan:
            generation.update(responseFormat='grounded-check-plan',rawContent=reply)
            reply = render_plan(plan,reply,generation['truncated'])
        return Completion(reply,generation)
    except (KeyError,IndexError,TypeError) as error:
        raise ValueError('Chat server failed to return a completion') from error


def test_connection(endpoint):
    if endpoint != configured_endpoint():
        return dict(status="unreachable", message="Chat endpoint is no longer approved.")
    try:
        complete([{"role":"user","content":"Reply with OK."}],probe=True)
        return dict(status="reachable")
    except ValueError as error:
        return dict(status="unreachable", message=str(error))
