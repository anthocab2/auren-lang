# Auren

An experimental programming language focused on readability,
implemented in Python, with a planned runtime for 2D games.

## Goal

Auren aims to provide general programming fundamentals and
tools for creating small 2D games without requiring Godot.

- Source file extension: `.aur`
- Keywords: English
- Interpreter: Python
- Future graphics runtime: pygame-ce

## Status

Project setup. The interpreter is not implemented yet.

All language examples below describe planned behavior.

## First Milestone

Execute programs containing numeric variables, arithmetic
expressions, parentheses, comments, and console output.

Proposed syntax:

```text
let health = 100
let damage = 25

show health - damage
```

Expected output:

```text
75
```

## Development Environment

From the repository directory, create a virtual environment:

```bash
python3 -m venv .venv
```

Activate it:

```bash
source .venv/bin/activate
```

Deactivate it:

```bash
deactivate
```

The virtual environment is local and must not be committed.

## Roadmap

1. Define the first milestone's syntax and execution rules.
2. Implement a lexer to recognize tokens.
3. Implement a parser to build the program structure.
4. Implement an interpreter and command-line interface.
5. Test valid programs and error cases.
6. Add conditions, loops, functions, and collections.
7. Build a small 2D runtime.
8. Create a playable demonstration written in Auren.

## Working Principles

- Explain each implementation step.
- Keep syntax clear and consistent.
- Build and verify features progressively.
- Keep the language core separate from graphics.
- Distinguish planned features from implemented features.
- Maintain documentation and version history.

## Author

Anthony Caban — [anthocab2](https://github.com/anthocab2)