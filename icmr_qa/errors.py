"""Safe, actionable errors for provider and application failures."""


class UserFacingError(Exception):
    def __init__(self, code: str, status_code: int, message: str, action: str):
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.message = message
        self.action = action

    def as_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "status_code": self.status_code,
            "message": self.message,
            "action": self.action,
        }


def groq_error(exc: Exception) -> UserFacingError:
    """Translate Groq SDK/API errors without exposing credentials or raw traces."""
    status = getattr(exc, "status_code", None)
    kind = type(exc).__name__.casefold()
    if status == 429:
        return UserFacingError(
            "groq_rate_limit", 429,
            "The current Groq API key has reached its request or usage limit (HTTP 429).",
            "Wait for the limit to reset, reduce request volume, or configure another Groq API key with available quota.",
        )
    if status == 401:
        return UserFacingError(
            "groq_invalid_key", 401,
            "Groq rejected the configured API key (HTTP 401).",
            "Check GROQ_API_KEY in your environment or Streamlit Secrets, then restart the app.",
        )
    if status == 403:
        return UserFacingError(
            "groq_access_denied", 403,
            "The configured Groq account cannot access this model (HTTP 403).",
            "Check model access and account permissions, or configure a key with access to the selected model.",
        )
    if status == 402:
        return UserFacingError(
            "groq_quota_exhausted", 402,
            "The Groq account has no available API quota (HTTP 402).",
            "Check billing or use another Groq API key/account with available quota.",
        )
    if status is not None and int(status) >= 500:
        return UserFacingError(
            "groq_unavailable", 503,
            f"Groq is temporarily unavailable (provider HTTP {status}).",
            "Wait briefly and try again.",
        )
    if "timeout" in kind or "connection" in kind:
        return UserFacingError(
            "groq_connection_error", 503,
            "The app could not connect to Groq (HTTP 503).",
            "Check the server's network connection and try again.",
        )
    return UserFacingError(
        "groq_request_failed", 502,
        f"Groq could not complete the request{f' (HTTP {status})' if status else ''}.",
        "Review the configured model and request, then try again.",
    )
