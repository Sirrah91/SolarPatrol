class ConfigValidationError(ValueError):
    def __init__(self, errors: list[str]) -> None:
        self.errors = errors

        message = "Configuration validation failed:\n" + "\n".join(
            f" - {err}" for err in errors
        )

        super().__init__(message)
