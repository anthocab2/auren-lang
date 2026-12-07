# Auren language core v0.1

The core implements an interpreter for basic values and a CLI for `.aur`
files. AUR-002 added scoped conditionals; AUR-003 added reassignment, while
loops, and an optional shared execution step budget. AUR-004 added top-level
functions, calls, parameters, returns, null, and call-depth diagnostics.
AUR-005 adds decimal and string literals, string operations, and strictly
boolean short-circuit logic.
Auren is a general-purpose language with a future focus on 2D games through
an existing library. Building a game engine is not a goal. Arcade and
pygame-ce remain candidates pending evaluation; neither is a dependency.

## Syntax

```text
program     = NEWLINE* (top_level NEWLINE+)* top_level? EOF
top_level   = statement | function
statement   = "let" IDENTIFIER "=" expression | assignment | "show" expression
            | conditional | loop | "return" expression? | call_statement
function    = "function" IDENTIFIER "(" parameters? ")" NEWLINE block "end"
parameters  = IDENTIFIER ("," IDENTIFIER)*
assignment  = IDENTIFIER "=" expression
conditional = "if" expression NEWLINE block ("else" NEWLINE block)? "end"
loop        = "while" expression NEWLINE block "end"
block       = NEWLINE* (statement NEWLINE+)*
expression  = disjunction
disjunction = conjunction ("or" conjunction)*
conjunction = negation ("and" negation)*
negation    = "not" negation | comparison_expression
comparison_expression = addition (comparison addition)?
comparison  = "==" | "!=" | "<" | "<=" | ">" | ">="
addition    = term (("+" | "-") term)*
term        = unary (("*" | "/") unary)*
unary       = ("+" | "-") unary | call
call        = primary ("(" arguments? ")")*
call_statement = primary ("(" arguments? ")")+
arguments   = expression ("," expression)*
primary     = NUMBER | STRING | "true" | "false" | "null" | IDENTIFIER | "(" expression ")"
NUMBER      = DIGIT+ ("." DIGIT+)?
DIGIT       = "0" | "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9"
```

EOF above marks the end of input; it is not a source keyword. The last
statement may end at EOF instead of a newline. Blank lines are ignored.
Outside string literals, `#` comments extend to the end of a line. CRLF and
CR line endings are normalized by the lexer. Empty files and comment-only files print nothing.

Keywords are English and case-sensitive. Names start with an ASCII letter
or underscore and continue with ASCII letters, digits, or underscores.
Numeric literals contain ASCII digits only, optionally with a point between
nonempty digit sequences. Indentation has no meaning.
Parentheses group expressions; there are no multiline expressions.

The `if`/`while` condition, `else`, and statements inside a block must end
with a newline.
An `end` that closes the final top-level statement may end at EOF. Blocks may
be empty. Both branches must be syntactically valid even when one is not selected.

Function declarations are accepted only directly in the program, not within
any block. A `return` statement is accepted only inside a function body,
including that function's nested if/while blocks. Signatures, return statements,
and call statements follow the same newline rules as other statements.
Defaults, named arguments, trailing commas, and multiline expressions are not
supported. Modules and graphics are not implemented.
Assignment remains a statement, never an expression; `show x = 1` and
`x = y = 1` are syntax errors.

## Values and Arithmetic

Values are integers, floats, strings, booleans, null, or function values.
Boolean literals are `true` and `false`; the null literal is `null`.
Despite Python's bool/int relationship, Auren treats booleans as a separate
type and never coerces them to numbers. Calls have the highest precedence,
followed by unary signs, then multiplication and division,
followed by addition and subtraction, comparisons, `not`, `and`, and `or`
(from tightest to loosest). Arithmetic and binary logical operators of equal
precedence associate left to right. Comparisons never chain. The interpreter
evaluates the existing AST, visiting selected operands left to right without
reparsing expressions.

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
Subsequent operations can combine these floats with integers. Decimal literals
such as `0.5`, `12.5`, and `100.0` also produce floats. A sign remains a unary
operator. `.5`, `1.`, exponents (`1e2`, `1.0E-2`), and extra decimal points
are rejected. Float conversion and arithmetic use host float precision and
range, including rounded results, underflow, and infinity. For example,
`0.1 + 0.2` prints `0.30000000000000004`; `100.0 - 12.5` prints `87.5`.
There is no decimal-exact numeric type. `show` uses
Python's numeric string representation for numbers, lowercase `true` or `false`
for booleans and `null` for null, and appends exactly one newline.
Showing a function value is an Auren error; no Python representation is emitted.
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

