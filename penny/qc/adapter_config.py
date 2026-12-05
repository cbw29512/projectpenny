"""Explicit model and budget configuration; no implicit model selection."""
from dataclasses import dataclass
from .common import digest, text


@dataclass(frozen=True)
class AdapterConfig:
    model: str
    model_digest: str
    context: int
    think: bool | None
    max_prompt_bytes: int
    max_output_tokens: int
    max_response_bytes: int
    timeout_seconds: int

    def __post_init__(self):
        text(self.model, "model name", 160)
        digest(self.model_digest, "model digest")
        if self.think is not None and type(self.think) is not bool:
            raise ValueError("Invalid thinking configuration")
        for value in (self.context, self.max_prompt_bytes, self.max_output_tokens,
                      self.max_response_bytes, self.timeout_seconds):
            if type(value) is not int or value <= 0:
                raise ValueError("Explicit positive adapter limits required")
        # Conservative byte budget, not a tokenizer or a proof of no truncation.
        if self.max_prompt_bytes + self.max_output_tokens + 512 > self.context:
            raise ValueError("Prompt and completion budget exceeds context")
        if self.timeout_seconds > 300 or self.max_response_bytes > 8 * 1024 * 1024:
            raise ValueError("Adapter exceeds initial transport safety cap")
