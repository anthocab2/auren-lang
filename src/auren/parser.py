"""Parse Auren tokens into an abstract syntax tree."""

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


class ParserError(Exception):
    """Report invalid syntax with its source location."""


class Parser:
    """Read tokens using the first milestone's grammar."""

    def __init__(self, tokens: list[Token]):
        if not tokens or tokens[-1].type != TokenType.EOF:
            raise ValueError("Token stream must end with EOF.")

        if any(token.type == TokenType.EOF for token in tokens[:-1]):
            raise ValueError("EOF must appear only at the end.")

        self.tokens = tokens
        self.current = 0

    def parse(self) -> Program:
        """Parse all statements in the token stream."""

        statements = []

        while not self.check(TokenType.EOF):
            if self.match(TokenType.NEWLINE):
                continue

            statements.append(self.statement())

            if self.match(TokenType.NEWLINE):
                continue

            if not self.check(TokenType.EOF):
                raise self.error(
                    self.peek(),
                    "Expected a newline after the statement",
                )

        return Program(tuple(statements))

    def statement(self) -> Statement:
        """Recognize a declaration or output instruction."""

        if self.match(TokenType.LET):
            name = self.consume(
                TokenType.IDENTIFIER,
                "Expected a variable name after 'let'",
            )
            self.consume(
                TokenType.EQUAL,
                "Expected '=' after the variable name",
            )
            return LetStatement(name, self.expression())

        if self.match(TokenType.SHOW):
            return ShowStatement(self.expression())

        raise self.error(self.peek(), "Expected 'let' or 'show'")

    def expression(self) -> Expression:
        """Parse addition and subtraction."""

        expression = self.term()

        while self.match(TokenType.PLUS, TokenType.MINUS):
            operator = self.previous()
            right = self.term()
            expression = Binary(expression, operator, right)

        return expression

    def term(self) -> Expression:
        """Parse multiplication and division."""

        expression = self.unary()

        while self.match(TokenType.STAR, TokenType.SLASH):
            operator = self.previous()
            right = self.unary()
            expression = Binary(expression, operator, right)

        return expression

    def unary(self) -> Expression:
        """Parse unary signs, such as -5 or +10."""

        if self.match(TokenType.MINUS, TokenType.PLUS):
            operator = self.previous()
            return Unary(operator, self.unary())

        return self.primary()

    def primary(self) -> Expression:
        """Parse numbers, names, and parenthesized expressions."""

        if self.match(TokenType.NUMBER):
            return Number(self.previous())

        if self.match(TokenType.IDENTIFIER):
            return Variable(self.previous())

        if self.match(TokenType.LEFT_PAREN):
            expression = self.expression()
            self.consume(
                TokenType.RIGHT_PAREN,
                "Expected ')' after the expression",
            )
            return expression

        raise self.error(self.peek(), "Expected an expression")

    def match(self, *types: TokenType) -> bool:
        """Consume the current token if its type matches."""

        for token_type in types:
            if self.check(token_type):
                self.advance()
                return True

        return False

    def consume(self, token_type: TokenType, message: str) -> Token:
        """Require a token of the specified type."""

        if self.check(token_type):
            return self.advance()

        raise self.error(self.peek(), message)

    def check(self, token_type: TokenType) -> bool:
        """Check the current token without consuming it."""

        return self.peek().type == token_type

    def advance(self) -> Token:
        """Consume a token, keeping EOF as the final position."""

        token = self.peek()

        if token.type != TokenType.EOF:
            self.current += 1

        return token

    def peek(self) -> Token:
        """Return the current token."""

        return self.tokens[self.current]

    def previous(self) -> Token:
        """Return the most recently consumed token."""

        return self.tokens[self.current - 1]

    def error(self, token: Token, message: str) -> ParserError:
        """Build an error containing a line and column."""

        return ParserError(
            f"{message} at line {token.line}, column {token.column}."
        )
