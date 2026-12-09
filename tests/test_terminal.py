"""Tests for the terminal channel: fake input, fake LLM, no API and no key needed."""

import os
import subprocess
import sys

import pytest
from fakes import FakeLLM, FakeRetriever, text_response

from nimbo.agent import WARNINGS, Assistant, Reply
from nimbo.channels import terminal
from nimbo.clients import load_clients
from nimbo.config import DB_PATH_ENV_VAR
from nimbo.sensitive import SensitiveKind
from nimbo.tickets import connect

CARD = "4111 1111 1111 1111"


@pytest.fixture(autouse=True)
def no_env_file(monkeypatch):
    # A real .env must never leak into a test: the key comes only from monkeypatch.
    monkeypatch.setattr(terminal, "load_env", lambda: None)


@pytest.fixture
def with_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")


def _use_fake_llm(monkeypatch, script) -> FakeLLM:
    """Make main() build its Assistant around a FakeLLM instead of the real client."""
    llm = FakeLLM(script)
    assistant = Assistant(
        llm=llm,
        retriever=FakeRetriever([("a.md", "Título", "Texto.")]),
        clients=load_clients(),
        db=connect(":memory:"),
    )
    monkeypatch.setattr(terminal, "build_assistant", lambda: assistant)
    return llm


def _run_main() -> None:
    """Run main(); anything escaping it (Ctrl+C too) fails the test instead of stopping pytest."""
    try:
        terminal.main()
    except BaseException as error:
        pytest.fail(f"main() let {type(error).__name__} escape: the client would see a traceback")


def _type(monkeypatch, *lines, end: type[BaseException] = EOFError) -> None:
    """Feed these lines to input(), then raise `end` (closed input by default)."""
    pending = list(lines)

    def fake_input(prompt=""):
        if not pending:
            raise end()
        return pending.pop(0)

    monkeypatch.setattr("builtins.input", fake_input)


# --- Startup and the API key ---


@pytest.mark.parametrize("key", [None, "", "   "])
def test_without_a_key_it_exits_with_1_and_says_what_to_do(monkeypatch, capsys, key):
    if key is None:
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    else:
        monkeypatch.setenv("ANTHROPIC_API_KEY", key)
    monkeypatch.setattr(terminal, "build_assistant", lambda: pytest.fail("must not build"))
    monkeypatch.setattr("builtins.input", lambda prompt="": pytest.fail("must not chat"))

    with pytest.raises(SystemExit) as exit_info:
        terminal.main()

    assert exit_info.value.code == 1
    out, err = capsys.readouterr()
    assert err.strip() == terminal.MISSING_KEY
    assert ".env.example" in err and "ANTHROPIC_API_KEY" in err
    assert out == ""  # no welcome: the chat never opened


def test_without_a_key_the_real_entry_point_exits_with_1():
    # The real `nimbo` entry point, in a separate process. The key is set empty on
    # purpose: python-dotenv never overrides a variable that is already set, even
    # if empty, so a .env with a real key on this machine does not change this.
    # PYTHONUTF8: the child writes stderr as UTF-8, so the accents decode the same everywhere.
    env = {**os.environ, "ANTHROPIC_API_KEY": "", "PYTHONUTF8": "1"}
    run = subprocess.run(
        [sys.executable, "-c", "import nimbo; nimbo.main()"],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )

    assert run.returncode == 1
    assert terminal.MISSING_KEY in run.stderr
    assert "Traceback" not in run.stderr
    assert run.stdout == ""


def test_with_a_key_it_shows_the_welcome(monkeypatch, capsys, with_key):
    _use_fake_llm(monkeypatch, [])
    _type(monkeypatch)

    terminal.main()

    out = capsys.readouterr().out
    assert out.startswith(terminal.WELCOME)
    assert "/login +54911…" in terminal.WELCOME
    assert "Ctrl+C" in terminal.WELCOME


