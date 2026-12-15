"""Evaluate the Auren AST independently of files and the CLI."""

from collections import ChainMap
from dataclasses import dataclass
import sys
from typing import TextIO

from auren.ast_nodes import (
    AssignmentStatement,
    Binary,
    Boolean,
    Call,
    CallStatement,
    FunctionStatement,
    Null,
    ReturnStatement,
    IfStatement,
    Index,
    IndexAssignmentStatement,
    ListLiteral,
    Expression,
    LetStatement,
    Number,
    Program,
    ShowStatement,
    String,
    Statement,
    Unary,
    Variable,
    WhileStatement,
)
from auren.tokens import Token, TokenType


@dataclass(frozen=True, eq=False, repr=False)
class FunctionValue:
    """A declaration as a value; never captures a caller or block environment."""

    declaration: FunctionStatement


@dataclass(frozen=True, eq=False, repr=False)
class NativeFunctionValue:
    """One of the explicitly supported natives, without arbitrary host access."""

    name: str
    arity: int


@dataclass(eq=False, repr=False)
class ListValue:
    """Mutable list identity; never compare or render its backing Python list."""

    items: list["Value"]


NumericValue = int | float
Value = NumericValue | str | bool | None | FunctionValue | NativeFunctionValue | ListValue


class _ReturnSignal(Exception):
    """Internal control flow, caught only by the active function invocation."""

    def __init__(self, value: Value):
        self.value = value


class AurenRuntimeError(Exception):
    """An execution error at a token in the user's source."""

    def __init__(self, message: str, token: Token):
        self.call_chain: tuple[tuple[str, Token], ...] = ()
        self.token = token
        self.line = token.line
        self.column = token.column
        super().__init__(
            f"{message} at line {self.line}, column {self.column}."
        )

    def __str__(self) -> str:
        message = super().__str__()
        if not self.call_chain:
            return message
        frames = "\n".join(
            f"  {name} at line {token.line}, column {token.column}."
            for name, token in self.call_chain
        )
        return message + "\nAuren call chain (outermost first):\n" + frames


