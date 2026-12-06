"""Evaluate the Auren AST independently of files and the CLI."""

from collections import ChainMap
import sys
from typing import TextIO

from auren.ast_nodes import (
    AssignmentStatement,
    Binary,
    Boolean,
    IfStatement,
    Expression,
    LetStatement,
    Number,
    Program,
    ShowStatement,
    Statement,
    Unary,
    Variable,
    WhileStatement,
)
from auren.tokens import Token, TokenType


NumericValue = int | float
Value = NumericValue | bool


class AurenRuntimeError(Exception):
    """An execution error at a token in the user's source."""

    def __init__(self, message: str, token: Token):
        self.token = token
        self.line = token.line
        self.column = token.column
        super().__init__(
            f"{message} at line {self.line}, column {self.column}."
        )


class Interpreter:
    """Execute a parsed program with a fresh environment on every run."""

    def __init__(
        self, output: TextIO | None = None, max_steps: int | None = None
    ):
        if max_steps is not None and (type(max_steps) is not int or max_steps <= 0):
            raise ValueError("max_steps must be a positive integer or None.")
        self.output = output
        self.max_steps = max_steps
        self._steps_remaining = max_steps

    def run(self, program: Program) -> None:
        """Run statements in order, stopping at the first runtime error."""

        self._steps_remaining = self.max_steps
        environment: ChainMap[str, Value] = ChainMap({})
        output = self.output if self.output is not None else sys.stdout

        for statement in program.statements:
            self._execute(statement, environment, output)

    def _execute(
        self,
        statement: Statement,
        environment: ChainMap[str, Value],
        output: TextIO,
    ) -> None:
        self._consume_step(self._statement_token(statement))

        if isinstance(statement, AssignmentStatement):
            name = statement.name.lexeme
            for scope in environment.maps:
                if name in scope:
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
            try:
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

        if isinstance(statement, (LetStatement, AssignmentStatement)):
            return statement.name
        if isinstance(statement, (IfStatement, WhileStatement)):
            return statement.keyword
        if isinstance(statement, ShowStatement):
            return cls._location_token(statement.expression)
        raise TypeError(f"Unsupported AST statement: {type(statement).__name__}")

    def _evaluate(
        self, expression: Expression, environment: ChainMap[str, Value]
    ) -> Value:
        if isinstance(expression, Boolean):
            return expression.token.type == TokenType.TRUE

        if isinstance(expression, Number):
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
            if type(operand) is bool:
                raise AurenRuntimeError("Arithmetic requires numbers", expression.operator)
            if expression.operator.type == TokenType.PLUS:
                return +operand
            if expression.operator.type == TokenType.MINUS:
                return -operand
            raise ValueError(f"Unsupported unary operator: {expression.operator}")

        if isinstance(expression, Binary):
            left = self._evaluate(expression.left, environment)
            right = self._evaluate(expression.right, environment)
            operator = expression.operator.type
            has_boolean = type(left) is bool or type(right) is bool
            if operator in (TokenType.EQUAL_EQUAL, TokenType.BANG_EQUAL):
                if (type(left) is bool) != (type(right) is bool):
                    raise AurenRuntimeError(
                        "Equality requires two numbers or two booleans", expression.operator
                    )
                return left == right if operator == TokenType.EQUAL_EQUAL else left != right
            if operator in (
                TokenType.LESS, TokenType.LESS_EQUAL,
                TokenType.GREATER, TokenType.GREATER_EQUAL,
            ):
                if has_boolean:
                    raise AurenRuntimeError("Ordering requires numbers", expression.operator)
                if operator == TokenType.LESS:
                    return left < right
                if operator == TokenType.LESS_EQUAL:
                    return left <= right
                if operator == TokenType.GREATER:
                    return left > right
                return left >= right
            if has_boolean:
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

    @staticmethod
    def _location_token(expression: Expression) -> Token:
        """Locate a result that cannot be converted to output text."""

        if isinstance(expression, (Number, Boolean)):
            return expression.token
        if isinstance(expression, Variable):
            return expression.name
        if isinstance(expression, (Unary, Binary)):
            return expression.operator
        raise TypeError(f"Unsupported AST expression: {type(expression).__name__}")
