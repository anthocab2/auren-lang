"""Token definitions for Auren."""

from dataclasses import dataclass
from enum import Enum, auto


class TokenType(Enum):
    """Kinds of tokens recognized by the lexer."""

    LET = auto()
    SHOW = auto()
    TRUE = auto()
    FALSE = auto()
    IF = auto()
    WHILE = auto()
    FUNCTION = auto()
    RETURN = auto()
    NULL = auto()
    AND = auto()
    OR = auto()
    NOT = auto()
    ELSE = auto()
    END = auto()
    IDENTIFIER = auto()
    NUMBER = auto()
    STRING = auto()

    EQUAL = auto()
    EQUAL_EQUAL = auto()
    BANG_EQUAL = auto()
    LESS = auto()
    LESS_EQUAL = auto()
    GREATER = auto()
    GREATER_EQUAL = auto()
    PLUS = auto()
    MINUS = auto()
    STAR = auto()
    SLASH = auto()
    LEFT_PAREN = auto()
    RIGHT_PAREN = auto()
    LEFT_BRACKET = auto()
    RIGHT_BRACKET = auto()
    COMMA = auto()

    NEWLINE = auto()
    EOF = auto()


@dataclass(frozen=True)
class Token:
    """A piece of source code and its location."""

    type: TokenType
    lexeme: str
    line: int
    column: int
