"""모델 연결.

기본값은 무료·익명 OpenAI 호환 엔드포인트다(데모용). 어떤 OpenAI 호환
엔드포인트든, 또는 LangChain 이 지원하는 `provider:model` 문자열이든 쓸 수 있다.

    MAGAM_MODEL=openai:gpt-4o-mini        OPENAI_API_KEY=...
    MAGAM_MODEL=ollama:qwen2.5            (로컬)
    MAGAM_BASE_URL=https://.../v1         MAGAM_API_KEY=...   MAGAM_MODEL_NAME=...
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Any, Sequence

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr

DEFAULT_BASE_URL = "https://text.pollinations.ai/openai"
DEFAULT_MODEL_NAME = "openai"

# 모델에 보일 도구(나머지 deepagents 기본 도구는 숨긴다).
TOOL_NAMES = (
    "read_notice",
    "get_board",
    "get_history",
    "get_profile",
    "list_inbox",
    "write_artifact",
    "queue_outbound",
    "record_decision",
)

CALL_LOG = os.environ.get("MAGAM_CALL_LOG", "")


def _log_call(payload: dict[str, Any]) -> None:
    if not CALL_LOG:
        return
    payload = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **payload}
    with open(CALL_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False) + "\n")


class PacedChatOpenAI:
    """`build_free_model()` 로만 만든다. (아래 팩토리 참고)"""


_LOCK = threading.Lock()
_LAST_CALL = {"t": 0.0}


def _tool_chars(model: Any) -> int:
    """바인딩된 도구 스키마의 대략적 문자 수."""
    tools = getattr(model, "tools", None) or []
    total = 0
    for t in tools:
        try:
            total += len(json.dumps(t, ensure_ascii=False))
        except Exception:  # noqa: BLE001
            total += len(str(t))
    return total


def build_free_model() -> BaseChatModel:
    """호출 간 최소 간격·재시도를 붙인 OpenAI 호환 채팅 모델."""
    from langchain_openai import ChatOpenAI

    interval = float(os.environ.get("MAGAM_MIN_INTERVAL", "48"))
    max_tries = int(os.environ.get("MAGAM_MAX_TRIES", "6"))

    class _Paced(ChatOpenAI):
        _last: Any = PrivateAttr(default=None)

        def bind_tools(self, tools, **kwargs):  # type: ignore[override]
            """이 앱이 쓰는 도구만 모델에 보인다.

            Deep Agents 의 기본 도구(셸 실행·서브에이전트·가상 파일)는 이 앱에서
            쓰지 않고, 무료 엔드포인트의 프롬프트 한도(16,000자)를 잡아먹는다.
            """
            keep = {t for t in TOOL_NAMES}
            chosen = [t for t in tools if getattr(t, "name", None) in keep or getattr(t, "name", "") == ""]
            return super().bind_tools(chosen or tools, **kwargs)

        def _generate(
            self,
            messages: list[BaseMessage],
            stop: list[str] | None = None,
            run_manager: CallbackManagerForLLMRun | None = None,
            **kwargs: Any,
        ) -> ChatResult:
            last_exc: Exception | None = None
            for attempt in range(max_tries):
                with _LOCK:
                    wait = interval - (time.time() - _LAST_CALL["t"])
                    if wait > 0:
                        time.sleep(wait)
                    t0 = time.time()
                    try:
                        out = super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)
                        _LAST_CALL["t"] = time.time()
                        _log_call(
                            {
                                "attempt": attempt,
                                "seconds": round(time.time() - t0, 1),
                                "ok": True,
                                "chars": sum(len(str(m.content)) for m in messages) + _tool_chars(self),
                            }
                        )
                        return out
                    except Exception as exc:  # noqa: BLE001
                        _LAST_CALL["t"] = time.time()
                        last_exc = exc
                        match = re.search(r"after (\d+)s", str(exc))
                        pause = (int(match.group(1)) + 5) if match else interval + 2
                        _log_call({"attempt": attempt, "ok": False, "error": str(exc)[:200], "pause": pause})
                time.sleep(pause)
            assert last_exc is not None
            raise last_exc

    return _Paced(
        model=os.environ.get("MAGAM_MODEL_NAME", DEFAULT_MODEL_NAME),
        base_url=os.environ.get("MAGAM_BASE_URL", DEFAULT_BASE_URL),
        api_key=os.environ.get("MAGAM_API_KEY", "anonymous"),
        temperature=0,
        timeout=180,
        max_retries=0,
    )


def build_model(spec: str | None = None) -> BaseChatModel:
    """`spec` 에 맞는 채팅 모델을 만든다.

    - 비어 있거나 `free`: 무료 OpenAI 호환 엔드포인트(간격·재시도 포함)
    - `fake`: 테스트용 스크립트 모델
    - 그 밖의 `provider:model`: LangChain init_chat_model
    """
    spec = (spec or os.environ.get("MAGAM_MODEL", "") or "free").strip()

    if spec in {"free", "paced", "pollinations"}:
        return build_free_model()

    if spec == "fake":
        return ScriptedChatModel.from_env()

    from langchain.chat_models import init_chat_model

    return init_chat_model(spec, temperature=0)


class ScriptedChatModel(BaseChatModel):
    """테스트용: 미리 정한 AIMessage 를 순서대로 돌려준다.

    모델 호출 없이 배선·게이트·승인 흐름을 검증할 때만 쓴다. 기록용 실행에는
    쓰지 않는다(MAGAM_MODEL=fake 로만 선택된다).
    """

    script: list[dict[str, Any]] = []
    cursor: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    @classmethod
    def from_env(cls) -> "ScriptedChatModel":
        path = os.environ.get("MAGAM_SCRIPT", "")
        script: list[dict[str, Any]] = []
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                script = json.load(fh)
        return cls(script=script)

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "ScriptedChatModel":  # type: ignore[override]
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        step = self.script[self.cursor] if self.cursor < len(self.script) else {"content": "(스크립트 끝)"}
        self.cursor += 1
        msg = AIMessage(content=step.get("content", ""), tool_calls=step.get("tool_calls", []))
        return ChatResult(generations=[ChatGeneration(message=msg)])
