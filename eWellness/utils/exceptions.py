class ServiceError(Exception):
    """Expected, user-facing failure raised by service layers.

    `handle_exceptions` converts it to a clean JSON response with `status_code`
    instead of a generic 500.
    """

    def __init__(self, message, status_code=400, **extra):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.extra = extra
