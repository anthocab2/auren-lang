"""Structured Auren diagnostics. Rendering never inspects Python exception text."""

from dataclasses import dataclass
import json
from types import MappingProxyType
from typing import TypeAlias

from auren.tokens import Token, TokenType


Detail: TypeAlias = str | int | bool | None | tuple[str, ...]
Details: TypeAlias = tuple[tuple[str, Detail], ...]

# Each entry fixes both the phase and the complete set of public detail fields.
CATALOG = MappingProxyType({
    "AUR-IO-READ-FAILED": ("io", ("errno",)),
    "AUR-IO-INVALID-UTF8": ("io", ("encoding",)),
    "AUR-IO-WRITE-FAILED": ("io", ("errno",)),
    "AUR-LEX-INVALID-CHARACTER": ("lexer", ("character",)),
    "AUR-LEX-STRING-NEWLINE": ("lexer", ()),
    "AUR-LEX-STRING-ESCAPE": ("lexer", ("escape",)),
    "AUR-LEX-STRING-UNTERMINATED": ("lexer", ()),
    "AUR-LEX-DECIMAL-DIGITS": ("lexer", ()),
    "AUR-LEX-EXPONENT-UNSUPPORTED": ("lexer", ()),
    "AUR-PARSE-EXPECTED-TOKEN": ("parser", ("expected_tokens", "actual_token")),
    "AUR-PARSE-EXPECTED-EXPRESSION": ("parser", ("actual_token",)),
    "AUR-PARSE-EXPECTED-STATEMENT": ("parser", ("actual_token",)),
    "AUR-PARSE-INVALID-ASSIGNMENT-TARGET": ("parser", ()),
    "AUR-PARSE-EXPRESSION-STATEMENT": ("parser", ()),
    "AUR-PARSE-FUNCTION-NOT-TOP-LEVEL": ("parser", ()),
    "AUR-PARSE-RETURN-OUTSIDE-FUNCTION": ("parser", ()),
    "AUR-PARSE-DUPLICATE-PARAMETER": ("parser", ("name",)),
    "AUR-PARSE-CHAINED-COMPARISON": ("parser", ()),
    "AUR-RUN-UNDEFINED-NAME": ("runtime", ("name",)),
    "AUR-RUN-DUPLICATE-NAME": ("runtime", ("name",)),
    "AUR-RUN-PROTECTED-NAME": ("runtime", ("name",)),
    "AUR-RUN-NOT-CALLABLE": ("runtime", ("actual_type",)),
    "AUR-RUN-ARITY": ("runtime", ("expected_arity", "actual_arity")),
    "AUR-RUN-CONDITION-TYPE": ("runtime", ("construct", "actual_type")),
    "AUR-RUN-LOGICAL-TYPE": ("runtime", ("operator", "operand", "actual_type")),
    "AUR-RUN-ARITHMETIC-TYPE": ("runtime", ("operator", "operand_types")),
    "AUR-RUN-ORDERING-TYPE": ("runtime", ("operator", "operand_types")),
    "AUR-RUN-EQUALITY-TYPE": ("runtime", ("operator", "operand_types")),
    "AUR-RUN-EQUALITY-UNSUPPORTED": ("runtime", ("operator", "operand_types")),
    "AUR-RUN-SHOW-UNSUPPORTED": ("runtime", ("actual_type",)),
    "AUR-RUN-DIVISION-BY-ZERO": ("runtime", ()),
    "AUR-RUN-FLOAT-RANGE": ("runtime", ("operator",)),
    "AUR-RUN-INDEX-NOT-LIST": ("runtime", ("actual_type",)),
    "AUR-RUN-INDEX-TYPE": ("runtime", ("actual_type",)),
    "AUR-RUN-INDEX-RANGE": ("runtime", ("length",)),
    "AUR-RUN-NATIVE-TYPE": ("runtime", ("native", "argument", "expected_type", "actual_type")),
    "AUR-LIMIT-STEPS": ("limits", ("limit",)),
    "AUR-LIMIT-CALL-DEPTH": ("limits", ("limit",)),
    "AUR-LIMIT-HOST-RECURSION": ("limits", ("operation",)),
    "AUR-LIMIT-INTEGER-LITERAL": ("limits", ()),
    "AUR-LIMIT-INTEGER-OUTPUT": ("limits", ()),
    "AUR-INTERNAL-FAULT": ("internal", ()),
})

_TYPES = ("integer", "float", "string", "boolean", "null", "list", "function")
_CHOICES = {
    "actual_type": _TYPES, "expected_type": _TYPES,
    "construct": ("if", "while"), "operand": ("operand", "left", "right"),
    "actual_token": TokenType.__members__, "encoding": ("utf-8",),
    "native": ("len", "append"),
    "operation": ("tokenize", "parse", "interpret", "call"),
    "operator": ("not", "and", "or", "+", "-", "*", "/", "<", "<=", ">", ">=", "==", "!="),
}


