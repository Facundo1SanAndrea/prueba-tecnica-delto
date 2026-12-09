"""Tests for the tool calling loop (run_turn), with a fake LLM: no API, no key."""

import json
import logging

import anthropic
import httpx2
import pytest
from fakes import (
    FakeLLM,
    FakeRetriever,
    llm_response,
    text_response,
    thinking_block,
    tool_use_response,
)

from nimbo.agent import (
    EFFORT,
    ERROR_MESSAGE,
    MAX_TOKENS,
    MAX_TOOL_ROUNDS,
    MODEL,
    Assistant,
    run_turn,
)
from nimbo.clients import Client, load_clients
from nimbo.prompt import SYSTEM_PROMPT
from nimbo.session import Session
from nimbo.tickets import connect
from nimbo.tools import UNAVAILABLE_TOOL_ERROR

# A client message that must never show up in a log.
CLIENT_TEXT = "mi tarjeta es [TARJETA OCULTA] y vivo en Calle Falsa 123"


@pytest.fixture(scope="module")
def clients() -> list[Client]:
    return load_clients()


@pytest.fixture
def lucia_session(clients) -> Session:
    return Session(client=next(c for c in clients if c.id == "c-001"))


def _assistant(llm: FakeLLM, clients: list[Client]) -> Assistant:
    retriever = FakeRetriever([("tarjetas.md", "Tarjetas > Pérdida o robo", "Bloqueala.")])
    return Assistant(llm=llm, retriever=retriever, clients=clients, db=connect(":memory:"))


def _tool_names(request) -> list[str]:
    return [tool["name"] for tool in request["tools"]]


def _api_error() -> anthropic.APIError:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx2.Response(500, request=request, headers={"request-id": "req_fake"})
    # The error message quotes the client's text, as an API error body could.
    return anthropic.InternalServerError(f"failed on: {CLIENT_TEXT}", response=response, body=None)


# --- A plain answer and the request it sends ---


def test_direct_answer_is_returned_with_one_request(clients):
    llm = FakeLLM([text_response("Hola, ¿en qué te ayudo?")])

    assert run_turn(_assistant(llm, clients), Session(), "hola") == "Hola, ¿en qué te ayudo?"
    assert len(llm.requests) == 1


def test_request_parameters(clients):
    llm = FakeLLM([text_response("ok")])

    run_turn(_assistant(llm, clients), Session(), "hola")

    request = llm.requests[0]
    assert request["model"] == MODEL == "claude-haiku-5-5"
    assert request["max_tokens"] == MAX_TOKENS
    assert request["output_config"] == {"effort": EFFORT} == {"effort": "low"}
    assert request["system"] == SYSTEM_PROMPT
    assert request["messages"] == [{"role": "user", "content": "hola"}]
    # Haiku 5.5 rejects a non-default temperature; it is never sent.
    assert "temperature" not in request


def test_system_prompt_is_the_same_with_and_without_a_client(clients, lucia_session):
    llm = FakeLLM([text_response("a"), text_response("b")])
    assistant = _assistant(llm, clients)

    run_turn(assistant, Session(), "hola")
    run_turn(assistant, lucia_session, "hola")

    assert llm.requests[0]["system"] == llm.requests[1]["system"] == SYSTEM_PROMPT


# --- Tools offered according to the session ---


def test_without_a_client_no_account_tools_are_offered(clients):
    llm = FakeLLM([text_response("Identificate con /login.")])

    run_turn(_assistant(llm, clients), Session(), "¿cuál es mi saldo?")

    assert _tool_names(llm.requests[0]) == ["search_faq", "escalate_to_human"]


def test_with_a_client_the_six_tools_are_offered(clients, lucia_session):
    llm = FakeLLM([text_response("ok")])

    run_turn(_assistant(llm, clients), lucia_session, "hola")

    assert _tool_names(llm.requests[0]) == [
        "search_faq",
        "escalate_to_human",
        "get_balance",
        "get_movements",
        "report_unrecognized_movement",
        "get_monthly_summary",
    ]


def test_account_tool_asked_without_a_client_gets_an_error_result(clients):
    llm = FakeLLM([tool_use_response(("get_balance", {})), text_response("Necesito tu /login.")])

    answer = run_turn(_assistant(llm, clients), Session(), "¿cuál es mi saldo?")

    result = llm.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] is True
    assert result["content"] == UNAVAILABLE_TOOL_ERROR.format(name="get_balance")
    assert answer == "Necesito tu /login."


# --- One round of tools ---


def test_tool_result_goes_back_with_the_same_id(clients, lucia_session):
    llm = FakeLLM([tool_use_response(("get_balance", {})), text_response("Tenés $254.300,50.")])

    answer = run_turn(_assistant(llm, clients), lucia_session, "¿cuánta plata tengo?")

    assert answer == "Tenés $254.300,50."
    second = llm.requests[1]["messages"]
    assert [message["role"] for message in second] == ["user", "assistant", "user"]
    (result,) = second[2]["content"]
    assert result["type"] == "tool_result"
    assert result["tool_use_id"] == "toolu_1"
    assert result["is_error"] is False
    assert json.loads(result["content"])["accounts"][0]["balance"] == "$254.300,50"


