# App-level error type and the catalogue of error codes UC-01 defines.
# Pre-stream validation errors are raised as AppError and turned into JSON by
# main.py's exception handler; mid-stream failures are caught by the
# orchestrator and turned into an SSE `error` event instead.


class AppError(Exception):
    """An error with a stable code, HTTP status and locale message key."""

    def __init__(self, code: str, http_status: int, message_key: str, **vars: str):
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.message_key = message_key
        self.vars = vars


# code -> (http_status, retryable). http_status is only meaningful for errors
# raised before streaming starts; SSE errors always ride on a 200 stream.
ERROR_CATALOGUE: dict[str, tuple[int, bool]] = {
    "AUDIO_TOO_LARGE": (413, False),
    "UNSUPPORTED_AUDIO": (415, False),
    "EMPTY_INPUT": (400, False),
    "TEXT_TOO_LONG": (400, False),
    "AMBIGUOUS_INPUT": (400, False),
    "INVALID_COMPANY": (400, False),
    "EMPTY_TRANSCRIPT": (200, False),
    "STT_FAILED": (200, True),
    "RATE_LIMITED": (200, True),
    "STT_UNAVAILABLE": (200, False),
    "UNKNOWN_COMPANY": (404, False),
    "INDEX_UNAVAILABLE": (200, False),
    "LLM_FAILED": (200, True),
    "LLM_AUTH": (200, False),
    "NO_FILE": (400, False),
    "INVALID_MODELS": (400, False),
    "PDF_TOO_LARGE": (413, False),
    "NOT_A_PDF": (415, False),
    "CORRUPT_PDF": (422, False),
    "ENCRYPTED_PDF": (422, False),
    "SCANNED_PDF": (422, False),
    "TOO_MANY_PAGES": (422, False),
    "NOT_AC_MANUAL": (422, False),
    "INDEX_WRITE_FAILED": (500, True),
    "INVALID_REQUEST": (400, False),
    "CLAIM_TOO_SHORT": (400, False),
    "CLAIM_TOO_LONG": (400, False),
    # Accounts (not in the A.8 catalogue; 401 and 409 are new here). Login
    # answers INVALID_CREDENTIALS for both an unknown email and a wrong
    # password, so it never reveals which accounts exist.
    "INVALID_EMAIL": (400, False),
    "WEAK_PASSWORD": (400, False),
    "EMAIL_TAKEN": (409, False),
    "INVALID_CREDENTIALS": (401, False),
    "UNAUTHORIZED": (401, False),
    "INVALID_PROFILE": (400, False),
    "USER_WRITE_FAILED": (500, True),
}