## Strings

A string is delimited by double quotes and may contain Unicode characters.
Its token retains the original lexeme, including quotes and escape spellings,
and the opening quote's one-based line/column. Columns count source characters,
including backslashes; escape decoding does not change later token positions.
Unicode content is preserved without normalization.

The only escapes are:

| Source escape | Decoded content |
| --- | --- |
| `\"` | Double quote |
| `\\` | Backslash |
| `\n` | Line feed |
| `\r` | Carriage return |
| `\t` | Tab |

An unknown escape reports the backslash location. An unterminated string,
including a trailing backslash at EOF, reports its opening quote. Physical
LF, CRLF, and CR line endings inside a literal are rejected, even following
a backslash; the diagnostic points to the newline (after normalizing line
endings). Escaped `\n` and `\r` are content, not physical source line breaks.
`#` inside a literal is content, not a comment.

`show` prints the decoded content without quotes and appends one newline;
embedded escaped line endings and tabs are preserved. Two strings support
concatenation with `+` and content equality/inequality with `==` and `!=`.
There is no implicit conversion. A string mixed with a number, boolean, null,
or function in these operations is an error. Strings support no ordering,
unary signs, other arithmetic, interpolation, indexing, methods, or multiline
literals. String values can be stored, reassigned, passed to functions, and
returned using the existing binding and call rules.

## Boolean Logic and Short Circuit

Precedence from lowest to highest is `or`, `and`, `not`, comparisons,
addition/subtraction, multiplication/division, unary signs, and calls.
`not` can repeat: `not not true` is `true`. Thus `not 1 < 2` means
`not (1 < 2)`, and `true or false and false` is `true`.
Comparison chains remain syntax errors, including inside logical expressions.

All three operators require actual booleans; numbers, strings (including the
empty string), null, and functions never use Python truthiness. `not` checks
its operand and returns the opposite boolean.

`and` and `or` evaluate left to right, once per selected operand. A non-boolean
left operand raises an Auren error at the operator before evaluating the
right operand. `false and RHS` returns `false` without evaluating RHS;
`true or RHS` returns `true` without evaluating RHS. Otherwise RHS is evaluated
and must be boolean; its value is the boolean result. Skipped operands do not
read names, cause division errors, invoke functions, or change state. All
operands must still lex and parse before execution starts.

Logical operators themselves charge no expression steps. Only invocations
that execute, and their bodies, consume the existing shared budget. Side
effects from evaluated operands remain after later errors; there is no rollback.

`examples/basic_values.aur` combines decimals, string concatenation, and logic:

```text
let health = 100.0
let damage = 12.5
let remaining = health - damage
let label = "Knight"
show label + ": ready"
show remaining
show remaining > 0 and not (damage < 0)
```

Running `PYTHONPATH=src python -m auren run examples/basic_values.aur` produces
exactly `"Knight: ready\n87.5\ntrue\n"`, with empty stderr and exit code 0.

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
name in the same scope is an error, even if its initializer would fail too.
A selected conditional branch creates a nested scope. Its declarations may
shadow outer names, but cannot redeclare a name already declared in that same
scope. Initializers can read an outer name before introducing a local shadow.
Local names disappear when the branch finishes. Assignment updates the closest
visible binding and does not alter the declaration and duplicate-name rules.

Every run gets a fresh environment. No variables survive between programs,
repeated executions of one program, or runs on the same interpreter
instance, even after an error. Statements run in order. The first runtime
error stops execution; output already printed remains. Execution is not
transactional. Lexing and parsing finish before any statement executes.

## Comparisons and Conditionals

Arithmetic binds more tightly than comparison. All six comparison operators
have the same precedence and accept one comparison per expression level.
`1 + 2 * 3 <= 7` is `true`. Unparenthesized chains such as `1 < x < 10`,
`1 == 1 == true`, and mixed chains are syntax errors at the second operator.
Explicit grouping is allowed: `(1 < 2) == true` is `true`.

