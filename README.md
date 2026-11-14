# Auren

An experimental programming language focused on readability,
implemented in Python, with a planned runtime for 2D games.

## Goal

Build a language with general programming fundamentals and
tools for creating small 2D games without requiring Godot.

- Source file extension: `.aur`
- Keywords: English
- Implementation: Python
- Planned graphics runtime: pygame-ce

## Current Status

Implemented:

- Lexer with line and column tracking.
- Integer literals, identifiers, and comments.
- Tokens for arithmetic, parentheses, declarations, and output.
- Parser and abstract syntax tree.
- Arithmetic precedence and unary signs.
- Syntax errors with source locations.
- Automated lexer and parser tests.

The interpreter, command-line interface, and graphics runtime
are not implemented yet. Programs can be tokenized and parsed,
but they cannot be executed yet.

## Current Syntax

```text
let health = 100
let damage = 25

show health - damage
```

Supported syntax:

- Declarations: `let name = expression`
- Output: `show expression`
- Arithmetic: `+`, `-`, `*`, `/`
- Unary signs: `-5`, `+5`
- Grouping: `(2 + 3) * 4`
- Comments: `# comment`

Statements are separated by newlines.
The final statement does not require a trailing newline.

Names use ASCII letters, digits, and underscores, and cannot
start with a digit. Keywords are case-sensitive.

Numeric literals currently contain integer digits only.
Decimal literals and strings are not supported yet.

Indentation currently has no meaning. Block syntax will be
introduced with control flow.

Variable existence, duplicate declarations, and arithmetic
behavior will be specified and checked in the interpreter stage.

## Development Setup

Requires Python 3.10 or newer.

Create a virtual environment:

```bash
python3 -m venv .venv
```

Activate it:

```bash
source .venv/bin/activate
```

Run all tests from the repository root:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

Tests currently use Python's built-in unittest module.
No third-party dependencies are required for this stage.

## Project Layout

- `src/auren/tokens.py`: token definitions.
- `src/auren/lexer.py`: source text scanning.
- `src/auren/ast_nodes.py`: program structure.
- `src/auren/parser.py`: syntax analysis.
- `tests/`: automated tests.

## Next Milestones

1. Define runtime rules and implement the interpreter.
2. Add a command-line interface for `.aur` files.
3. Add conditions, loops, functions, and collections progressively.
4. Build a small 2D runtime.
5. Create a playable demonstration written in Auren.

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

The current lexer/parser stage uses the Python standard library. The test command above runs from a clean checkout without installing third-party packages. Parsing the sample syntax produces an AST; it does not execute the program.

Documentation review assisted by Codex; this note makes no claim about authorship of earlier code.
