"""Claude API streaming wrapper."""
from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass, field

import anthropic


def default_model() -> str:
    return os.getenv("CLAUDE_MODEL", "claude-sonnet-5")


class EmptyReply(RuntimeError):
    """모델이 텍스트를 하나도 돌려주지 않았다. 원인을 메시지에 담는다."""


@dataclass
class GenConfig:
    model: str = field(default_factory=default_model)
    max_tokens: int = 1024
    # None이면 thinking을 끈다. max_tokens는 thinking과 본문이 나눠 쓰는 예산이라,
    # 켜 두면 생각만 하다 상한에 닿아 본문이 한 글자도 안 남는 일이 생긴다.
    thinking_budget: int | None = None


def _thinking(cfg: GenConfig) -> dict:
    if cfg.thinking_budget:
        return {"type": "enabled", "budget_tokens": int(cfg.thinking_budget)}
    return {"type": "disabled"}


def _unsupported_thinking(e: Exception) -> bool:
    """이 모델이 thinking 설정을 받지 않는 경우."""
    return "thinking" in str(e).lower()


class ChatClient:
    def __init__(self, api_key: str | None = None):
        self._client = anthropic.Anthropic(api_key=api_key or os.getenv("ANTHROPIC_API_KEY"))
        self.last_usage = None
        self.last_truncated = False   # 상한에 닿아 문장이 끊겼는지

    def stream(
        self,
        system_prompt: str,
        messages: list[dict],
        cfg: GenConfig | None = None,
    ) -> Iterator[str]:
        """텍스트 조각을 yield. 종료 후 self.last_usage에 token 사용량 저장."""
        cfg = cfg or GenConfig()
        kw = dict(
            model=cfg.model,
            max_tokens=cfg.max_tokens,
            # system prompt(원칙+예시)는 매 턴 동일하므로 caching
            system=[{"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}],
            messages=messages,
            thinking=_thinking(cfg),
        )
        try:
            ctx = self._client.messages.stream(**kw)
        except anthropic.BadRequestError as e:
            if not _unsupported_thinking(e):
                raise
            kw.pop("thinking")
            ctx = self._client.messages.stream(**kw)
        with ctx as s:
            yield from s.text_stream
            final = s.get_final_message()
            self.last_usage = final.usage
            self.last_truncated = getattr(final, "stop_reason", None) == "max_tokens"

    def complete(
        self,
        system_prompt: str,
        messages: list[dict],
        cfg: GenConfig | None = None,
    ) -> str:
        """한 번에 받아온다. 스트리밍과 달리 중간에 끊겨 유실될 조각이 없다."""
        cfg = cfg or GenConfig()
        kw = dict(
            model=cfg.model,
            max_tokens=cfg.max_tokens,
            system=[{"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}],
            messages=messages,
            thinking=_thinking(cfg),
        )
        try:
            msg = self._client.messages.create(**kw)
        except anthropic.BadRequestError as e:
            if not _unsupported_thinking(e):
                raise
            kw.pop("thinking")
            msg = self._client.messages.create(**kw)

        self.last_usage = msg.usage
        stop = getattr(msg, "stop_reason", None)
        self.last_truncated = stop == "max_tokens"
        kinds = [getattr(b, "type", "?") for b in msg.content] or ["(없음)"]
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        if not text.strip():
            # 왜 비었는지 남긴다. 셋은 대응이 다르다.
            #  - thinking만 오고 max_tokens: 생각이 예산을 다 먹었다
            #  - 그 외 max_tokens: 상한이 너무 낮다
            #  - refusal: API가 거절했다
            if stop == "max_tokens" and "thinking" in kinds:
                why = ("생각 과정이 길어져 답변이 들어갈 자리가 남지 않았습니다. "
                       "사이드바에서 Max tokens를 올리거나 다시 보내주세요.")
            elif stop == "max_tokens":
                why = "Max tokens 상한에 먼저 닿았습니다. 상한을 올려주세요."
            else:
                why = "모델이 본문을 돌려주지 않았습니다."
            raise EmptyReply(
                f"{why} (stop_reason={stop}, "
                f"블록={kinds}, output_tokens={msg.usage.output_tokens})"
            )
        return text
