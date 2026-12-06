# Auren

An experimental general-purpose programming language focused on readability,
implemented in Python. Its future specialization is 2D game programming
through an existing library. Auren is not a project to build its own game engine.

- Source file extension: `.aur`
- Keywords: English, case-sensitive
- Implementation: Python 3.10 or newer
- Dependencies for the current language core: Python standard library only

## See it run

The CLI runs source through a lexer, parser/AST, and an interpreter for
numbers, booleans, conditionals, and loops.
From the checkout root, with Python 3.10 or newer available as `python`:

**Linux / macOS**

```bash
PYTHONPATH=src python -m auren run examples/health.aur
```

**Windows PowerShell**

```powershell
$env:PYTHONPATH = "src"
python -m auren run examples/health.aur
```

Output:

```text
75
```

No package installation, service, credentials, or existing virtual environment
is required for this example. Use `python3` instead if that is your Python
3.10+ command. Graphics and 2D games are future work.

## Current Status

Implemented:

- Lexer and parser with line and column diagnostics.
- An abstract syntax tree and an interpreter for numbers and booleans.
- Integer literals, variables, arithmetic, parentheses, and unary signs.
- `let` declarations, reassignment, `show` output, and comparisons.
- Scoped `if/else/end` and `while/end` blocks.
- An optional interpreter-managed execution step budget.
- A CLI to execute UTF-8 source files, with controlled source and input errors.
- Automated lexer, parser, interpreter, and real CLI subprocess tests.

Auren executes numeric and boolean programs with conditionals, reassignment,
and while loops. It is not a complete language and cannot run games yet.
Functions, collections, decimal literals, strings, null values, modules, and
graphics are not implemented. No performance claims have been established.

## Run a Program

