"""Explicit model and budget configuration; no implicit model selection."""
from dataclasses import dataclass
from .common import digest, text

MAX_PROMPT_BYTES = 1024 * 1024
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
MAX_TIMEOUT_SECONDS = 300
REASONING_LEVELS = ("low", "medium", "high")


def valid_thinking(value):
    """Preserve exact typed Ollama thinking controls; no coercion."""
    return (value is None or type(value) is bool
            or (type(value) is str and value in REASONING_LEVELS))


def valid_temperature(value):
    """Explicit finite JSON decimal in the supported sampling range."""
    return type(value) is float and 0.0 <= value <= 1.0


def sampling_evidence(temperature):
    """Preserve historical zero-temperature wire/receipt identity.

    Nonzero settings must be explicitly present and checked end to end.
    """
    if not valid_temperature(temperature):
        raise ValueError("Invalid sampling temperature")
    return {} if temperature == 0.0 else {"temperature": temperature}


@dataclass(frozen=True)
class AdapterConfig:
    model: str
    model_digest: str
    context: int
    think: bool | str | None
    max_prompt_bytes: int
    max_output_tokens: int
    max_response_bytes: int
    timeout_seconds: int
    temperature: float = 0.0

    def __post_init__(self):
        text(self.model, "model name", 160)
        digest(self.model_digest, "model digest")
        if not valid_thinking(self.think):
            raise ValueError("Invalid thinking configuration")
        if not valid_temperature(self.temperature):
            raise ValueError("Invalid sampling temperature")
        values = (self.context, self.max_prompt_bytes, self.max_output_tokens,
                  self.max_response_bytes, self.timeout_seconds)
        if any(type(value) is not int or value <= 0 for value in values):
            raise ValueError("Explicit positive adapter limits required")
        # Bytes and tokens are deliberately bounded independently; they are
        # different units and cannot be added to estimate model context.
        if self.max_prompt_bytes > MAX_PROMPT_BYTES:
            raise ValueError("Prompt byte budget exceeds safety cap")
        if self.max_output_tokens >= self.context:
            raise ValueError("Output token budget must be smaller than context")
        if (self.timeout_seconds > MAX_TIMEOUT_SECONDS
                or self.max_response_bytes > MAX_RESPONSE_BYTES):
            raise ValueError("Adapter exceeds initial transport safety cap")
