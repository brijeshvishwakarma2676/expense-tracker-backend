class AppError(Exception):
    """Base for all domain errors. Services raise these, never HTTPException (§11.3)."""

    status_code: int = 500
    code: str = "INTERNAL_ERROR"

    def __init__(self, message: str, details: dict | None = None) -> None:
        self.message = message
        self.details = details
        super().__init__(message)


class NotFoundError(AppError):
    status_code = 404


class ConflictError(AppError):
    status_code = 409


class AuthError(AppError):
    status_code = 401


class LockedError(AppError):
    status_code = 423


class RateLimitError(AppError):
    status_code = 429


class EmailTakenError(ConflictError):
    code = "EMAIL_TAKEN"

    def __init__(self) -> None:
        super().__init__("An account with this email already exists.")


class InvalidCredentialsError(AuthError):
    code = "INVALID_CREDENTIALS"

    def __init__(self) -> None:
        super().__init__("That email or password isn't right.")


class AccountLockedError(LockedError):
    code = "ACCOUNT_LOCKED"

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__("Too many attempts. Try again later.", {"retry_after_seconds": retry_after_seconds})


class CurrentPasswordIncorrectError(AppError):
    status_code = 400
    code = "CURRENT_PASSWORD_INCORRECT"

    def __init__(self) -> None:
        super().__init__("That's not your current password.")


class AuthMissingTokenError(AuthError):
    code = "AUTH_MISSING_TOKEN"

    def __init__(self) -> None:
        super().__init__("Authentication required.")


class AuthInvalidTokenError(AuthError):
    code = "AUTH_INVALID_TOKEN"

    def __init__(self) -> None:
        super().__init__("Authentication required.")


class AuthTokenExpiredError(AuthError):
    code = "AUTH_TOKEN_EXPIRED"

    def __init__(self) -> None:
        super().__init__("Your session has expired.")


class AuthRefreshInvalidError(AuthError):
    code = "AUTH_REFRESH_INVALID"

    def __init__(self) -> None:
        super().__init__("Your session has expired. Please sign in again.")


class AuthRefreshReusedError(AuthError):
    code = "AUTH_REFRESH_REUSED"

    def __init__(self) -> None:
        super().__init__("Your session has expired. Please sign in again.")


class CategoryNotFoundError(NotFoundError):
    code = "CATEGORY_NOT_FOUND"

    def __init__(self) -> None:
        super().__init__("Category not found.")


class CategoryNameTakenError(ConflictError):
    code = "CATEGORY_NAME_TAKEN"

    def __init__(self, name: str) -> None:
        super().__init__(f'You already have a category named "{name}".')


class CategoryInUseError(ConflictError):
    code = "CATEGORY_IN_USE"

    def __init__(self, expense_count: int) -> None:
        super().__init__(
            f"This category is used by {expense_count} expenses. Move or delete those expenses first.",
            {"expense_count": expense_count},
        )


class ExpenseNotFoundError(NotFoundError):
    code = "EXPENSE_NOT_FOUND"

    def __init__(self) -> None:
        super().__init__("Expense not found.")


class BudgetNotFoundError(NotFoundError):
    code = "BUDGET_NOT_FOUND"

    def __init__(self) -> None:
        super().__init__("Budget not found.")


class FieldValidationError(AppError):
    """A single cross-field query-param rule failing outside normal per-field FastAPI validation
    (e.g. start_date > end_date) — reported through the same VALIDATION_ERROR envelope shape."""

    status_code = 422
    code = "VALIDATION_ERROR"

    def __init__(self, field: str, message: str) -> None:
        super().__init__("Check the highlighted fields.", {"fields": {field: message}})
