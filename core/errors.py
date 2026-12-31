"""HTTP errors. Raise one of these anywhere in a handler and App.handle()
turns it into a JSON error response (like next(err) + error middleware in Express)."""


class HTTPError(Exception):
    def __init__(self, status, code, message, details=None, headers=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers or {}


class BadRequest(HTTPError):
    def __init__(self, message="Bad request", details=None):
        super().__init__(400, "bad_request", message, details)


class NotFound(HTTPError):
    def __init__(self, message="Not found", details=None):
        super().__init__(404, "not_found", message, details)


class MethodNotAllowed(HTTPError):
    def __init__(self, allowed_methods):
        # The Allow header tells the client which methods this path supports.
        headers = {"Allow": ", ".join(allowed_methods)}
        super().__init__(
            405,
            "method_not_allowed",
            "Method not allowed",
            {"allowed": allowed_methods},
            headers,
        )


class Conflict(HTTPError):
    def __init__(self, message="Conflict", details=None):
        super().__init__(409, "conflict", message, details)


class PayloadTooLarge(HTTPError):
    def __init__(self, message="Request body is too large", details=None):
        super().__init__(413, "payload_too_large", message, details)


class ValidationError(HTTPError):
    # details is a dict like {"price": "must be >= 0"}
    def __init__(self, message="Validation failed", details=None):
        super().__init__(422, "validation_error", message, details)


class NotImplementedYet(HTTPError):
    def __init__(self, message="Not implemented", details=None):
        super().__init__(501, "not_implemented", message, details)


class ServiceUnavailable(HTTPError):
    def __init__(self, message="Service unavailable", details=None):
        super().__init__(503, "service_unavailable", message, details)
