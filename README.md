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
numbers, strings, booleans, null, reference lists, functions, conditionals, and loops.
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
- An abstract syntax tree and an interpreter for numbers, strings, booleans, null, and function values.
- Integer and decimal literals, string concatenation, arithmetic, parentheses, and unary signs.
- Strict boolean `and`, `or`, and `not`, with short-circuit evaluation.
- `let` declarations, reassignment, `show` output, and comparisons.
- Scoped `if/else/end` and `while/end` blocks.
- Top-level functions, positional parameters, calls, and early returns.
- Mutable reference lists, zero-based index reads/writes, and native `len`/`append`.
- An optional shared execution step budget and a call-depth limit (default 64).
- A CLI to execute UTF-8 source files, with controlled source and input errors.
- Automated lexer, parser, interpreter, and real CLI subprocess tests.

Auren executes programs with functions, null, conditionals, reassignment,
and while loops. It is not a complete language and cannot run games yet.
Dictionaries, modules, and graphics are not implemented. No performance
claims have been established.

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
- `#` starts a comment outside string literals. Blank lines, comments,
  and empty files are valid.
- `let name = expression` declares a variable for this program execution.
  Previous declarations can be referenced in later expressions. Redeclaring
  a name in the same scope is an error. `name = expression` updates the nearest
  existing visible declaration after the right-hand side succeeds; it cannot
  declare a new variable. If the right-hand side fails, the assignment does
  not write its result. Side effects from functions evaluated along the way
  remain; there is no rollback. Without such effects, the old value is unchanged.
- `show expression` prints one value and a newline; booleans print as `true` or
  `false` and null as `null`. Showing a function or list directly is an error.
- Numeric literals use ASCII digits: integers or decimals such as `0.5` and
  `100.0`. Exponents, `.5`, and `1.` are rejected. Signs remain unary operators.
  Names use ASCII letters, digits, and underscores and cannot start with a digit.
  Indentation has no meaning.
- Calls and list indexing share the tightest precedence and chain left to right,
  followed by unary `+` and `-`, then `*` and `/`,
  then `+` and `-`, comparisons, `not`, `and`, and finally `or`.
  Binary operators at the same precedence associate left to right;
  parentheses override precedence.
- Integer addition, subtraction, and multiplication produce integers.
  `/` is real division: `7 / 2` prints `3.5`; `8 / 2` prints `4.0`.
  Division results can participate in later calculations and retain float
  formatting (for example, `(7 / 2) * 2` prints `7.0`).
- Boolean literals are `true` and `false`; comparisons can be stored with `let`.
- Arithmetic binds before `==`, `!=`, `<`, `<=`, `>`, and `>=`.
  Unparenthesized comparison chains such as `1 < x < 10` are rejected.
- Ordering requires two numbers. Equality accepts two numbers, two strings,
  two booleans, or two null values. `null == null` is `true` and
  `null != null` is `false`.
  Mixing null with another type or booleans with numbers is an error.
  Strings cannot mix with other types in equality. Arithmetic requires numbers,
  except that `string + string` concatenates. Functions and lists never support equality.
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

Runtime errors inside functions add an Auren call chain (outermost call first)
with function names and call-site locations. Errors outside calls keep their
existing format; no Python implementation values or traceback are shown.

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

## Basic Values and Short-Circuit Logic

`examples/basic_values.aur`:

```text
let health = 100.0
let damage = 12.5
let remaining = health - damage
let label = "Knight"
show label + ": ready"
show remaining
show remaining > 0 and not (damage < 0)
```

```bash
PYTHONPATH=src python -m auren run examples/basic_values.aur
```

Exact output, with empty stderr and exit 0:

```text
Knight: ready
87.5
true
```

Decimals produce Python floats with the existing precision and display rules;
for example, `0.1 + 0.2` prints `0.30000000000000004`. Integers keep their
existing conversion limits and diagnostics.

Strings use double quotes, preserve Unicode, and accept only `\"`, `\\`,
`\n`, `\r`, and `\t` escapes. `show` prints their content without quotes and
adds a newline. Unknown escapes, unterminated literals, and physical newlines
inside literals are source errors. A `#` inside a string is ordinary content.
Only two strings can concatenate or compare with `==` / `!=`; strings do not
support ordering, other arithmetic, or implicit conversion. There is no
interpolation, indexing, method access, or multiline string syntax.

`and`, `or`, and repeated `not` require actual booleans, without truthiness.
`false and RHS` and `true or RHS` skip the right operand completely.
A non-boolean left operand fails before evaluating the right operand.
Otherwise the right operand must also be boolean. These operators add no
expression steps; only calls that actually execute consume invocation/body
steps. All source still has to parse, including skipped operands. Existing
scopes, isolated runs, and the absence of rollback remain unchanged.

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

## Functions, Returns, and Null

`examples/damage_function.aur`:

