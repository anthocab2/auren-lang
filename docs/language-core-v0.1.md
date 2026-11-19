# Auren language core v0.1

This milestone implements a numeric interpreter and CLI for `.aur` files.
Auren is a general-purpose language with a future focus on 2D games through
an existing library. Building a game engine is not a goal. Arcade and
pygame-ce remain candidates pending evaluation; neither is a dependency.

## Syntax

```text
program     = NEWLINE* (statement NEWLINE+)* statement? EOF
statement   = "let" IDENTIFIER "=" expression | "show" expression
expression  = term (("+" | "-") term)*
term        = unary (("*" | "/") unary)*
unary       = ("+" | "-") unary | primary
primary     = INTEGER | IDENTIFIER | "(" expression ")"
```

EOF above marks the end of input; it is not a source keyword. The last
statement may end at EOF instead of a newline. Blank lines are ignored.
`#` comments extend to the end of a line. CRLF and CR line endings are
normalized by the lexer. Empty files and comment-only files print nothing.

Keywords are English and case-sensitive. Names start with an ASCII letter
or underscore and continue with ASCII letters, digits, or underscores.
Integer literals contain ASCII digits only. Indentation has no meaning.
Parentheses group expressions; there are no multiline expressions.

Decimal literals, strings, bool/null values, reassignment, functions,
modules, conditions, loops, and graphics are not implemented.

## Values and Arithmetic

Values are Python-backed integers or floating-point results. Unary signs
have the highest precedence, followed by multiplication and division,
followed by addition and subtraction. Binary operators of equal precedence
associate left to right. The interpreter evaluates the existing AST,
visiting binary operands left to right without reparsing expressions.

| Source expression | Printed value |
| --- | --- |
| `2 + 3 * 4` | `14` |
| `(2 + 3) * 4` | `20` |
| `10 - 3 - 2` | `5` |
| `-5 * +2` | `-10` |
| `7 / 2` | `3.5` |
| `8 / 2` | `4.0` |
| `(7 / 2) * 2` | `7.0` |

Addition, subtraction, and multiplication of two integers preserve integer
values. Division always produces a float, including exact quotients.
Subsequent operations can combine these floats with integers. `show` uses
Python's numeric string representation and appends exactly one newline.
Floating-point arithmetic has the host Python float's precision and range;
there are no exact decimal or arbitrary-precision float guarantees.
If an operation raises a floating-point conversion overflow, Auren reports
a runtime error at its operator. Ordinary host float results, including
infinities from float arithmetic, retain Python's representation.

Python may limit conversion between integers and decimal text. An integer
literal exceeding that configured limit is a runtime error at the literal;
an oversized integer displayed by `show` is an error at its expression's
token (literal, name, or operator). Intermediate integer arithmetic is not
limited by that text conversion rule. Auren does not alter or disable the
host's conversion limits.

## Declarations and Execution

```text
let health = 100
let damage = 25
let remaining = health - damage
show remaining
```

`let` evaluates the initializer and declares the name in the program's
environment. A declaration can reference names declared earlier. The new
name is not visible in its own initializer. Reusing an already declared
name in the same run is an error, even if its initializer would fail too.
There is no reassignment or nested scope in this milestone.

Every run gets a fresh environment. No variables survive between programs,
repeated executions of one program, or runs on the same interpreter
instance, even after an error. Statements run in order. The first runtime
error stops execution; output already printed remains. Execution is not
transactional. Lexing and parsing finish before any statement executes.

## Errors and CLI

The CLI reads the requested path as UTF-8 without changing the working
directory. Relative paths are resolved against the caller's directory.

```bash
source .venv/bin/activate
PYTHONPATH=src python -m auren --help
PYTHONPATH=src python -m auren run examples/health.aur
```

Run these from the checkout root. Python 3.10 or newer is required. No
installed `auren` command is provided. The health example writes exactly
`75` and a newline to stdout, nothing to stderr, and exits with code 0.

Lexical, parser, and runtime errors include the path, a one-based line and
column, and a message on stderr. They return exit code 1 without a Python
traceback. For example, a file containing `show 7 / 0` reports:

```text
example.aur: Division by zero at line 1, column 8.
```

- An undefined variable points to the identifier where it is used.
- A duplicate declaration points to the repeated declaration's name.
- Division by zero, including a computed or floating-point zero, points
  to the division operator.

Missing files, directories, and invalid UTF-8 produce a readable input
error on stderr and exit code 1, without a fabricated source location.
Argument errors use argparse's help and nonzero exit status. `--help`
succeeds with code 0. Unexpected implementation errors are not broadly
suppressed. This interpreter is not a security sandbox or a resource
limiter for untrusted programs.

## Interpreter API and Verification

The interpreter consumes `Program` nodes independently of file access and
command-line arguments. An optional output stream supports embedding and
capturing output in tests:

```python
from io import StringIO
from auren.interpreter import Interpreter
from auren.lexer import tokenize
from auren.parser import Parser

output = StringIO()
program = Parser(tokenize("show 7 / 2")).parse()
Interpreter(output).run(program)
assert output.getvalue() == "3.5\n"
```

Expected execution failures raise `AurenRuntimeError`, with the offending
`token`, `line`, and `column`. Evaluation uses no `eval`, `exec`, source
translation, or shell. It has no third-party dependencies.

Execute the full test suite from the checkout root:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

Tests retain the lexer and parser suite, evaluate real source programs,
verify execution isolation and stopping behavior, and launch the actual
CLI with the tests' own Python interpreter. They check stdout, stderr,
exit status, diagnostics, UTF-8 input, and paths from other directories.
