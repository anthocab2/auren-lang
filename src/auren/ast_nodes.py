"""Abstract syntax tree nodes for Auren."""

from dataclasses import dataclass

from auren.tokens import Token


@dataclass(frozen=True)
class Number:
    """A numeric literal."""

    token: Token


@dataclass(frozen=True)
class String:
    """A quoted literal retaining its original source token."""

    token: Token


@dataclass(frozen=True)
class Boolean:
    """A true or false literal."""

    token: Token


@dataclass(frozen=True)
class Null:
    """The null literal."""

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


@dataclass(frozen=True)
class Call:
    """A callee and arguments, evaluated once in source order."""

    callee: "Expression"
    paren: Token
    arguments: tuple["Expression", ...]


@dataclass(frozen=True)
class ListLiteral:
    """Elements evaluated into a fresh list, in source order."""

    bracket: Token
    elements: tuple["Expression", ...]


@dataclass(frozen=True)
class Index:
    """A zero-based list access at its opening bracket."""

    collection: "Expression"
    bracket: Token
    index: "Expression"


Expression = (
    Number | String | Boolean | Null | Variable | Unary | Binary | Call | ListLiteral | Index
)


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
class IndexAssignmentStatement:
    """Write to a captured list/index after successful RHS evaluation."""

    target: Index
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


@dataclass(frozen=True)
class FunctionStatement:
    """A top-level function declaration, registered when executed."""

    name: Token
    parameters: tuple[Token, ...]
    body: tuple["Statement", ...]


@dataclass(frozen=True)
class ReturnStatement:
    """An immediate function return, optionally with a value."""

    keyword: Token
    value: Expression | None


@dataclass(frozen=True)
class CallStatement:
    """A call whose result is discarded."""

    expression: Call


Statement = (
    LetStatement | AssignmentStatement | ShowStatement | IfStatement | WhileStatement
    | FunctionStatement | ReturnStatement | CallStatement | IndexAssignmentStatement
)


@dataclass(frozen=True)
class Program:
    """An ordered collection of statements."""

    statements: tuple[Statement, ...]