```text
function take_damage(health, damage)
    if damage < 0
        return health
    end
    return health - damage
end

let health = 100
health = take_damage(health, 25)
show health
```

```bash
PYTHONPATH=src python -m auren run examples/damage_function.aur
```

This prints exactly `75` followed by a newline, with empty stderr and exit 0.

Functions may be declared only at top level. A declaration registers its name
when executed; there is no hoisting. Functions and variables share a namespace.
Duplicate parameters are syntax errors. Only positional arguments are supported;
there are no defaults, named arguments, nested function declarations, or closures.

Calls can appear in expressions or as statements. A function can be aliased,
passed as an argument, or returned as a value. The callee is evaluated first,
then arguments exactly once from left to right; callable/arity validation follows
argument evaluation. Arity is exact. Every Auren call creates its own parameters and locals over
the current program's globals and native base scope, never its caller's locals.
Calls may recurse or invoke other functions already registered at that time.

`return expression` immediately leaves the call, including from inside an
`if` or `while`. Bare `return` and falling off the function body yield
`null`. Return outside a function is a syntax error. Null is not a condition,
number, or ordered value. Functions support neither arithmetic, ordering,
equality, nor direct `show`; these produce Auren errors.

Function declarations and executed returns count as instructions. A valid
invocation adds one step before body entry. A call statement also consumes its
ordinary instruction step; implicit return adds no return-instruction step.
All calls share the run's budget. For example, a declaration followed by
`show f()`, where `f` executes a single return, requires four steps.

The default maximum number of active calls is 64. It is checked before entering
a body and released on returns or errors. Embedding code may set
`Interpreter(max_call_depth=N)` with a positive integer; the CLI uses 64.
Auren does not change Python's recursion limit. New runs reset globals, active
calls, and the step budget. These limits do not make execution a sandbox.

## Lists and Inventory

`examples/inventory.aur`:

```text
let inventory = ["sword", "potion"]
append(inventory, "key")
inventory[1] = "shield"
let i = 0
while i < len(inventory)
    show inventory[i]
    i = i + 1
end
```

```bash
PYTHONPATH=src python -m auren run examples/inventory.aur
```

Exact output, with empty stderr and exit 0:

```text
sword
shield
key
```

`[]` and `[expression, ...]` create fresh lists; trailing commas are rejected.
Elements evaluate once from left to right and may have different types or
be nested lists. Assignment, arguments, and returns share the same reference.
Cycles are allowed. Lists do not support arithmetic, ordering, equality, or
direct `show`; neither contents nor host representations are rendered.

`xs[index]` reads a zero-based element. Only lists accept indexing and only
actual integers are valid indices; booleans, floats, negative indices, and
out-of-range indices are errors at the opening bracket. Calls and indices
chain left to right, as in `get_items()[0]` or `matrix[0][1]`. Strings, slices,
and named/key access are not supported.

`xs[index] = expression` evaluates the target, then the index, once each.
Both are validated before evaluating the RHS. It captures the target list
even if the index or RHS reassigns its name. The final write happens only
after a successful RHS; prior mutations and other effects are not rolled
back. Nested targets work the same way.

`len(list)` returns an integer length. `append(list, value)` mutates the list
and returns null. They have exact arities of one and two and explicit type
checks. These native function values can be aliased, passed, and returned.
They live in a separate base scope below globals: declarations and parameters
may shadow them, but assignment cannot change an original native binding.
Auren functions see their own locals, globals, then natives; caller locals
remain invisible. Every run restores the two original natives.

A valid native invocation consumes the existing invocation step and has no
Auren body or call-depth slot. Arguments evaluate before arity/type validation;
types are checked before charging the valid invocation. Native failures point
to the call's opening parenthesis and retain active Auren call chains. All
function operation restrictions also apply to natives. Dispatch is limited to
these two operations, without arbitrary Python access.

List literals and reads add no expression steps; calls inside them keep their
normal charges. An indexed write consumes one instruction. The inventory
example needs exactly 20 steps, including the final false condition's `len`
call. At 19 it keeps all three output lines and reports step exhaustion.
Short-circuited calls neither mutate a list nor consume invocation steps.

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
- `examples/damage_function.aur`: parameters, calls, and early return.
- `examples/basic_values.aur`: decimals, strings, and short-circuit logic.
- `examples/inventory.aur`: lists, indexed writes, and native operations.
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
scopes, conditionals, reassignment, loops, functions, null, decimal and string
literals, short-circuit logic, lists, indexed writes, protected natives,
step/depth limits, and real CLI processes.
Parsing source produces an AST; the interpreter evaluates that AST, and the CLI
executes UTF-8 source files. The health example prints `75` followed by a newline,
with empty stderr and exit code 0. This milestone adds no third-party dependencies.
2D games and graphics integration remain future work pending library evaluation.

Documentation review assisted by Codex; this note makes no claim about authorship of earlier code.
