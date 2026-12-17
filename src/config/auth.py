"""SWESNET connection credentials."""

import os
from getpass import getpass
from pathlib import PurePosixPath
from typing import Any, Callable


class SwesnetCredentials():
    """Manages SWESNET connection settings with dynamic configuration retrieval."""

    # Centralized configuration of available settings.
    SETTINGS = {
        "host": {
            "secret": False,
        },
        "username": {
            "secret": False,
        },
        "password": {
            "secret": True,
        },
        "archive_root": {
            "secret": False,
            "converter": PurePosixPath,
        },
    }

    ENV_PREFIX = "SWESNET_"

    def __init__(
            self,
            host: str | None = None,
            username: str | None = None,
            password: str | None = None,
            archive_root: str | PurePosixPath | None = None,
            dir_suffix: str | None = None,
    ):
        # Initialize internal storage.
        object.__setattr__(self, "_settings", {
            "host": host,
            "username": username,
            "password": password,
            "archive_root": (
                PurePosixPath(archive_root)
                if archive_root is not None else None
            ),
        })

        # Optional directory suffix.
        self.dir_suffix = (
            dir_suffix
            if dir_suffix is not None
            else os.environ.get("SWESNET_DIR_SUFFIX", "")
        )

    def _resolve_setting(self, name: str) -> Any:
        """Resolves a setting from memory, environment, or user input."""

        config = self.SETTINGS[name]
        env_name = f"{self.ENV_PREFIX}{name.upper()}"

        # 1. Check instance storage.
        value = self._settings.get(name)

        if value is not None:
            return value

        # 2. Check environment.
        value = os.environ.get(env_name)

        # 3. Prompt the user if necessary.
        if not value:
            print(f"{env_name} environment variable not found.")

            prompt = f"Please enter {name.replace('_', ' ')}: "
            input_func = getpass if config["secret"] else input

            value = input_func(prompt)

        if not value:
            raise ValueError(f"{name} cannot be empty!")

        # 4. Convert if necessary.
        converter: Callable | None = config.get("converter")

        if converter is not None:
            value = converter(value)

        # 5. Cache in the instance.
        self._settings[name] = value

        # Cache non-secret values in the environment.
        # Passwords are kept exclusively in the instance.
        if not config["secret"]:
            os.environ[env_name] = str(value)

        return value

    def __getattr__(self, name: str) -> Any:
        """Dynamically retrieves configured attributes."""

        if name in self.SETTINGS:
            return self._resolve_setting(name)

        raise AttributeError(
            f"{type(self).__name__!r} has no attribute {name!r}"
        )

    def __setattr__(self, name: str, value: Any) -> None:
        """Dynamically assigns configured attributes."""

        if name in self.SETTINGS:
            # Convert before validating.
            converter = self.SETTINGS[name].get("converter")

            if converter is not None and value is not None:
                value = converter(value)

            if value is None or value == "":
                raise ValueError(f"{name} cannot be empty!")

            self._settings[name] = value

            # Cache non-secret values in the environment.
            if not self.SETTINGS[name]["secret"]:
                os.environ[f"{self.ENV_PREFIX}{name.upper()}"] = str(value)

            return

        object.__setattr__(self, name, value)

    def get_remote_dir(self, wl_subdir: str) -> PurePosixPath:
        """Resolves the remote target directory."""

        if not wl_subdir:
            raise ValueError("Wavelength subdirectory cannot be empty!")

        return self.archive_root / f"{wl_subdir}{self.dir_suffix}"

    def __str__(self) -> str:
        return self.__repr__()

    def __repr__(self) -> str:
        """Returns a representation with secrets masked."""

        settings = {
            name: (
                "********"
                if config["secret"]
                else self._settings.get(name)
            )
            for name, config in self.SETTINGS.items()
        }

        # Include additional instance attributes.
        extras = {
            name: value
            for name, value in vars(self).items()
            if name != "_settings"
        }

        settings.update(extras)

        return f"{type(self).__name__}({settings!r})"
