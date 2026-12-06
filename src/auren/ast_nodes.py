"""Abstract syntax tree nodes for Auren."""

from dataclasses import dataclass

from auren.tokens import Token


@dataclass(frozen=True)
class Number:
    """A numeric literal."""

    token: Token


@dataclass(frozen=True)
class Boolean:
    """A true or false literal."""

    token: Token


@dataclass(frozen=True)
class Variable:
    """A reference to a variable."""

    name: Token


@dataclass(frozen=True)
class Unary:
    """An operator applied to one expression."""

    operator: Token
    operand: "Expression"


@dataclass(frozen=True)
class Binary:
    """An operator applied to two expressions."""

    left: "Expression"
    operator: Token
    right: "Expression"


Expression = Number | Boolean | Variable | Unary | Binary


@dataclass(frozen=True)
class LetStatement:
    """Declare a variable with an initial value."""

    name: Token
    value: Expression


@dataclass(frozen=True)
class AssignmentStatement:
    """Replace the nearest visible binding after evaluating its value."""

    name: Token
    value: Expression


@dataclass(frozen=True)
class ShowStatement:
    """Display the value of an expression."""

    expression: Expression


@dataclass(frozen=True)
class IfStatement:
    """A boolean condition and two independently scoped branches."""

    keyword: Token
    condition: Expression
    then_branch: tuple["Statement", ...]
    else_branch: tuple["Statement", ...]


@dataclass(frozen=True)
class WhileStatement:
    """A repeatedly checked boolean condition with an iteration-local body."""

    keyword: Token
    condition: Expression
    body: tuple["Statement", ...]


Statement = LetStatement | AssignmentStatement | ShowStatement | IfStatement | WhileStatement


@dataclass(frozen=True)
class Program:
    """An ordered collection of statements."""

    statements: tuple[Statement, ...]
