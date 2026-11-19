"""Command-line entry point for running UTF-8 Auren source files."""

import argparse
from pathlib import Path
import sys

from auren.interpreter import AurenRuntimeError, Interpreter
from auren.lexer import LexerError, tokenize
from auren.parser import Parser, ParserError


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and return a process exit code."""

    parser = argparse.ArgumentParser(
        prog="auren", description="Run numeric Auren programs."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="execute a UTF-8 .aur file")
    run.add_argument("path", help="path to the Auren source file")
    args = parser.parse_args(argv)

    try:
        source = Path(args.path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        print(f"{args.path}: cannot read UTF-8 source: {error}", file=sys.stderr)
        return 1

    try:
        program = Parser(tokenize(source)).parse()
        Interpreter().run(program)
    except (LexerError, ParserError, AurenRuntimeError) as error:
        print(f"{args.path}: {error}", file=sys.stderr)
        return 1

    return 0
