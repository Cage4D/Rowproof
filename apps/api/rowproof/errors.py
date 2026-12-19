from __future__ import annotations


class RowproofError(Exception):
    """A safe, user-facing failure. Rendered as the API error envelope."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        choices: list | None = None,
        details: list | dict | None = None,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.retryable = retryable
        self.choices = choices
        self.details = details
        self.retry_after = retry_after

    def envelope(self) -> dict:
        body: dict = {"code": self.code, "message": self.message, "retryable": self.retryable}
        if self.choices is not None:
            body["choices"] = self.choices
        if self.details is not None:
            body["details"] = self.details
        return {"error": body}


def unsupported(message: str, code: str = "unsupported_plan", **extra: object) -> RowproofError:
    return RowproofError(422, code, message, **extra)  # type: ignore[arg-type]
