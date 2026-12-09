"""Tests for the FakeLLM itself: if the fake lies, the agent tests prove nothing."""

import pytest
from fakes import FakeLLM, text_response, thinking_block, tool_use_response


def test_returns_the_script_in_order_and_records_each_request():
    first, second = text_response("uno"), text_response("dos")
    llm = FakeLLM([first, second])

    assert llm.messages.create(model="m", messages=[{"role": "user", "content": "a"}]) is first
    assert llm.messages.create(model="m", messages=[{"role": "user", "content": "b"}]) is second
    assert [request["messages"][0]["content"] for request in llm.requests] == ["a", "b"]
    assert llm.requests[0]["model"] == "m"


def test_keeps_a_copy_of_the_messages_as_they_were():
    llm = FakeLLM([text_response("ok")])
    messages = [{"role": "user", "content": "a"}]

    llm.messages.create(messages=messages)
    messages.append({"role": "assistant", "content": "added later"})

    assert len(llm.requests[0]["messages"]) == 1


def test_raises_a_scripted_exception():
    llm = FakeLLM([RuntimeError("boom")])

    with pytest.raises(RuntimeError, match="boom"):
        llm.messages.create(messages=[])
    assert len(llm.requests) == 1


def test_fails_when_called_past_the_script():
    llm = FakeLLM([])

    with pytest.raises(AssertionError, match="script ended"):
        llm.messages.create(messages=[])


def test_helpers_build_real_sdk_messages():
    answer = text_response("hola", thinking=True)
    tools = tool_use_response(("get_balance", {}), ("search_faq", {"query": "robo"}))

    assert [block.type for block in answer.content] == ["thinking", "text"]
    assert answer.stop_reason == "end_turn"
    assert [block.type for block in tools.content] == ["tool_use", "tool_use"]
    assert [block.id for block in tools.content] == ["toolu_1", "toolu_2"]
    assert tools.stop_reason == "tool_use"
    assert thinking_block().signature == "sig-fake"