class Interpreter:
    """Execute a parsed program with a fresh environment on every run."""

    def __init__(
        self, output: TextIO | None = None, max_steps: int | None = None,
        max_call_depth: int = 64,
    ):
        if max_steps is not None and (type(max_steps) is not int or max_steps <= 0):
            raise ValueError("max_steps must be a positive integer or None.")
        if type(max_call_depth) is not int or max_call_depth <= 0:
            raise ValueError("max_call_depth must be a positive integer.")
        self.output = output
        self.max_call_depth = max_call_depth
        self._call_stack: list[tuple[str, Token]] = []
        self._globals: dict[str, Value] = {}
        self._natives: dict[str, Value] = {}
        self.max_steps = max_steps
        self._steps_remaining = max_steps

    def run(self, program: Program) -> None:
        """Run statements in order, stopping at the first runtime error."""

        self._steps_remaining = self.max_steps
        self._call_stack = []
        self._globals = {}
        self._natives = {
            "len": NativeFunctionValue("len", 1),
            "append": NativeFunctionValue("append", 2),
        }
        environment: ChainMap[str, Value] = ChainMap(self._globals, self._natives)
        output = self.output if self.output is not None else sys.stdout
        self._output = output

        for statement in program.statements:
            self._execute(statement, environment, output)

    def _execute(
        self,
        statement: Statement,
        environment: ChainMap[str, Value],
        output: TextIO,
    ) -> None:
        self._consume_step(self._statement_token(statement))

        if isinstance(statement, FunctionStatement):
            name = statement.name.lexeme
            if name in environment.maps[0]:
                raise AurenRuntimeError(f"Name {name!r} is already declared", statement.name)
            environment[name] = FunctionValue(statement)
            return

        if isinstance(statement, ReturnStatement):
            value = None if statement.value is None else self._evaluate(statement.value, environment)
            raise _ReturnSignal(value)

        if isinstance(statement, CallStatement):
            self._evaluate(statement.expression, environment)
            return

        if isinstance(statement, IndexAssignmentStatement):
            target, index = self._resolve_index(statement.target, environment)
            value = self._evaluate(statement.value, environment)
            target.items[index] = value
            return

        if isinstance(statement, AssignmentStatement):
            name = statement.name.lexeme
            for scope in environment.maps:
                if name in scope:
                    if scope is self._natives:
                        raise AurenRuntimeError(
                            f"Cannot assign to native name {name!r}", statement.name
                        )
                    value = self._evaluate(statement.value, environment)
                    scope[name] = value
                    return
            raise AurenRuntimeError(f"Undefined variable {name!r}", statement.name)

        if isinstance(statement, LetStatement):
            name = statement.name.lexeme
            if name in environment.maps[0]:
                raise AurenRuntimeError(
                    f"Variable {name!r} is already declared", statement.name
                )
            environment[name] = self._evaluate(statement.value, environment)
            return

        if isinstance(statement, WhileStatement):
            while True:
                self._consume_step(statement.keyword)
                condition = self._evaluate(statement.condition, environment)
                if type(condition) is not bool:
                    raise AurenRuntimeError(
                        "While condition must be a boolean", statement.keyword
                    )
                if not condition:
                    return
                local = environment.new_child()
                for child in statement.body:
                    self._execute(child, local, output)

        if isinstance(statement, IfStatement):
            condition = self._evaluate(statement.condition, environment)
            if type(condition) is not bool:
                raise AurenRuntimeError(
                    "If condition must be a boolean", statement.keyword
                )
            branch = statement.then_branch if condition else statement.else_branch
            local = environment.new_child()
            for child in branch:
                self._execute(child, local, output)
            return

        if isinstance(statement, ShowStatement):
            value = self._evaluate(statement.expression, environment)
            if isinstance(value, ListValue):
                raise AurenRuntimeError(
                    "Cannot show a list value", self._location_token(statement.expression)
                )
            if isinstance(value, (FunctionValue, NativeFunctionValue)):
                raise AurenRuntimeError(
                    "Cannot show a function value", self._location_token(statement.expression)
                )
            try:
                if value is None:
                    rendered = "null"
                else:
                    rendered = str(value).lower() if type(value) is bool else str(value)
            except ValueError:
                raise AurenRuntimeError(
                    "Integer result exceeds the output conversion limit",
                    self._location_token(statement.expression),
                ) from None
            print(rendered, file=output)
            return

        raise TypeError(f"Unsupported AST statement: {type(statement).__name__}")

    def _consume_step(self, token: Token) -> None:
        """Charge the shared budget before performing a unit of work."""

        if self._steps_remaining is not None:
            if self._steps_remaining == 0:
                raise AurenRuntimeError("Step limit exceeded", token)
            self._steps_remaining -= 1

    @classmethod
    def _statement_token(cls, statement: Statement) -> Token:
        """Locate an instruction whose execution budget is exhausted."""

        if isinstance(statement, IndexAssignmentStatement):
            return statement.target.bracket
        if isinstance(statement, (LetStatement, AssignmentStatement, FunctionStatement)):
            return statement.name
        if isinstance(statement, (IfStatement, WhileStatement, ReturnStatement)):
            return statement.keyword
        if isinstance(statement, (ShowStatement, CallStatement)):
            return cls._location_token(statement.expression)
        raise TypeError(f"Unsupported AST statement: {type(statement).__name__}")

    def _evaluate(
        self, expression: Expression, environment: ChainMap[str, Value]
    ) -> Value:
        if isinstance(expression, ListLiteral):
            return ListValue([self._evaluate(item, environment) for item in expression.elements])

        if isinstance(expression, Index):
            target, index = self._resolve_index(expression, environment)
            return target.items[index]

        if isinstance(expression, Null):
            return None

        if isinstance(expression, Call):
            callee = self._evaluate(expression.callee, environment)
            arguments = [self._evaluate(arg, environment) for arg in expression.arguments]
            return self._invoke(callee, arguments, expression)

        if isinstance(expression, Boolean):
            return expression.token.type == TokenType.TRUE

        if isinstance(expression, String):
            # The lexer already validated delimiters and the five supported escapes.
            escapes = {'"': '"', "\\": "\\", "n": "\n", "r": "\r", "t": "\t"}
            content = expression.token.lexeme[1:-1]
            characters = []
            index = 0
            while index < len(content):
                character = content[index]
                if character == "\\":
                    index += 1
                    character = escapes[content[index]]
                characters.append(character)
                index += 1
            return "".join(characters)

        if isinstance(expression, Number):
            if "." in expression.token.lexeme:
                return float(expression.token.lexeme)
            try:
                return int(expression.token.lexeme)
            except ValueError:
                raise AurenRuntimeError(
                    "Integer literal exceeds the conversion limit", expression.token
                ) from None

        if isinstance(expression, Variable):
            name = expression.name.lexeme
            if name not in environment:
                raise AurenRuntimeError(
                    f"Undefined variable {name!r}", expression.name
                )
            return environment[name]

        if isinstance(expression, Unary):
            operand = self._evaluate(expression.operand, environment)
            if expression.operator.type == TokenType.NOT:
                if type(operand) is not bool:
                    raise AurenRuntimeError(
                        "Logical 'not' requires a boolean", expression.operator
                    )
                return not operand
            if type(operand) not in (int, float):
                raise AurenRuntimeError("Arithmetic requires numbers", expression.operator)
            if expression.operator.type == TokenType.PLUS:
                return +operand
            if expression.operator.type == TokenType.MINUS:
                return -operand
            raise ValueError(f"Unsupported unary operator: {expression.operator}")

        if isinstance(expression, Binary):
            left = self._evaluate(expression.left, environment)
            operator = expression.operator.type
            if operator in (TokenType.AND, TokenType.OR):
                if type(left) is not bool:
                    raise AurenRuntimeError(
                        f"Logical {expression.operator.lexeme!r} requires booleans",
                        expression.operator,
                    )
                if (operator == TokenType.AND and not left
                        or operator == TokenType.OR and left):
                    return left
                right = self._evaluate(expression.right, environment)
                if type(right) is not bool:
                    raise AurenRuntimeError(
                        f"Logical {expression.operator.lexeme!r} requires booleans",
                        expression.operator,
                    )
                return right
            right = self._evaluate(expression.right, environment)
            has_non_number = type(left) not in (int, float) or type(right) not in (int, float)
            if operator in (TokenType.EQUAL_EQUAL, TokenType.BANG_EQUAL):
                if isinstance(left, ListValue) or isinstance(right, ListValue):
                    raise AurenRuntimeError("Lists do not support equality", expression.operator)
                if (isinstance(left, (FunctionValue, NativeFunctionValue))
                        or isinstance(right, (FunctionValue, NativeFunctionValue))):
                    raise AurenRuntimeError("Functions do not support equality", expression.operator)
                if type(left) is str or type(right) is str:
                    if type(left) is not str or type(right) is not str:
                        raise AurenRuntimeError(
                            "String equality requires two strings", expression.operator
                        )
                    return left == right if operator == TokenType.EQUAL_EQUAL else left != right
                if left is None or right is None:
                    if left is not None or right is not None:
                        raise AurenRuntimeError(
                            "Null equality requires two null values", expression.operator
                        )
                    return operator == TokenType.EQUAL_EQUAL
                if (type(left) is bool) != (type(right) is bool):
                    raise AurenRuntimeError(
                        "Equality requires two numbers or two booleans", expression.operator
                    )
                return left == right if operator == TokenType.EQUAL_EQUAL else left != right
            if operator in (
                TokenType.LESS, TokenType.LESS_EQUAL,
                TokenType.GREATER, TokenType.GREATER_EQUAL,
            ):
                if has_non_number:
                    raise AurenRuntimeError("Ordering requires numbers", expression.operator)
                if operator == TokenType.LESS:
                    return left < right
                if operator == TokenType.LESS_EQUAL:
                    return left <= right
                if operator == TokenType.GREATER:
                    return left > right
                return left >= right
            if operator == TokenType.PLUS and type(left) is str and type(right) is str:
                return left + right
            if has_non_number:
                raise AurenRuntimeError("Arithmetic requires numbers", expression.operator)
            try:
                if operator == TokenType.PLUS:
                    return left + right
                if operator == TokenType.MINUS:
                    return left - right
                if operator == TokenType.STAR:
                    return left * right
                if operator == TokenType.SLASH:
                    if right == 0:
                        raise AurenRuntimeError(
                            "Division by zero", expression.operator
                        )
                    return left / right
            except OverflowError:
                raise AurenRuntimeError(
                    "Numeric operation exceeds the floating-point range",
                    expression.operator,
                ) from None
            raise ValueError(f"Unsupported binary operator: {expression.operator}")

        raise TypeError(f"Unsupported AST expression: {type(expression).__name__}")

    def _resolve_index(
        self, expression: Index, environment: ChainMap[str, Value]
    ) -> tuple[ListValue, int]:
        """Evaluate target then index once; validate before a write's RHS."""

        target = self._evaluate(expression.collection, environment)
        index = self._evaluate(expression.index, environment)
        if not isinstance(target, ListValue):
            raise AurenRuntimeError("Indexing requires a list", expression.bracket)
        if type(index) is not int:
            raise AurenRuntimeError("List index must be an integer", expression.bracket)
        if index < 0 or index >= len(target.items):
            raise AurenRuntimeError("List index out of range", expression.bracket)
        return target, index

    def _invoke_native(
        self, native: NativeFunctionValue, arguments: list[Value], token: Token
    ) -> Value:
        """Dispatch only len/append after ordinary argument and arity checks."""

        target = arguments[0]
        if not isinstance(target, ListValue):
            raise AurenRuntimeError(f"Native {native.name!r} requires a list", token)
        self._consume_step(token)
        if native.name == "len":
            return len(target.items)
        if native.name == "append":
            target.items.append(arguments[1])
            return None
        raise TypeError("Unsupported native function")

    def _invoke(self, callee: Value, arguments: list[Value], call: Call) -> Value:
        """Validate after evaluation, then dispatch a native or enter an Auren body."""

        if not isinstance(callee, (FunctionValue, NativeFunctionValue)):
            raise AurenRuntimeError("Value is not callable", call.paren)
        arity = (
            callee.arity if isinstance(callee, NativeFunctionValue)
            else len(callee.declaration.parameters)
        )
        if len(arguments) != arity:
            raise AurenRuntimeError(
                f"Expected {arity} arguments but got {len(arguments)}", call.paren
            )
        if isinstance(callee, NativeFunctionValue):
            return self._invoke_native(callee, arguments, call.paren)
        declaration = callee.declaration
        if len(self._call_stack) >= self.max_call_depth:
            raise AurenRuntimeError(
                f"Maximum call depth of {self.max_call_depth} exceeded", call.paren
            )
        self._consume_step(call.paren)
        local = {parameter.lexeme: value
                 for parameter, value in zip(declaration.parameters, arguments)}
        environment = ChainMap(local, self._globals, self._natives)
        self._call_stack.append((declaration.name.lexeme, call.paren))
        try:
            for statement in declaration.body:
                self._execute(statement, environment, self._output)
        except _ReturnSignal as returned:
            return returned.value
        except AurenRuntimeError as error:
            if not error.call_chain:
                error.call_chain = tuple(self._call_stack)
            raise
        except RecursionError:
            error = AurenRuntimeError("Host recursion limit reached during call", call.paren)
            error.call_chain = tuple(self._call_stack)
            raise error from None
        finally:
            self._call_stack.pop()
        return None

    @staticmethod
    def _location_token(expression: Expression) -> Token:
        """Locate a result that cannot be converted to output text."""

        if isinstance(expression, (ListLiteral, Index)):
            return expression.bracket
        if isinstance(expression, (Number, String, Boolean, Null)):
            return expression.token
        if isinstance(expression, Variable):
            return expression.name
        if isinstance(expression, Call):
            return expression.paren
        if isinstance(expression, (Unary, Binary)):
            return expression.operator
        raise TypeError(f"Unsupported AST expression: {type(expression).__name__}")
