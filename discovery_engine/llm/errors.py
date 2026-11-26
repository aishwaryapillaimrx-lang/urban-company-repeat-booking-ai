"""Provider-neutral LLM errors."""


class LLMError(RuntimeError):
    """Raised when a provider cannot return a usable response."""