def test_several_tool_calls_go_back_in_a_single_message(clients, lucia_session):
    llm = FakeLLM(
        [
            tool_use_response(("get_balance", {}), ("get_movements", {"limit": 2})),
            text_response("Listo."),
        ]
    )

    run_turn(_assistant(llm, clients), lucia_session, "saldo y movimientos")

    second = llm.requests[1]["messages"]
    assert len(second) == 3  # user, assistant, ONE user message with both results
    assert [result["tool_use_id"] for result in second[2]["content"]] == ["toolu_1", "toolu_2"]
    assert len(json.loads(second[2]["content"][1]["content"])["movements"]) == 2


def test_tool_input_that_is_not_a_dict_is_treated_as_empty(clients, lucia_session):
    response = tool_use_response(("get_movements", {}))
    response.content[0].input = "limit=3"  # malformed input from the model
    llm = FakeLLM([response, text_response("ok")])

    run_turn(_assistant(llm, clients), lucia_session, "movimientos")

    result = llm.requests[1]["messages"][2]["content"][0]
    assert result["is_error"] is False
    assert len(json.loads(result["content"])["movements"]) == 3  # default limit


# --- Thinking blocks ---


def test_answer_that_starts_with_thinking_gives_the_text(clients):
    llm = FakeLLM([text_response("La respuesta.", thinking=True)])

    assert run_turn(_assistant(llm, clients), Session(), "hola") == "La respuesta."


def test_several_text_blocks_are_joined(clients):
    llm = FakeLLM(
        [
            llm_response(
                thinking_block(), *text_response("Uno.").content, *text_response("Dos.").content
            )
        ]
    )

    assert run_turn(_assistant(llm, clients), Session(), "hola") == "Uno.\n\nDos."


def test_thinking_blocks_go_back_unmodified_within_the_turn(clients, lucia_session):
    first = tool_use_response(("get_balance", {}), thinking=True)
    llm = FakeLLM([first, text_response("ok")])

    run_turn(_assistant(llm, clients), lucia_session, "saldo")

    sent_back = llm.requests[1]["messages"][1]
    assert sent_back["role"] == "assistant"
    # The very same blocks, in the same order: nothing dropped, rebuilt or edited.
    assert sent_back["content"] is first.content
    assert sent_back["content"][0] is first.content[0]
    assert sent_back["content"][0].type == "thinking"
    assert sent_back["content"][0].signature == "sig-fake"


# --- At most MAX_TOOL_ROUNDS rounds ---


def test_five_rounds_of_tools_then_an_answer_is_fine(clients, lucia_session):
    script = [tool_use_response(("get_balance", {})) for _ in range(MAX_TOOL_ROUNDS)]
    llm = FakeLLM([*script, text_response("Al fin.")])

    assert run_turn(_assistant(llm, clients), lucia_session, "saldo") == "Al fin."
    assert MAX_TOOL_ROUNDS == 5
    assert len(llm.requests) == 6


class _CountingRetriever(FakeRetriever):
    """A FakeRetriever that counts its searches, to see which tool calls really ran."""

    def __init__(self) -> None:
        super().__init__([("tarjetas.md", "Tarjetas > Pérdida o robo", "Bloqueala.")])
        self.searches = 0

    def search(self, query, limit=3):
        self.searches += 1
        return super().search(query, limit)


def test_tools_of_the_request_that_is_cut_are_not_run(clients):
    script = [tool_use_response(("search_faq", {"query": "robo"})) for _ in range(6)]
    retriever = _CountingRetriever()
    assistant = Assistant(
        llm=FakeLLM(script), retriever=retriever, clients=clients, db=connect(":memory:")
    )

    assert run_turn(assistant, Session(), "robo") == ERROR_MESSAGE
    assert retriever.searches == 5  # the 6th request asked for a tool, but it never ran


def test_asking_for_tools_forever_stops_after_six_requests(clients, lucia_session, caplog):
    script = [tool_use_response(("get_balance", {})) for _ in range(MAX_TOOL_ROUNDS + 1)]
    llm = FakeLLM(script)

    with caplog.at_level(logging.WARNING, logger="nimbo"):
        answer = run_turn(_assistant(llm, clients), lucia_session, CLIENT_TEXT)

    assert answer == ERROR_MESSAGE
    assert len(llm.requests) == 6  # 5 rounds of tools and the request that is cut
    assert lucia_session.history == []
    assert "after 5 rounds" in caplog.text
    assert CLIENT_TEXT not in caplog.text


# --- Failures: fixed message, history unchanged, log without the client's text ---


