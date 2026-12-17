import argparse
import sys
from pprint import pprint


class CustomArgumentParser(
    argparse.ArgumentParser
):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\nUse 'python {self.prog} --help' to see available options.\n")

    def safe_add_argument(self, *args, group=None, **kwargs):
        """Add an argument only if none of its option strings already exist."""
        target = group if group is not None else self._optionals

        if not any(flag in self._option_string_actions for flag in args):
            return target.add_argument(*args, **kwargs)

        return None

    def parse_args(self, args=None, namespace=None):
        if args is None:
            args = sys.argv[1:]

        args = list(args)

        # Check whether PyCharm started the console in client mode.
        mode = None
        for i, token in enumerate(args):
            if token == "--":
                break

            if token == "--mode":
                if i + 1 < len(args):
                    mode = args[i + 1]
            elif token.startswith("--mode="):
                mode = token.partition("=")[2]

        # Remove PyCharm-specific arguments in client mode.
        if mode == "client":
            ignored_options = {"--mode", "--host", "--port"}
            cleaned_args = []

            i = 0
            while i < len(args):
                token = args[i]

                if token == "--":
                    cleaned_args.extend(args[i:])
                    break

                option, has_equals, _ = token.partition("=")

                if option in ignored_options:
                    i += 1

                    # Also skip the corresponding value when using
                    # the '--option value' syntax.
                    if (
                        not has_equals
                        and i < len(args)
                        and args[i] != "--"
                        and not args[i].startswith("--")
                    ):
                        i += 1
                    continue

                cleaned_args.append(token)
                i += 1

            args = cleaned_args

        return super().parse_args(args=args, namespace=namespace)


class CustomFormatter(
    argparse.ArgumentDefaultsHelpFormatter,
    argparse.RawTextHelpFormatter
):
    def _get_default_metavar_for_optional(self, action) -> str:
        return action.dest

    def _get_help_string(self, action) -> str | None:
        help_str = action.help
        if "%(default)" not in help_str and action.default is not argparse.SUPPRESS:
            default = action.default
            if isinstance(default, list | tuple):
                default = " ".join(str(x) for x in default)
            return f"{help_str} (default: {default})"
        return help_str


def inplace_process_nargs1_args(
        parser: argparse.ArgumentParser,
        args: argparse.Namespace
) -> None:
    """
    Function to process arguments with nargs=1.
    Converts nargs=1 arguments from lists to single values.
    """
    for action in parser._actions:
        if hasattr(args, action.dest) and action.nargs == 1:
            value = getattr(args, action.dest)
            if isinstance(value, list):
                setattr(args, action.dest, value[0])


def print_args(
        args: argparse.Namespace
) -> None:
    pprint(vars(args))
    print("")


def farewell() -> None:
    print("\nAll done, bye.")
