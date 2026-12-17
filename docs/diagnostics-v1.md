# Auren diagnostics v1 · AUR-007A

[Quickstart](../README.md) · [Catalog implementation](../src/auren/diagnostics.py) · [CLI tests](../tests/test_cli_diagnostics.py)

This is the current contract for CLI failures. It updates the AUR-006
architecture snapshot and the earlier description of unexpected errors in
the [core reference](language-core-v0.1.md). Syntax and evaluation rules
are unchanged.

## Try it

Save this file as `combat.aur` at the checkout root. Keep the four spaces
before `return` to reproduce the positions below.

```text
function damage()
    return 12 / 0
end
show damage()
```

```bash
PYTHONPATH=src python3 -m auren run combat.aur --diagnostics-format json
```

The process exits with status 1. Standard output is empty. Standard error
contains the following single JSON document and a final newline.

```json
{"schema_version":1,"diagnostics":[{"code":"AUR-RUN-DIVISION-BY-ZERO","phase":"runtime","severity":"error","message":"Division by zero","path":"combat.aur","location":{"line":2,"column":15},"details":{},"call_chain":[{"function":"damage","location":{"line":4,"column":12}}]}]}
```

Omit the option or pass `--diagnostics-format human` for the default text.

```text
combat.aur: Division by zero at line 2, column 15.
Auren call chain (outermost first):
  damage at line 4, column 12.
```

## Process contract

| Status | Meaning | Standard error |
| --- | --- | --- |
| 0 | Program completed | Empty |
| 1 | Known I/O, language or limit error | One diagnostic in the requested format |
| 2 | Invalid arguments | Standard argparse usage text in either mode |
| 3 | Unexpected internal failure during execution | Generic internal error in the requested format |

Standard output belongs to the program. A syntax error prevents all
execution. A runtime error leaves earlier effects in place. A program
may print the same output on success and failure. Check the status.

A failed write or flush can leave partial output. A known flush failure
takes priority over a handled program error because delivery is uncertain.
An unexpected failure remains status 3. The module entry point closes a
failed output stream to avoid a shutdown retry. Calling `cli.main(argv)`
directly leaves the caller's stream open. A broken diagnostic channel,
process termination or exhausted host resources can prevent delivery.
Interrupts and process-exit signals propagate.

## Reading a record

- The root contains integer `schema_version` equal to 1 and a `diagnostics`
  array with exactly one item. Execution stops at the first error.
- Use `code`, `phase` and the documented detail fields for automation.
  The severity is always `error`. The `message` is explanatory text and
  may change. Treat unknown codes or unsupported schema versions explicitly.
- `path` is the original input argument. A known `location` contains positive
  integers `line` and `column`. Count Unicode code points from 1, a tab as
  one column, and CRLF or CR as a single line break. Missing locations are
  JSON `null`. EOF can point just past the final character.
- `call_chain` is an array of active Auren function calls, outermost first.
  Each frame contains `function` and the `location` of the opening parenthesis
  at the call site. A failed call that never entered the body adds no frame.
  Native functions do not introduce Auren frames.
- `details` is an object with exactly the keys in the catalog. Empty objects
  and arrays are retained. JSON is compact ASCII with escaped Unicode and
  control characters. Key order carries no meaning.

For example, the source `let = 1` in `bad.aur` gives the following record.

```json
{"schema_version":1,"diagnostics":[{"code":"AUR-PARSE-EXPECTED-TOKEN","phase":"parser","severity":"error","message":"Expected a variable name after 'let'","path":"bad.aur","location":{"line":1,"column":5},"details":{"actual_token":"EQUAL","expected_tokens":["IDENTIFIER"]},"call_chain":[]}]}
```

## Code catalog