def test_error_message_is_friendly_and_not_technical():
    assert ERROR_MESSAGE.startswith("Perdón")
    assert "Probá de nuevo" in ERROR_MESSAGE
    assert "0800-555-6462" in ERROR_MESSAGE  # for what cannot wait (a stolen card)
    for technical in ("error", "API", "status", "exception", "500"):
        assert technical.lower() not in ERROR_MESSAGE.lower()


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal", "pause_turn", "stop_sequence"])
def test_unusable_stop_reasons_give_the_fixed_message(clients, lucia_session, caplog, stop_reason):
    cut = llm_response(*text_response("Tu saldo es").content, stop_reason=stop_reason)
    llm = FakeLLM([cut])

    with caplog.at_level(logging.WARNING, logger="nimbo"):
        answer = run_turn(_assistant(llm, clients), lucia_session, CLIENT_TEXT)

    assert answer == ERROR_MESSAGE
    assert lucia_session.history == []
    assert f"stop_reason={stop_reason}" in caplog.text
    assert CLIENT_TEXT not in caplog.text
    assert "Tu saldo es" not in caplog.text


def test_api_error_gives_the_fixed_message_and_logs_only_technical_data(
    clients, lucia_session, caplog
):
    llm = FakeLLM([_api_error()])

    with caplog.at_level(logging.WARNING, logger="nimbo"):
        answer = run_turn(_assistant(llm, clients), lucia_session, CLIENT_TEXT)

    assert answer == ERROR_MESSAGE
    assert lucia_session.history == []
    assert "InternalServerError" in caplog.text
    assert "status=500" in caplog.text
    assert "request_id=req_fake" in caplog.text
    # str(error) quotes the client's text; it must not reach the log.
    assert CLIENT_TEXT not in caplog.text
    assert "Calle Falsa" not in caplog.text


def test_api_error_after_a_tool_round_does_not_log_the_tool_result(clients, lucia_session, caplog):
    llm = FakeLLM([tool_use_response(("get_balance", {})), _api_error()])

    with caplog.at_level(logging.WARNING, logger="nimbo"):
        answer = run_turn(_assistant(llm, clients), lucia_session, CLIENT_TEXT)

    assert answer == ERROR_MESSAGE
    assert "254.300,50" not in caplog.text
    assert "request 2" in caplog.text


def test_end_turn_without_text_gives_the_fixed_message(clients, lucia_session):
    llm = FakeLLM([llm_response(thinking_block())])

    assert run_turn(_assistant(llm, clients), lucia_session, "hola") == ERROR_MESSAGE
    assert lucia_session.history == []


def test_tool_use_stop_without_tool_calls_gives_the_fixed_message(clients, lucia_session):
    llm = FakeLLM([llm_response(*text_response("raro").content, stop_reason="tool_use")])

    assert run_turn(_assistant(llm, clients), lucia_session, "hola") == ERROR_MESSAGE
    assert len(llm.requests) == 1


# --- History (D2): only text, only turns that ended well ---


def test_a_turn_with_tools_adds_two_text_messages_to_the_history(clients, lucia_session):
    llm = FakeLLM(
        [tool_use_response(("get_balance", {}), thinking=True), text_response("Tenés $254.300,50.")]
    )

    run_turn(_assistant(llm, clients), lucia_session, "¿cuánta plata tengo?")

    assert lucia_session.history == [
        {"role": "user", "content": "¿cuánta plata tengo?"},
        {"role": "assistant", "content": "Tenés $254.300,50."},
    ]


def test_the_next_turn_sends_the_previous_one_first(clients, lucia_session):
    llm = FakeLLM([text_response("Primera."), text_response("Segunda.")])
    assistant = _assistant(llm, clients)

    run_turn(assistant, lucia_session, "uno")
    run_turn(assistant, lucia_session, "dos")

    assert llm.requests[1]["messages"] == [
        {"role": "user", "content": "uno"},
        {"role": "assistant", "content": "Primera."},
        {"role": "user", "content": "dos"},
    ]


def test_a_failed_turn_leaves_the_history_as_it_was(clients, lucia_session):
    llm = FakeLLM([text_response("Primera."), tool_use_response(("get_balance", {})), _api_error()])
    assistant = _assistant(llm, clients)

    run_turn(assistant, lucia_session, "uno")
    before = list(lucia_session.history)
    assert run_turn(assistant, lucia_session, "dos") == ERROR_MESSAGE

    assert lucia_session.history == before
    assert len(before) == 2


def test_history_alternates_user_and_assistant_after_mixed_turns(clients, lucia_session):
    llm = FakeLLM(
        [
            text_response("a"),
            llm_response(*text_response("cortado").content, stop_reason="max_tokens"),
            tool_use_response(("get_balance", {})),
            text_response("c"),
        ]
    )
    assistant = _assistant(llm, clients)

    for text in ("uno", "dos", "tres"):
        run_turn(assistant, lucia_session, text)

    assert [message["role"] for message in lucia_session.history] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert [message["content"] for message in lucia_session.history] == ["uno", "a", "tres", "c"]
