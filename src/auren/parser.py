"""Parse Auren tokens into an abstract syntax tree."""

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
from auren.diagnostics import Detail, DiagnosticError, SourceLocation, diagnostic
from auren.tokens import Token, TokenType


COMPARISONS = (
    TokenType.EQUAL_EQUAL, TokenType.BANG_EQUAL,
    TokenType.LESS, TokenType.LESS_EQUAL,
    TokenType.GREATER, TokenType.GREATER_EQUAL,
)


class ParserError(DiagnosticError):
    """Report invalid syntax with its source location."""


class Parser:
    """Read arithmetic, comparisons, and keyword-delimited blocks."""

    def __init__(self, tokens: list[Token]):
        if not tokens or tokens[-1].type != TokenType.EOF:
            raise ValueError("Token stream must end with EOF.")

        if any(token.type == TokenType.EOF for token in tokens[:-1]):
            raise ValueError("EOF must appear only at the end.")

        self.tokens = tokens
        self.current = 0
        self.function_depth = 0

    def parse(self) -> Program:
        """Parse all statements in the token stream."""

        statements = []

        while not self.check(TokenType.EOF):
            if self.match(TokenType.NEWLINE):
                continue

            statements.append(self.statement(top_level=True))

            if self.match(TokenType.NEWLINE):
                continue

            if not self.check(TokenType.EOF):
                raise self.expected(TokenType.NEWLINE, "Expected a newline after the statement")

        return Program(tuple(statements))

    def statement(self, top_level: bool = False) -> Statement:
        """Recognize declarations, assignments, output, and control flow."""

        if self.match(TokenType.FUNCTION):
            if not top_level:
                raise self.error(
                    "AUR-PARSE-FUNCTION-NOT-TOP-LEVEL", self.previous(),
                    "Function declarations are only allowed at top level",
                )
            return self.function_statement()

        if self.match(TokenType.RETURN):
            keyword = self.previous()
            if not self.function_depth:
                raise self.error(
                    "AUR-PARSE-RETURN-OUTSIDE-FUNCTION", keyword,
                    "Return is only allowed inside a function",
                )
            value = None
            if self.peek().type not in (TokenType.NEWLINE, TokenType.EOF):
                value = self.expression()
            return ReturnStatement(keyword, value)

        if self.match(TokenType.WHILE):
            return self.while_statement()

        if (self.check(TokenType.IDENTIFIER)
                and self.tokens[self.current + 1].type == TokenType.EQUAL):
            name = self.advance()
            self.consume(TokenType.EQUAL, "Expected '=' after assignment name")
            return AssignmentStatement(name, self.expression())

        if self.match(TokenType.IF):
            return self.if_statement()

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

        if self.peek().type in (
            TokenType.IDENTIFIER, TokenType.LEFT_PAREN, TokenType.NUMBER,
            TokenType.TRUE, TokenType.FALSE, TokenType.NULL,
            TokenType.PLUS, TokenType.MINUS, TokenType.STRING, TokenType.NOT,
            TokenType.LEFT_BRACKET,
        ):
            start = self.peek()
            expression = self.expression()
            if self.match(TokenType.EQUAL):
                if not isinstance(expression, Index):
                    raise self.error(
                        "AUR-PARSE-INVALID-ASSIGNMENT-TARGET", self.previous(),
                        "Invalid assignment target",
                    )
                return IndexAssignmentStatement(expression, self.expression())
            if isinstance(expression, Call):
                return CallStatement(expression)
            if isinstance(expression, Variable):
                raise self.expected(TokenType.EQUAL, "Expected '=' after assignment name")
            raise self.error(
                "AUR-PARSE-EXPRESSION-STATEMENT", start,
                "Only calls may be used as expression statements",
            )

        raise self.error(
            "AUR-PARSE-EXPECTED-STATEMENT", self.peek(),
            "Expected 'let', 'show', 'if', 'while', 'function', 'return', an assignment, or a call",
            actual_token=self.peek().type.name,
        )

    def function_statement(self) -> FunctionStatement:
        """Parse a top-level declaration without defaults or duplicate parameters."""

        name = self.consume(TokenType.IDENTIFIER, "Expected a function name")
        self.consume(TokenType.LEFT_PAREN, "Expected '(' after function name")
        parameters = []
        names = set()
        if not self.check(TokenType.RIGHT_PAREN):
            while True:
                parameter = self.consume(TokenType.IDENTIFIER, "Expected a parameter name")
                if parameter.lexeme in names:
                    raise self.error(
                        "AUR-PARSE-DUPLICATE-PARAMETER", parameter,
                        f"Duplicate parameter {parameter.lexeme!r}",
                        name=parameter.lexeme,
                    )
                names.add(parameter.lexeme)
                parameters.append(parameter)
                if not self.match(TokenType.COMMA):
                    break
        self.consume(TokenType.RIGHT_PAREN, "Expected ')' after parameters")
        self.consume(TokenType.NEWLINE, "Expected a newline after function signature")
        self.function_depth += 1
        try:
            body = self.block()
        finally:
            self.function_depth -= 1
        self.consume(TokenType.END, "Expected 'end' after the function body")
        return FunctionStatement(name, tuple(parameters), body)

    def if_statement(self) -> IfStatement:
        """Parse if/else/end; indentation never delimits a block."""

        keyword = self.previous()
        condition = self.expression()
        self.consume(TokenType.NEWLINE, "Expected a newline after the if condition")
        then_branch = self.block()
        else_branch = ()
        if self.match(TokenType.ELSE):
            self.consume(TokenType.NEWLINE, "Expected a newline after 'else'")
            else_branch = self.block()
        self.consume(TokenType.END, "Expected 'end' after the if block")
        return IfStatement(keyword, condition, then_branch, else_branch)

    def while_statement(self) -> WhileStatement:
        """Parse a while body, including an empty body."""

        keyword = self.previous()
        condition = self.expression()
        self.consume(TokenType.NEWLINE, "Expected a newline after the while condition")
        body = self.block()
        self.consume(TokenType.END, "Expected 'end' after the while block")
        return WhileStatement(keyword, condition, body)

    def block(self) -> tuple[Statement, ...]:
        """Read complete lines until a branch delimiter or end of input."""

        statements = []
        while self.peek().type not in (TokenType.ELSE, TokenType.END, TokenType.EOF):
            if self.match(TokenType.NEWLINE):
                continue
            statements.append(self.statement())
            if self.match(TokenType.NEWLINE):
                continue
            if not self.check(TokenType.EOF):
                raise self.expected(TokenType.NEWLINE, "Expected a newline after the statement")
        return tuple(statements)

    def expression(self) -> Expression:
        """Parse logical operators below comparison precedence."""

        return self.logical_or()

    def logical_or(self) -> Expression:
        expression = self.logical_and()
        while self.match(TokenType.OR):
            operator = self.previous()
            expression = Binary(expression, operator, self.logical_and())
        return expression

    def logical_and(self) -> Expression:
        expression = self.logical_not()
        while self.match(TokenType.AND):
            operator = self.previous()
            expression = Binary(expression, operator, self.logical_not())
        return expression

    def logical_not(self) -> Expression:
        if self.match(TokenType.NOT):
            operator = self.previous()
            return Unary(operator, self.logical_not())
        return self.comparison()

    def comparison(self) -> Expression:
        """Parse at most one comparison, below arithmetic precedence."""

        expression = self.addition()
        if self.match(*COMPARISONS):
            operator = self.previous()
            expression = Binary(expression, operator, self.addition())
            if self.peek().type in COMPARISONS:
                raise self.error(
                    "AUR-PARSE-CHAINED-COMPARISON", self.peek(),
                    "Chained comparisons are not supported",
                )
        return expression

    def addition(self) -> Expression:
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

        return self.call()

    def call(self) -> Expression:
        """Calls and indexes share postfix precedence, chaining left to right."""

        expression = self.primary()
        while True:
            if self.match(TokenType.LEFT_PAREN):
                paren = self.previous()
                arguments = []
                if not self.check(TokenType.RIGHT_PAREN):
                    while True:
                        arguments.append(self.expression())
                        if not self.match(TokenType.COMMA):
                            break
                self.consume(TokenType.RIGHT_PAREN, "Expected ')' after arguments")
                expression = Call(expression, paren, tuple(arguments))
            elif self.match(TokenType.LEFT_BRACKET):
                bracket = self.previous()
                index = self.expression()
                self.consume(TokenType.RIGHT_BRACKET, "Expected ']' after index")
                expression = Index(expression, bracket, index)
            else:
                return expression

    def primary(self) -> Expression:
        """Parse numbers, names, and parenthesized expressions."""

        if self.match(TokenType.LEFT_BRACKET):
            bracket = self.previous()
            elements = []
            if not self.check(TokenType.RIGHT_BRACKET):
                while True:
                    elements.append(self.expression())
                    if not self.match(TokenType.COMMA):
                        break
            self.consume(TokenType.RIGHT_BRACKET, "Expected ']' after list elements")
            return ListLiteral(bracket, tuple(elements))

        if self.match(TokenType.NULL):
            return Null(self.previous())

        if self.match(TokenType.TRUE, TokenType.FALSE):
            return Boolean(self.previous())

        if self.match(TokenType.STRING):
            return String(self.previous())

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

        raise self.error(
            "AUR-PARSE-EXPECTED-EXPRESSION", self.peek(),
            "Expected an expression",
            actual_token=self.peek().type.name,
        )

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

        raise self.expected(token_type, message)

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

    def expected(self, token_type: TokenType, message: str) -> ParserError:
        token = self.peek()
        return self.error(
            "AUR-PARSE-EXPECTED-TOKEN", token, message,
            expected_tokens=(token_type.name,), actual_token=token.type.name,
        )

    @staticmethod
    def error(code: str, token: Token, message: str, **details: Detail) -> ParserError:
        return ParserError(diagnostic(code, message, SourceLocation.at(token), **details), token)
