"""Token definitions for Auren."""

from dataclasses import dataclass
from enum import Enum, auto


class TokenType(Enum):
    """Kinds of tokens recognized by the lexer."""

    LET = auto()
    SHOW = auto()
    IDENTIFIER = auto()
    NUMBER = auto()

    EQUAL = auto()
    PLUS = auto()
    MINUS = auto()
    STAR = auto()
    SLASH = auto()
    LEFT_PAREN = auto()
    RIGHT_PAREN = auto()

    NEWLINE = auto()
    EOF = auto()


@dataclass(frozen=True)
class Token:
    """A piece of source code and its location."""

    type: TokenType
    lexeme: str
    line: int
    column: int