| Code | Phase | Required keys in details |
| --- | --- | --- |
| `AUR-IO-READ-FAILED` | `io` | `errno` |
| `AUR-IO-INVALID-UTF8` | `io` | `encoding` |
| `AUR-IO-WRITE-FAILED` | `io` | `errno` |
| `AUR-LEX-INVALID-CHARACTER` | `lexer` | `character` |
| `AUR-LEX-STRING-NEWLINE` | `lexer` | `{}` |
| `AUR-LEX-STRING-ESCAPE` | `lexer` | `escape` |
| `AUR-LEX-STRING-UNTERMINATED` | `lexer` | `{}` |
| `AUR-LEX-DECIMAL-DIGITS` | `lexer` | `{}` |
| `AUR-LEX-EXPONENT-UNSUPPORTED` | `lexer` | `{}` |
| `AUR-PARSE-EXPECTED-TOKEN` | `parser` | `expected_tokens`, `actual_token` |
| `AUR-PARSE-EXPECTED-EXPRESSION` | `parser` | `actual_token` |
| `AUR-PARSE-EXPECTED-STATEMENT` | `parser` | `actual_token` |
| `AUR-PARSE-INVALID-ASSIGNMENT-TARGET` | `parser` | `{}` |
| `AUR-PARSE-EXPRESSION-STATEMENT` | `parser` | `{}` |
| `AUR-PARSE-FUNCTION-NOT-TOP-LEVEL` | `parser` | `{}` |
| `AUR-PARSE-RETURN-OUTSIDE-FUNCTION` | `parser` | `{}` |
| `AUR-PARSE-DUPLICATE-PARAMETER` | `parser` | `name` |
| `AUR-PARSE-CHAINED-COMPARISON` | `parser` | `{}` |
| `AUR-RUN-UNDEFINED-NAME` | `runtime` | `name` |
| `AUR-RUN-DUPLICATE-NAME` | `runtime` | `name` |
| `AUR-RUN-PROTECTED-NAME` | `runtime` | `name` |
| `AUR-RUN-NOT-CALLABLE` | `runtime` | `actual_type` |
| `AUR-RUN-ARITY` | `runtime` | `expected_arity`, `actual_arity` |
| `AUR-RUN-CONDITION-TYPE` | `runtime` | `construct`, `actual_type` |
| `AUR-RUN-LOGICAL-TYPE` | `runtime` | `operator`, `operand`, `actual_type` |
| `AUR-RUN-ARITHMETIC-TYPE` | `runtime` | `operator`, `operand_types` |
| `AUR-RUN-ORDERING-TYPE` | `runtime` | `operator`, `operand_types` |
| `AUR-RUN-EQUALITY-TYPE` | `runtime` | `operator`, `operand_types` |
| `AUR-RUN-EQUALITY-UNSUPPORTED` | `runtime` | `operator`, `operand_types` |
| `AUR-RUN-SHOW-UNSUPPORTED` | `runtime` | `actual_type` |
| `AUR-RUN-DIVISION-BY-ZERO` | `runtime` | `{}` |
| `AUR-RUN-FLOAT-RANGE` | `runtime` | `operator` |
| `AUR-RUN-INDEX-NOT-LIST` | `runtime` | `actual_type` |
| `AUR-RUN-INDEX-TYPE` | `runtime` | `actual_type` |
| `AUR-RUN-INDEX-RANGE` | `runtime` | `length` |
| `AUR-RUN-NATIVE-TYPE` | `runtime` | `native`, `argument`, `expected_type`, `actual_type` |
| `AUR-LIMIT-STEPS` | `limits` | `limit` |
| `AUR-LIMIT-CALL-DEPTH` | `limits` | `limit` |
| `AUR-LIMIT-HOST-RECURSION` | `limits` | `operation` |
| `AUR-LIMIT-INTEGER-LITERAL` | `limits` | `{}` |
| `AUR-LIMIT-INTEGER-OUTPUT` | `limits` | `{}` |
| `AUR-INTERNAL-FAULT` | `internal` | `{}` |

### Detail values

- `character` is the offending code point. `escape` is the character after
  the backslash. The escape location points to the backslash. An unterminated
  string points to the opening quote.
- `actual_token` is a token kind such as `EOF`. `expected_tokens` is a nonempty
  array of kind names from [TokenType](../src/auren/tokens.py).
- `name` is an identifier. `operator` is the operator spelling. `operand` is
  `operand`, `left` or `right`. `construct` is `if` or `while`.
- `actual_type` and `expected_type` use Auren names. `operand_types` contains
  one or two names in source order. The names are `integer`, `float`, `string`,
  `boolean`, `null`, `list` and `function`.
- `native` is `len` or `append`. `argument` starts at 1. Arity and length
  are nonnegative integer counts. `limit` is the positive configured budget.
- `operation` identifies `tokenize`, `parse`, `interpret` or `call`. Host
  recursion inside a function retains the call site and frames. The outer
  CLI reports an unknown source location for host recursion elsewhere.
  Host recursion and integer conversion limits depend on Python.
- `encoding` is `utf-8`. `errno` is an integer when available, otherwise
  null. Input and output errors have no source location. Human read errors
  retain the host explanation. JSON omits that explanation.

## Embedding and privacy

The lexer, parser and interpreter continue to raise `LexerError`,
`ParserError` and `AurenRuntimeError`. Inspect `error.diagnostic` on errors
raised by Auren. Each diagnostic is immutable and independent of its path.
Its details are unique pairs in a tuple. Arrays are represented by tuples.
Runtime errors retain their token, line, column and legacy call chain.
The CLI alone handles unexpected exceptions as `AUR-INTERNAL-FAULT` with
`Internal Auren error`, null location, empty details and no frames.

Type errors report types without formatting operands or traversing lists.
Paths, identifiers, erroneous characters and function names are still
source data. Review them before sharing records with a service or an AI.
A program can itself print sensitive content. Treat output as untrusted.
This change adds no process isolation, default step budget, input size,
memory, elapsed time or output limit. Run only trusted programs.
