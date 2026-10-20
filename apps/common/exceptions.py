class DomainError(Exception):
    """Base exception for all domain logic errors."""
    def __init__(self, message="A domain error occurred.", errors=None):
        super().__init__(message)
        self.message = message
        self.errors = errors


class ValidationDomainError(DomainError):
    """Validation error mapped to 400 Bad Request."""
    pass


class AuthenticationDomainError(DomainError):
    """Authentication error mapped to 401 Unauthorized."""
    pass


class ForbiddenDomainError(DomainError):
    """Permission/Forbidden error mapped to 403 Forbidden."""
    pass


class NotFoundDomainError(DomainError):
    """Resource not found mapped to 404 Not Found."""
    pass


class ConflictDomainError(DomainError):
    """Conflict error mapped to 409 Conflict."""
    pass


class InvalidStateTransitionError(ConflictDomainError):
    """Invalid state transition error mapped to 409 Conflict."""
    pass
