"""Evaluate the numeric Auren AST independently of files and the CLI."""

import sys
from typing import TextIO

from auren.ast_nodes import (
    Binary,
    Expression,
    LetStatement,
    Number,
    Program,
    ShowStatement,
    Statement,
    Unary,
    Variable,
)
from auren.tokens import Token, TokenType


NumericValue = int | float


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

    def __init__(self, output: TextIO | None = None):
        self.output = output

    def run(self, program: Program) -> None:
        """Run statements in order, stopping at the first runtime error."""

        environment: dict[str, NumericValue] = {}
        output = self.output if self.output is not None else sys.stdout

        for statement in program.statements:
            self._execute(statement, environment, output)

    def _execute(
        self,
        statement: Statement,
        environment: dict[str, NumericValue],
        output: TextIO,
    ) -> None:
        if isinstance(statement, LetStatement):
            name = statement.name.lexeme
            if name in environment:
                raise AurenRuntimeError(
                    f"Variable {name!r} is already declared", statement.name
                )
            environment[name] = self._evaluate(statement.value, environment)
            return

        if isinstance(statement, ShowStatement):
            value = self._evaluate(statement.expression, environment)
            try:
                rendered = str(value)
            except ValueError:
                raise AurenRuntimeError(
                    "Integer result exceeds the output conversion limit",
                    self._location_token(statement.expression),
                ) from None
            print(rendered, file=output)
            return

        raise TypeError(f"Unsupported AST statement: {type(statement).__name__}")

    def _evaluate(
        self, expression: Expression, environment: dict[str, NumericValue]
    ) -> NumericValue:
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
            if expression.operator.type == TokenType.PLUS:
                return +operand
            if expression.operator.type == TokenType.MINUS:
                return -operand
            raise ValueError(f"Unsupported unary operator: {expression.operator}")

        if isinstance(expression, Binary):
            left = self._evaluate(expression.left, environment)
            right = self._evaluate(expression.right, environment)
            operator = expression.operator.type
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

        if isinstance(expression, Number):
            return expression.token
        if isinstance(expression, Variable):
            return expression.name
        if isinstance(expression, (Unary, Binary)):
            return expression.operator
        raise TypeError(f"Unsupported AST expression: {type(expression).__name__}")
