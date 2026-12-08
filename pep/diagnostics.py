"""Allowlisted status-fetch diagnostics: never persist arbitrary exception text."""
import httpx


def fetch_failure_detail(exc):
    chain, current = [], exc
    while current is not None and len(chain) < 8 and current not in chain:
        chain.append(current)
        current = current.__cause__ or current.__context__
    codes = [getattr(e, "winerror", None) or getattr(e, "errno", None) for e in chain]
    codes = [code for code in codes if isinstance(code, int)]
    status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
    if isinstance(exc, httpx.TimeoutException):
        category, message = "fetch_timeout", "Status fetch timed out."
    elif any(isinstance(e, ConnectionResetError) for e in chain) or any(c in {54, 104, 10054} for c in codes):
        category, message = "connection_reset", "Status fetch connection was reset."
    elif status == 503:
        category, message = "http_service_unavailable", "Consent service returned HTTP service unavailable; busy is not established."
    elif status is not None:
        category, message = "http_error", "Consent service returned an unsuccessful HTTP status."
    elif isinstance(exc, httpx.RemoteProtocolError):
        category, message = "connection_interrupted", "Status fetch connection ended with a remote protocol error."
        if str(exc) == "Server disconnected without sending a response.":
            message = str(exc)  # Exact allowlisted library message, without arbitrary interpolation.
    elif isinstance(exc, httpx.ConnectError):
        category, message = "connection_failure", "Status fetch could not establish a connection."
    else:
        category, message = "transport_or_os_error", "Status fetch failed with a transport or operating system error."
    return dict(exception_type=type(exc).__name__, message=message, category=category,
                cause_types=[type(e).__name__ for e in chain[1:]], os_error_codes=codes,
                http_status=status, message_policy="allowlisted; arbitrary exception text omitted")