Every comparison returns a boolean that may be stored in a `let` declaration.
Ordering (`<`, `<=`, `>`, `>=`) requires two numbers, including
mixed integers and division-produced floats. Equality (`==`, `!=`) accepts
two numbers, two strings, two booleans, or two null values.
`null == null` is `true`;
`null != null` is `false`. Mixing null with any other type, or a boolean
with a number, is a runtime error. Functions do not support equality, including
comparison with themselves. Strings cannot compare for equality with any
other type. Ordering requires numbers. Arithmetic requires numbers except for
`string + string` concatenation. Booleans, null, and functions are rejected by
both unary signs and all binary arithmetic operators.

```text
let health = 100
let damage = 25

if health - damage <= 0
    show false
else
    show true
end
```

The condition must evaluate to a boolean; `if 1` is a runtime error at the
`if` keyword. Only the selected branch executes. The other branch does not
evaluate expressions, including division by zero, undefined names, or type
errors. This is runtime selection, not conditional parsing. `else` is optional;
a false condition without `else` does nothing. Conditions may be nested.
Keywords delimit blocks; indentation never determines scope.

Each selected branch has a fresh local scope. It can read outer variables,
shadow them with `let`, and pass its visible names to nested branches.
Its declarations cannot escape to the parent or a later sibling branch.
Redeclaring a local name reports an error at the repeated declaration's name.

`examples/health_check.aur` prints exactly `true` followed by a newline with health 100 and
damage 25. With damage 100 it prints `false` followed by a newline. Both succeed with empty
stderr and code 0:

```bash
PYTHONPATH=src python -m auren run examples/health_check.aur
```

## Reassignment and While Loops

`name = expression` requires an existing visible name. The interpreter finds
the nearest declaration, evaluates the right-hand side in the current scope,
and only then writes the new value into that declaration's scope. If the
right-hand side fails, this assignment does not write its result. Side effects
from functions executed during evaluation remain; there is no rollback.
For example, if `x` starts at `7` and a called function sets `x` to `99`
before failing with division by zero, `x = that_function()` raises the error
and `x` remains `99`. A failed right-hand side without side effects leaves
the old value unchanged. Assigning an unknown name is an error at that
assignment's identifier. Values may change between
numbers, strings, booleans, null, and functions; operations and conditions
still enforce their existing type rules.

```text
let health = 100
let damage = 25
while health > 0
    health = health - damage
    show health
end
```

`while` evaluates a strictly boolean condition before each iteration. A false
condition performs zero iterations. The body may be empty and may contain
nested `if` or `while` blocks. Every iteration gets a new local scope; its
`let` declarations do not escape or collide with the previous iteration's
locals. Assignments can update outer bindings or the nearest local shadow.
The loop condition is evaluated in the enclosing scope, not in a previous
iteration's local scope.

All source is lexed and parsed before execution, including bodies whose
conditions are false. Syntax errors there prevent the entire program from
running. Runtime errors and step exhaustion stop remaining statements,
while keeping output already emitted.

## Functions and Returns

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

`examples/damage_function.aur` prints `75` followed by a newline, with empty
stderr and code 0. The negative-damage branch returns the unchanged health.

A function declaration registers its name when executed. There is no hoisting.
Functions and variables share the same namespace and duplicate-name rules.
Function parameters must have distinct names. Function declarations are allowed
only at the program's top level; there are no nested declarations or closures.

The callee is evaluated first, followed by arguments once each from left to
right. This captures the callee's value even if an argument reassigns its name.
Only after evaluating all arguments does Auren validate callable type and exact
arity. An argument error stops later arguments and validation. A failed callee
evaluation prevents all arguments. A wrong callee or arity is an Auren error at
the call's opening parenthesis, without exposing internal values.

Functions may be assigned to aliases, passed as arguments, and returned.
Calls are expressions and may also be standalone statements whose result is
discarded. Bare non-call expressions are not statements. Calls bind before
unary signs; parentheses can select a callee, and returned functions may be
called immediately, for example `identity(subtract)(20, 5)`.

Every invocation creates parameter bindings and function locals over the
current run's global environment. It never reads the caller's parameters,
locals, branch scope, or loop scope. Nested blocks inside a function see
that function's local bindings and then globals. Parameters and locals can
shadow globals; assignment updates the nearest visible binding. A function
may recursively call itself or other functions already declared at call time.
A function declared earlier may refer to a global registered later, provided
that registration executes before the invocation that reads it.