@dataclass(frozen=True, slots=True)
class SourceLocation:
    line: int
    column: int

    def __post_init__(self) -> None:
        if any(type(n) is not int or n < 1 for n in (self.line, self.column)):
            raise ValueError("Source coordinates must be positive integers")

    @classmethod
    def at(cls, token: Token) -> "SourceLocation":
        return cls(token.line, token.column)


@dataclass(frozen=True, slots=True)
class CallFrame:
    function: str
    token: Token

    def __post_init__(self) -> None:
        if type(self.function) is not str or not self.function or type(self.token) is not Token:
            raise ValueError("A frame requires a function name and call token")
        if type(self.token.lexeme) is not str or type(self.token.type) is not TokenType:
            raise ValueError("Invalid call token")
        SourceLocation.at(self.token)


def _valid_detail(key: str, value: Detail) -> bool:
    if key in ("character", "escape"):
        return type(value) is str and len(value) == 1
    if key == "errno":
        return value is None or type(value) is int
    if key in ("expected_arity", "actual_arity", "length", "limit", "argument"):
        minimum = 1 if key in ("limit", "argument") else 0
        return type(value) is int and value >= minimum
    if key in ("operand_types", "expected_tokens"):
        if type(value) is not tuple or not value:
            return False
        if key == "operand_types" and len(value) > 2:
            return False
        valid = _TYPES if key == "operand_types" else TokenType.__members__
        return all(type(v) is str and v in valid for v in value)
    return (type(value) is str and bool(value)
            and (key not in _CHOICES or value in _CHOICES[key]))


@dataclass(frozen=True, slots=True)
class Diagnostic:
    code: str
    phase: str
    message: str
    location: SourceLocation | None = None
    details: Details = ()
    call_chain: tuple[CallFrame, ...] = ()
    severity: str = "error"

    def __post_init__(self) -> None:
        if type(self.code) is not str or self.code not in CATALOG:
            raise ValueError("Unknown diagnostic code")
        phase, fields = CATALOG[self.code]
        if type(self.phase) is not str or self.phase != phase:
            raise ValueError("Diagnostic phase does not match code")
        if type(self.severity) is not str or self.severity != "error":
            raise ValueError("Only error diagnostics are supported")
        if type(self.message) is not str or not self.message:
            raise ValueError("A diagnostic requires a message")
        if self.location is not None and type(self.location) is not SourceLocation:
            raise ValueError("Invalid diagnostic location")
        if type(self.call_chain) is not tuple or any(type(f) is not CallFrame for f in self.call_chain):
            raise ValueError("Invalid diagnostic call chain")
        if type(self.details) is not tuple or len(self.details) != len(fields):
            raise ValueError("Wrong details for diagnostic code")
        seen = set()
        for item in self.details:
            if type(item) is not tuple or len(item) != 2:
                raise ValueError("Expected a detail pair")
            key, value = item
            if type(key) is not str or key not in fields or key in seen or not _valid_detail(key, value):
                raise ValueError("Invalid or duplicate diagnostic detail")
            seen.add(key)


def diagnostic(code: str, message: str, location: SourceLocation | None = None,
               **details: Detail) -> Diagnostic:
    """Use the catalog at the failure site, never the wording of the message."""
    phase, _ = CATALOG[code]
    return Diagnostic(code, phase, message, location, tuple(details.items()))


def render_call_chain(frames: tuple[CallFrame, ...]) -> str:
    if not frames:
        return ""
    rows = [f"  {f.function} at line {f.token.line}, column {f.token.column}." for f in frames]
    return "\nAuren call chain (outermost first):\n" + "\n".join(rows)


def render_human(d: Diagnostic, path: str | None = None) -> str:
    text = d.message
    if d.location is not None:
        text += f" at line {d.location.line}, column {d.location.column}."
    text += render_call_chain(d.call_chain)
    return text if path is None else f"{path}: {text}"


def render_json(d: Diagnostic, path: str) -> str:
    """Return one v1 record. Only the CLI appends the line terminator."""
    record = {
        "code": d.code, "phase": d.phase, "severity": d.severity,
        "message": d.message, "path": path,
        "location": None if d.location is None else {
            "line": d.location.line, "column": d.location.column,
        },
        "details": dict(sorted(d.details)),
        "call_chain": [
            {"function": frame.function,
             "location": {"line": frame.token.line, "column": frame.token.column}}
            for frame in d.call_chain
        ],
    }
    return json.dumps({"schema_version": 1, "diagnostics": [record]},
                      ensure_ascii=True, allow_nan=False, separators=(",", ":"))


class DiagnosticError(Exception):
    """Share source metadata while keeping the original exception import paths."""

    def __init__(self, message: str | Diagnostic, token: Token | None = None):
        self.token = token
        self.diagnostic = message if isinstance(message, Diagnostic) else None
        location = self.diagnostic.location if self.diagnostic else (
            SourceLocation.at(token) if token is not None else None
        )
        self.line = location.line if location else None
        self.column = location.column if location else None
        if self.diagnostic:
            message = render_human(self.diagnostic)
        elif location:
            message = f"{message} at line {location.line}, column {location.column}."
        super().__init__(message)