def test_the_real_client_has_a_short_timeout_and_two_retries(with_key, monkeypatch, tmp_path):
    # The real build opens the tickets database: never the repo's nimbo.db in a test.
    monkeypatch.setenv(DB_PATH_ENV_VAR, str(tmp_path / "tickets.db"))
    assistant = terminal.build_assistant()

    assert terminal.API_TIMEOUT_SECONDS == 30.0
    assert terminal.API_MAX_RETRIES == 2
    assert assistant.llm.timeout == 30.0
    assert assistant.llm.max_retries == 2
    assert len(assistant.clients) == 3


# --- The chat loop ---


def test_warnings_are_printed_before_the_answer(monkeypatch, capsys, with_key):
    llm = _use_fake_llm(monkeypatch, [text_response("Bloqueala desde la app.")])
    _type(monkeypatch, f"mi tarjeta es {CARD} y mi clave es Nimbo2024")

    terminal.main()

    out = capsys.readouterr().out
    card = out.index(WARNINGS[SensitiveKind.CARD])
    password = out.index(WARNINGS[SensitiveKind.PASSWORD])
    answer = out.index("Bloqueala desde la app.")
    assert card < password < answer
    # The channel does not filter again nor print what was hidden.
    assert CARD not in out and "Nimbo2024" not in out
    assert len(llm.requests) == 1


def test_empty_lines_never_reach_the_core(monkeypatch, capsys, with_key):
    _use_fake_llm(monkeypatch, [])
    calls = []
    monkeypatch.setattr(terminal, "handle_message", lambda *args: calls.append(args))
    _type(monkeypatch, "", "   ", "\t")

    terminal.main()

    assert calls == []


def test_a_command_goes_to_the_core_and_its_reply_is_printed(monkeypatch, capsys, with_key):
    llm = _use_fake_llm(monkeypatch, [])
    _type(monkeypatch, "/login +5491155550001")

    terminal.main()

    assert "Listo, Lucía Ferreyra." in capsys.readouterr().out
    assert llm.requests == []


def test_the_session_lasts_the_whole_chat(monkeypatch, capsys, with_key):
    llm = _use_fake_llm(monkeypatch, [text_response("Hola, Lucía.")])
    _type(monkeypatch, "/login +5491155550001", "hola")

    terminal.main()

    # The second line was answered with Lucía still identified: the account tools are offered.
    assert [tool["name"] for tool in llm.requests[0]["tools"]] == [
        "search_faq",
        "escalate_to_human",
        "get_balance",
        "get_movements",
        "report_unrecognized_movement",
        "get_monthly_summary",
    ]


# --- Leaving the chat ---


@pytest.mark.parametrize("end", [EOFError, KeyboardInterrupt])
def test_closing_the_input_or_ctrl_c_says_goodbye_without_a_traceback(
    monkeypatch, capsys, with_key, end
):
    _use_fake_llm(monkeypatch, [])
    _type(monkeypatch, end=end)

    _run_main()  # returns normally: no exception reaches the console

    out, err = capsys.readouterr()
    assert out.rstrip().endswith(terminal.GOODBYE)
    assert "Traceback" not in out + err


def test_ctrl_c_while_waiting_for_the_answer_also_says_goodbye(monkeypatch, capsys, with_key):
    _use_fake_llm(monkeypatch, [KeyboardInterrupt()])
    _type(monkeypatch, "hola")

    _run_main()

    assert capsys.readouterr().out.rstrip().endswith(terminal.GOODBYE)


def test_ticket_confirmations_are_printed_after_the_answer(monkeypatch, capsys, with_key):
    _use_fake_llm(monkeypatch, [])
    reply = Reply(
        warnings=(), text="Te derivé.", ticket_notices=("Confirmación 1", "Confirmación 2")
    )
    monkeypatch.setattr(terminal, "handle_message", lambda assistant, session, text: reply)
    _type(monkeypatch, "quiero hablar con una persona")

    _run_main()

    out = capsys.readouterr().out
    assert out.index("Te derivé.") < out.index("Confirmación 1") < out.index("Confirmación 2")
