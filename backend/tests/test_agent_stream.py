import asyncio
import json

import httpx
import pytest

from backend.civitas.agent_stream import AgentStreams
from backend.civitas.providers import ProviderError, _read_agent_stream


def test_answer_stream_decodes_partial_json_and_retains_final_usage():
    parts = ['{"answer":"A', 'BC', '\\n', 'D"}']
    frames = [{"message": {"content": part, "thinking": "private"}} for part in parts]
    frames.append({"done": True, "eval_count": 7, "prompt_eval_count": 91})
    response = httpx.Response(200, text="\n".join(map(json.dumps, frames)))
    answers = []
    final = _read_agent_stream(response, answers.append)
    assert answers[0] == "A"
    assert answers[-1] == "ABC\nD"
    assert final["message"]["content"] == "".join(parts)
    assert final["eval_count"] == 7
    assert final["prompt_eval_count"] == 91


def test_incomplete_stream_cannot_be_submitted():
    with pytest.raises(ProviderError, match="disconnected"):
        _read_agent_stream(httpx.Response(200, text='{"message":{"content":"{}"}}'), lambda _: None)


@pytest.mark.asyncio
async def test_stream_reconnects_to_current_assignment_only():
    streams = AgentStreams()
    with streams.worker("other", "b", "bob") as unrelated, streams.worker("mission", "a", "alice") as send:
        unrelated("other mission")
        send("one")
        client = streams.subscribe("mission")
        assert (await anext(client)).startswith(": connected")
        assert json.loads((await anext(client))[6:])["text"] == "one"
        await asyncio.to_thread(send, "one two")
        assert json.loads((await asyncio.wait_for(anext(client), 1))[6:])["text"] == "one two"
    assert json.loads((await asyncio.wait_for(anext(client), 1))[6:])["done"]
    await client.aclose()
