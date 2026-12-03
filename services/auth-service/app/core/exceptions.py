class DomainError(Exception):
    status_code = 400
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(DomainError):
    status_code = 404


class ConflictError(DomainError):
    status_code = 409


class InvalidTransitionError(DomainError):
    status_code = 422

class UnauthorizedError(DomainError):
    status_code = 401

class ForbiddenError(DomainError):
    status_code = 403