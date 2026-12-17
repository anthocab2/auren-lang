"""Command-line entry point for running UTF-8 Auren source files."""

import argparse
from contextlib import suppress
from pathlib import Path
import sys

from auren.diagnostics import Diagnostic, DiagnosticError, diagnostic, render_human, render_json
from auren.interpreter import Interpreter
from auren.lexer import tokenize
from auren.parser import Parser


def positive_steps(value: str) -> int:
    """Accept a positive integer without changing interpreter defaults."""

    try:
        steps = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a positive integer") from None
    if steps <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return steps


class _ProgramOutput:
    """Classify only errors from the actual output stream, not arbitrary OSErrors."""

    @staticmethod
    def write(text: str) -> int:
        try:
            written = sys.stdout.write(text)
            if written != len(text):
                raise OSError("Short write")
            return written
        except (OSError, ValueError) as error:
            raise DiagnosticError(_write_failure(error)) from None


def _write_failure(error: Exception) -> Diagnostic:
    number = error.errno if isinstance(error, OSError) else None
    return diagnostic("AUR-IO-WRITE-FAILED", "Cannot write program output", errno=number)


def _flush_stdout(standalone: bool) -> Diagnostic | None:
    # Buffering may defer an output error until flush. A standalone process
    # must not retry a failed flush at shutdown and replace status 1 with 120.
    try:
        sys.stdout.flush()
    except (OSError, ValueError) as error:
        if standalone:
            with suppress(OSError, ValueError):
                sys.stdout.close()
        return _write_failure(error)
    return None


def _run(args: argparse.Namespace) -> Diagnostic | None:
    try:
        source = Path(args.path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        message = "cannot read UTF-8 source"
        if args.diagnostics_format == "human":
            message += f": {error}"
        if isinstance(error, UnicodeDecodeError):
            return diagnostic("AUR-IO-INVALID-UTF8", message, encoding="utf-8")
        return diagnostic("AUR-IO-READ-FAILED", message, errno=error.errno)

    try:
        operation = "tokenize"
        tokens = tokenize(source)
        operation = "parse"
        program = Parser(tokens).parse()
        operation = "interpret"
        Interpreter(output=_ProgramOutput(), max_steps=args.max_steps).run(program)
    except DiagnosticError as error:
        if error.diagnostic is None:
            raise
        return error.diagnostic
    except RecursionError:
        return diagnostic(
            "AUR-LIMIT-HOST-RECURSION", "Host recursion limit reached",
            operation=operation,
        )
    return None


def main(argv: list[str] | None = None, *, standalone: bool = False) -> int:
    """Parse arguments and return a process exit code."""

    parser = argparse.ArgumentParser(
        prog="auren", description="Run Auren programs."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="execute a UTF-8 .aur file")
    run.add_argument("path", help="path to the Auren source file")
    run.add_argument(
        "--max-steps", type=positive_steps, default=None, metavar="N",
        help="limit instruction and while-check steps (positive integer; default: unlimited)",
    )
    run.add_argument(
        "--diagnostics-format", choices=("human", "json"), default="human",
        help="format a run failure on stderr (default: human)",
    )
    args = parser.parse_args(argv)

    # Usage errors and process control stay outside the internal fault handler.
    try:
        try:
            result = _run(args)
        finally:
            delivery_error = _flush_stdout(standalone)
        result = delivery_error or result
        if result is None:
            return 0
        record = (render_json(result, args.path) if args.diagnostics_format == "json"
                  else render_human(result, args.path))
    except Exception:
        result = diagnostic("AUR-INTERNAL-FAULT", "Internal Auren error")
        record = (render_json(result, args.path) if args.diagnostics_format == "json"
                  else result.message)
    try:
        sys.stderr.write(record + "\n")
        sys.stderr.flush()
    except (OSError, ValueError):
        # A broken diagnostic channel cannot carry a second diagnostic.
        pass
    return 3 if result.phase == "internal" else 1
