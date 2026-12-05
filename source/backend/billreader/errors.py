NOT_A_BILL_MESSAGE = "The uploaded image does not appear to be a valid Pakistani electricity bill."


class AppError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class UnsupportedFileError(AppError):
    status = 415
    code = "unsupported_file"


class FileTooLargeError(AppError):
    status = 413
    code = "file_too_large"


class UnreadableImageError(AppError):
    status = 422
    code = "unreadable"


class NotABillError(AppError):
    status = 422
    code = "not_a_bill"

    def __init__(self, message: str = NOT_A_BILL_MESSAGE):
        super().__init__(message)


class NotFoundError(AppError):
    status = 404
    code = "not_found"


class InvalidSettingsError(AppError):
    status = 422
    code = "invalid_settings"


class LLMNotConfiguredError(AppError):
    status = 503
    code = "llm_not_configured"


class LLMError(AppError):
    status = 502
    code = "llm_error"


class InvalidRequestError(AppError):
    status = 422
    code = "invalid_request"


class ConflictError(AppError):
    status = 409
    code = "conflict"
