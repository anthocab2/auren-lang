"""Command-line entry point for running UTF-8 Auren source files."""

import argparse
from pathlib import Path
import sys

from auren.interpreter import AurenRuntimeError, Interpreter
from auren.lexer import LexerError, tokenize
from auren.parser import Parser, ParserError


def positive_steps(value: str) -> int:
    """Accept a positive integer without changing interpreter defaults."""

    try:
        steps = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a positive integer") from None
    if steps <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return steps


def main(argv: list[str] | None = None) -> int:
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
    args = parser.parse_args(argv)

    try:
        source = Path(args.path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        print(f"{args.path}: cannot read UTF-8 source: {error}", file=sys.stderr)
        return 1

    try:
        program = Parser(tokenize(source)).parse()
        Interpreter(max_steps=args.max_steps).run(program)
    except (LexerError, ParserError, AurenRuntimeError) as error:
        print(f"{args.path}: {error}", file=sys.stderr)
        return 1

    return 0
