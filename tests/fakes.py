"""Test doubles shared by the tests: a Retriever and an LLM client that never call out."""

import re
from collections.abc import Iterable
from typing import Any

from anthropic.types import Message, TextBlock, ThinkingBlock, ToolUseBlock, Usage

from nimbo.faq import DEFAULT_RESULTS_LIMIT, FaqSection

_WORD = re.compile(r"\w+")


class FakeRetriever:
    """A minimal Retriever over fixed (source, title, text) sections.

    The score of a section is how many distinct words of the query appear in
    its title or text, compared exactly (only lowercased). No accents removal,
    no stopwords, no suffixes: just enough to honor the Retriever contract.
    """

    def __init__(self, sections: list[tuple[str, str, str]]) -> None:
        self._sections = sections

    def search(self, query: str, limit: int = DEFAULT_RESULTS_LIMIT) -> list[FaqSection]:
        if limit < 1:
            raise ValueError(f"limit must be at least 1, got {limit}")
        query_words = _words(query)
        results = [
            FaqSection(source, title, text, score)
            for source, title, text in self._sections
            if (score := len(query_words & _words(f"{title} {text}"))) > 0
        ]
        results.sort(key=lambda result: result.score, reverse=True)
        return results[:limit]


def _words(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


# --- LLM client ---


class FakeLLM:
    """Stands in for anthropic.Anthropic in tests: scripted replies, no network.

    `messages.create(**kwargs)` returns the next item of the script, or raises
    it if it is an exception. Every call is kept in `requests`, with a copy of
    the messages list as it was at that moment (the agent keeps appending to
    the same list afterwards). Running past the end of the script fails the
    test, so a test always says how many calls it expects.
    """

    def __init__(self, script: Iterable[Message | BaseException]) -> None:
        self._script = list(script)
        self.requests: list[dict[str, Any]] = []
        self.messages = self  # so the agent can call llm.messages.create(...)

    def create(self, **kwargs: Any) -> Message:
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        if not self._script:
            raise AssertionError(f"FakeLLM got call {len(self.requests)} but its script ended")
        item = self._script.pop(0)
        if isinstance(item, BaseException):  # KeyboardInterrupt too
            raise item
        return item


def llm_response(
    *blocks: TextBlock | ToolUseBlock | ThinkingBlock, stop_reason: str = "end_turn"
) -> Message:
    """A real SDK Message, so a change in the SDK's shapes breaks the tests."""
    return Message(
        id="msg_fake",
        type="message",
        role="assistant",
        model="claude-haiku-5-5",
        content=list(blocks),
        stop_reason=stop_reason,
        stop_sequence=None,
        usage=Usage(input_tokens=0, output_tokens=0),
    )


def text_response(text: str, *, thinking: bool = False) -> Message:
    """A final answer; with thinking=True it starts with a thinking block, as Haiku 5.5 can."""
    blocks: list[TextBlock | ThinkingBlock] = [TextBlock(type="text", text=text)]
    if thinking:
        blocks.insert(0, thinking_block())
    return llm_response(*blocks)


def tool_use_response(*calls: tuple[str, dict[str, Any]], thinking: bool = False) -> Message:
    """A response asking for one or more tools: (name, input) pairs, ids toolu_1, toolu_2..."""
    blocks: list[ToolUseBlock | ThinkingBlock] = [
        ToolUseBlock(type="tool_use", id=f"toolu_{number}", name=name, input=tool_input)
        for number, (name, tool_input) in enumerate(calls, start=1)
    ]
    if thinking:
        blocks.insert(0, thinking_block())
    return llm_response(*blocks, stop_reason="tool_use")


def thinking_block() -> ThinkingBlock:
    # Haiku 5.5 omits the thinking text by default: empty text and a signature.
    return ThinkingBlock(type="thinking", thinking="", signature="sig-fake")
