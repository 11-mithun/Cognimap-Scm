"""python -m services.llm_check against the scripted Ollama stub of the protocol tests."""
import pytest

from config import get_settings
from services import llm_check
from tests.test_copilot_ollama import OllamaStub


@pytest.fixture()
def stub(monkeypatch):
    made = []

    def make(replies=(), statuses=(), url=None, model=None, timeout_s=10):
        s = OllamaStub(replies, statuses); made.append(s)
        monkeypatch.setenv("OLLAMA_URL", url or s.url); monkeypatch.setenv("OLLAMA_TIMEOUT_S", str(timeout_s))
        if model:
            monkeypatch.setenv("OLLAMA_MODEL", model)
        get_settings.cache_clear()
        return s
    yield make
    for s in made:
        s.close()
    monkeypatch.undo(); get_settings.cache_clear()


def test_ok_when_the_model_answers(stub, capsys):
    s = stub(replies=["ready"])
    assert llm_check.check() == 0
    out = capsys.readouterr().out
    assert out.startswith("OK: qwen2.5:1.5b") and "ready" in out and len(s.requests) == 1


def test_fail_when_ollama_is_not_running(stub, capsys):
    stub(url="http://127.0.0.1:9")
    assert llm_check.check() == 1 and "not answering" in capsys.readouterr().out


def test_fail_when_the_model_is_not_pulled(stub, capsys):
    stub(model="other:7b")
    assert llm_check.check() == 1
    out = capsys.readouterr().out
    assert "not pulled" in out and "ollama pull other:7b" in out


def test_fail_when_the_chat_call_errors(stub, capsys):
    stub(statuses=[500])
    assert llm_check.check() == 1 and "chat call failed" in capsys.readouterr().out
