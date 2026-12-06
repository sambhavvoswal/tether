from fastapi import HTTPException


class AppError(HTTPException):
    """HTTP error with a stable machine-readable code for the frontend."""

    def __init__(self, status_code: int, code: str, message: str, **extra):
        super().__init__(status_code=status_code, detail={"code": code, "message": message, **extra})


def not_found(what: str = "Resource") -> AppError:
    # Used for both "missing" and "not yours" so IDs cannot be probed.
    return AppError(404, "not_found", f"{what} not found.")


def forbidden(message: str = "You do not have permission to do this.", code: str = "forbidden"):
    return AppError(403, code, message)


def bad_request(message: str, code: str = "bad_request", **extra) -> AppError:
    return AppError(400, code, message, **extra)


def conflict(message: str, code: str = "conflict") -> AppError:
    return AppError(409, code, message)
