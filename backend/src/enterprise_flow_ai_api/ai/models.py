from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AIRequest:
    prompt: str
    system_instruction: str | None = None


@dataclass(frozen=True, slots=True)
class AIResponse:
    text: str
    provider: str
    model: str
