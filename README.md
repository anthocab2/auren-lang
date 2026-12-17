# Auren

![Auren, an experimental programming language](docs/assets/auren.svg)

Auren is a general-purpose programming language implemented in Python.
Its interpreter runs `.aur` files today. The research question behind the project
is simple: **when a rule changes, can we show which behavior changed with it?**

[Run a program](#see-it-run) · [Architecture](docs/architecture.md) · [Examples](docs/examples.md) · [Language reference](docs/language-core-v0.1.md)

## See it run

One unit is left. Request 0 reserves it, then retries. Should the retry fail
because stock is now zero? In [this example](examples/retry.aur), a request
that already succeeded keeps its original result.

```text
let stock = 1
let accepted = [false, false]

function reserve(id)
    if accepted[id]
        return true
    end
    if stock == 0
        return false
    end
    stock = stock - 1
    accepted[id] = true
    return true
end

show reserve(0)
show reserve(0)
show reserve(1)
show stock
```

From the checkout root, use Python 3.10 or later. The interpreter needs only
the standard library. No install, service, API key or model is required.

**Linux / macOS**

```bash
PYTHONPATH=src python3 -m auren run examples/retry.aur
```

**Windows PowerShell**

```powershell
$env:PYTHONPATH = "src"
python -m auren run examples/retry.aur
```

![Captured stdout: true, true, false, 0. The process exited successfully.](docs/assets/retry.svg)

The left column reproduces the program's output; the explanations are annotations.
The order of the two checks matters. Move the stock check above the receipt
check and the retry changes from `true` to `false`, even though the final
stock is still `0`. The [regression test](tests/test_retry_example.py)
checks all four lines. The example handles IDs 0 and 1 in one run;
it is not a persistent or concurrent reservation service.

Prefer a shorter example? [health.aur](examples/health.aur) prints `75`.

```bash
PYTHONPATH=src python3 -m auren run examples/health.aur
```

## Architecture

The diagram records the AUR-006 design. AUR-007A diagnostics are now available.

![AUR-006 execution through the CLI, lexer, parser and interpreter.](docs/assets/architecture.svg)

The parser builds an abstract syntax tree (AST). The interpreter walks that
tree directly. There is no bytecode compiler, native backend or integrated
verification command. The [architecture note](docs/architecture.md)
explains the boundaries, open decisions and acceptance criteria for a pilot.

| Status | Scope |
| --- | --- |
| Implemented | Numbers, strings, booleans, null, lists, variables, conditions, loops, functions, indexing, `len` and `append`. |
| Implemented | UTF-8 file runner, source locations, call chains, optional step budget and a call-depth limit. |
| Implemented | [Structured diagnostics v1](docs/diagnostics-v1.md) with optional JSON on stderr. |
| Proposed | Compare a baseline and a candidate against explicit expectations. A difference is not automatically a bug. |

Backend workflows and game progression are possible test cases. Auren
does not include a web framework, graphics library or game engine.

For machine-readable errors, add `--diagnostics-format json` to `run`.
Human text remains the default. A successful run leaves stderr empty.
The [diagnostics reference](docs/diagnostics-v1.md) covers exit codes and
supersedes the AUR-006 description of CLI failures.

## Execution limits

```bash
PYTHONPATH=src python3 -m auren run examples/health_loop.aur --max-steps 16
```

This prints `75`, `50`, `25` and `0` on separate lines. A budget of 15 prints
the same values but fails on the final loop check. Check the exit code as
well as stdout. Earlier effects are not rolled back.

There is no step limit by default. The budget does not bound parsing, memory
or wall time. Deep input can still reach Python's recursion limit.
**Do not use the interpreter as a sandbox for untrusted programs.**

## Development setup and tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

In PowerShell, set `$env:PYTHONPATH = "src"` and run
`python -m unittest discover -s tests -v`. A virtual environment is optional.
The repository does not install a standalone `auren` command.

- [Language core v0.1](docs/language-core-v0.1.md): grammar, semantics, limits and embedding API.
- [Worked examples](docs/examples.md): programs, expected output and edge cases.
- [Implementation](src/auren) and [tests](tests): lexer through CLI, including subprocess checks.

## Author

Anthony Caban — [anthocab2](https://github.com/anthocab2)

## Reproducibility and attribution

The commands above run the checked-in programs and tests. The [health example](examples/health.aur)
writes `75` and a newline to stdout, leaves stderr empty and exits with code 0.
The retry transcript was captured on Linux with CPython 3.12.16.
The architecture diagram preserves the roadmap as of AUR-006.

Documentation review assisted by Codex; this note makes no claim about authorship of earlier code.