From the checkout root, use the command for your shell in [See it run](#see-it-run).
If you already use a virtual environment, activate it first. For Linux / macOS:

```bash
PYTHONPATH=src python -m auren run examples/health.aur
```

The example contains:

```text
let health = 100
let damage = 25

show health - damage
```

It prints `75` followed by a newline, leaves stderr empty, and exits with code 0.

Help:

```bash
PYTHONPATH=src python -m auren --help
```

There is no installed `auren` command at this stage; use `python -m auren`
with `PYTHONPATH=src`. File paths are relative to the caller's current working
directory, or may be absolute. The CLI does not change that directory.

## Language Core

- Statements are separated by newlines; a final newline is optional.
- `#` starts a comment. Blank lines, comments, and empty files are valid.
- `let name = expression` declares a variable for this program execution.
  Previous declarations can be referenced in later expressions. Redeclaring
  a name in the same scope is an error. `name = expression` updates the nearest
  existing visible declaration after the right-hand side succeeds; it cannot
  declare a new variable. A failed right-hand side leaves the old value intact.
- `show expression` prints one value and a newline; booleans print as `true` or `false`.
- Numeric literals contain integer digits only. Names use ASCII letters, digits,
  and underscores and cannot start with a digit. Indentation has no meaning.
- Unary `+` and `-` bind most tightly, then `*` and `/`, then `+` and `-`.
  Binary operators at the same precedence associate left to right;
  parentheses override precedence.
- Integer addition, subtraction, and multiplication produce integers.
  `/` is real division: `7 / 2` prints `3.5`; `8 / 2` prints `4.0`.
  Division results can participate in later calculations and retain float
  formatting (for example, `(7 / 2) * 2` prints `7.0`).
- Boolean literals are `true` and `false`; comparisons can be stored with `let`.
- Arithmetic binds before `==`, `!=`, `<`, `<=`, `>`, and `>=`.
  Unparenthesized comparison chains such as `1 < x < 10` are rejected.
- Ordering requires two numbers. Equality requires two numbers or two booleans.
  Boolean/number mixtures are errors; booleans cannot participate in arithmetic.
- `if` requires a boolean and executes only the selected branch. `else` is
  optional; `end` closes each block. Nesting is supported; indentation is visual.
- Each branch has a local scope: it can read and shadow outer names, but its
  declarations do not escape the branch. A shadowing initializer reads the outer
  binding before declaring the local name.
- `while expression` repeats until its strictly boolean condition becomes
  false. The condition is reevaluated before each iteration, and `end` closes
  the loop. Empty bodies and nested `if`/`while` blocks are supported.
- Each iteration has a fresh local scope. Its `let` declarations do not escape;
  assignments can update the closest visible outer binding.
- Every execution starts with a fresh variable environment and step counter,
  including when an `Interpreter` instance is reused after success or failure.

Source errors include the file path, line, column, and message on stderr
and produce a nonzero exit code. Undefined names point to the use, duplicate
declarations to the repeated name, and division by zero to the `/` operator.
Reading a missing file, a directory, or invalid UTF-8 produces an input
error without an invented source location. Runtime errors stop remaining
statements; previously printed output is retained. Execution is not
transactional. The interpreter is not a security sandbox.

See [the core specification](docs/language-core-v0.1.md) for the grammar,
numeric semantics, and interpreter API. Python's integer string conversion
limits and exceptions from floating-point conversion are reported as source
errors; no host conversion limits are disabled.

## Conditional Example

`examples/health_check.aur`:

```text
let health = 100
let damage = 25

if health - damage <= 0
    show false
else
    show true
end
```

```bash
PYTHONPATH=src python -m auren run examples/health_check.aur
```

This prints exactly `true` followed by a newline. Changing damage to 100
prints `false` followed by a newline. Both executions leave stderr empty
and exit with code 0. The original health example still prints `75`.

## While Example and Step Budget

`examples/health_loop.aur`:

```text
let health = 100
let damage = 25
while health > 0
    health = health - damage
    show health
end
```

```bash
PYTHONPATH=src python -m auren run examples/health_loop.aur
PYTHONPATH=src python -m auren run examples/health_loop.aur --max-steps 16
```

Both print exactly four lines: `75`, `50`, `25`, and `0`, each followed
by a newline, with empty stderr and exit code 0.
`--max-steps N` is optional and requires a positive integer. By default there
is no limit. The shared interpreter budget charges one step before each
instruction and another before every `while` condition check, including its
final false check. A `while` instruction itself is charged once on entry.
The example uses 16 steps: two declarations, one loop entry, five condition
checks, four assignments, and four output instructions.

An exhausted budget reports an Auren error with source location, preserves
previous output, and exits nonzero. Even an empty `while true` is stopped
when a budget is supplied. The counter resets on every run, including after
errors. This budget does not fully limit CPU or memory, cannot preempt a
single expression or output operation, and does not make Auren a sandbox.

## Development Setup and Tests

Requires Python 3.10 or newer. A virtual environment is optional; create one
with `python -m venv .venv` if desired, or reuse an existing environment.
No third-party packages are required.

From the checkout root:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

In PowerShell, set `$env:PYTHONPATH = "src"` and run
`python -m unittest discover -s tests -v`.

## Project Layout

- `src/auren/tokens.py`: token definitions.
- `src/auren/lexer.py`: source text scanning.
- `src/auren/ast_nodes.py`: program structure.
- `src/auren/parser.py`: syntax analysis.
- `src/auren/interpreter.py`: typed AST evaluation, branch scopes, and isolated runs.
- `src/auren/cli.py` and `__main__.py`: CLI and module entry point.
- `examples/health.aur`: executable numeric example.
- `examples/health_loop.aur`: reassignment and while-loop example.
- `tests/`: automated tests using Python's built-in `unittest`.

## Future Work

Further language features and 2D library integration require separate work.
Arcade and pygame-ce are candidates pending evaluation, not dependencies
selected or installed for this milestone. Graphics, physics, scenes,
editors, and game-engine integration are outside the current core.

## Working Principles

- Explain each implementation step.
- Keep syntax clear and consistent.
- Verify features before expanding the language.
- Keep the language core separate from graphics.
- Distinguish implemented features from planned features.
- Maintain documentation and version history.

## Author

Anthony Caban — [anthocab2](https://github.com/anthocab2)

## Reproducibility and attribution

The lexer, parser, interpreter, and CLI use the Python standard library.
Execution and test commands are in [See it run](#see-it-run) and
[Development Setup and Tests](#development-setup-and-tests).

The tests cover lexing, parsing, numeric and boolean interpretation, branch
scopes, conditionals, reassignment, loops, step budgets, and real CLI processes.
Parsing source produces an AST; the interpreter evaluates that AST, and the CLI
executes UTF-8 source files. The health example prints `75` followed by a newline,
with empty stderr and exit code 0. This milestone adds no third-party dependencies.
2D games and graphics integration remain future work pending library evaluation.

Documentation review assisted by Codex; this note makes no claim about authorship of earlier code.