`return expression` exits the current call immediately, unwinding nested
if/while blocks. It never exits the caller. Bare `return` and falling off
the function body produce null. A return outside a function is a syntax error,
including when inside a never-executed top-level branch. Entire function
bodies are parsed before any program instruction executes.

Null prints as `null`. It is not a number, boolean condition, or ordered
value. It supports only equality/inequality with another null. Functions
support no arithmetic, ordering, equality, or direct output; their values can
still be stored and passed to calls.

## Execution Step Budget

```bash
PYTHONPATH=src python -m auren run examples/health_loop.aur --max-steps 16
```

The CLI accepts an optional positive integer `--max-steps N` after `run`.
Invalid, missing, zero, or negative values are argument errors on stderr,
with nonzero exit status and no traceback. Omitting the option sets no limit.
For embedding, use `Interpreter(output, max_steps=N).run(program)`; invalid
constructor budgets raise `ValueError`. The default is `None`.

The interpreter owns one budget shared by every instruction and nested block
in a run. It consumes a step **before** each instruction executes and another
**before** each `while` condition check. The `while` instruction itself
counts once on entry, not once per iteration. Every check counts, including
a final false result. An `if` condition is part of its instruction, with
no separate check charge. Function declarations and executed returns are
instructions. A call statement is also an instruction. A valid invocation
adds one step before body entry, after evaluating arguments and validating
callee, arity, and depth. Other expression evaluation adds no steps.
Short-circuit operators do not charge expression steps or charge skipped calls.
Calls never reset the budget. Falling off a body adds no return-instruction
step; an explicit bare return does.

For `function f() / return 5 / end` followed by `show f()`, the total is
four steps: declaration, show instruction, invocation, and return instruction.
The original health-loop example's count remains unchanged.

The health-loop example consumes exactly 16 steps:

| Work | Steps |
| --- | ---: |
| Two declarations | 2 |
| One while entry | 1 |
| Four true checks and one final false check | 5 |
| Four assignments | 4 |
| Four show instructions | 4 |
| Total | 16 |

With 15 steps, the same example prints all four lines but fails before its
final false check. A false loop with an empty body requires two steps.
An empty infinite loop also consumes checks and is stopped by a finite budget.

When no steps remain, attempting the next instruction or check raises
`AurenRuntimeError` with `Step limit exceeded` and a source location.
A loop/check points to its `while` keyword, an `if` instruction to its
keyword, a declaration/assignment to its name, a return to its keyword,
and a show/call instruction to its expression's token. Invocation budget
failures point to the call's opening parenthesis. The CLI adds the file
path and exits nonzero without
a Python traceback. Prior output is retained. Every `run` resets both its
environment and its budget, including after success or failure.

The budget does not completely limit CPU, memory, file I/O, or output size.
It cannot interrupt a single expensive expression or output operation.
It is not a security sandbox; with no budget, an infinite loop may run forever.

## Call Depth and Auren Call Chains

By default no more than 64 function bodies may be active simultaneously.
Depth is checked before entering a body and is released on normal completion,
early return, runtime failure, or step exhaustion. Embedding code may supply
`Interpreter(max_call_depth=N)` for a positive integer; the CLI uses 64.
Invalid embedding depth limits raise `ValueError`. This does not modify
Python's recursion limit. Host recursion exhaustion during a function call
is converted to an Auren runtime diagnostic rather than a Python traceback.

Runtime errors inside functions retain their original token, line, and column.
The CLI prefixes the source path. An Auren call chain then lists active
function declaration names and opening-parenthesis call-site locations,
ordered outermost first:

```text
example.aur: Division by zero at line 2, column 10.
Auren call chain (outermost first):
  outer at line 7, column 11.
  leaf at line 5, column 12.
```

Calls rejected before body entry are not added as active frames. Errors while
evaluating a nested call's arguments still include any active callers.
Errors outside function invocations preserve the previous single-line format.
New runs reset globals, the step budget, and active calls even after errors.
These limits do not fully bound CPU/memory and are not a security sandbox.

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
- Operand type errors point to the arithmetic, comparison, or logical operator.
- Malformed decimal and string literals report their offending source location.
- A non-boolean condition points to its `if` or `while` keyword.
- Comparison chains point to the second comparison operator.
- An assignment to an undeclared name points to the assignment's identifier.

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
