# AUR-ARCH-001 · Language design and architecture

[Quickstart](../README.md#see-it-run) · [Core v0.1](language-core-v0.1.md) · [Examples](examples.md)

**Status:** current implementation documented through AUR-006. The change
verification design below is a proposal, not a supported command or a release.

Auren is a general-purpose language. Its design question is whether someone
changing a rule can cheaply check which promises still hold. A backend
retry and a saved game are two ways to test that idea. Neither should need
a special keyword, a specific engine or an AI service.

![Current execution, next diagnostics work and a separate proposed comparison path](assets/architecture.svg)

## The running system

The module entry point calls the CLI. The CLI reads one file and runs the
whole program through the following boundaries:

| Component | Responsibility | Result |
| --- | --- | --- |
| [Entry point](../src/auren/__main__.py) and [CLI](../src/auren/cli.py) | Parse arguments and read UTF-8. | Source text, or an input/usage error. |
| [Lexer](../src/auren/lexer.py) and [tokens](../src/auren/tokens.py) | Recognize names, literals, keywords and punctuation. | Tokens with source locations. |
| [Parser](../src/auren/parser.py) and [AST](../src/auren/ast_nodes.py) | Resolve precedence and build the program before execution. | A syntax tree, or a syntax error. |
| [Interpreter](../src/auren/interpreter.py) | Evaluate statements and expressions, enforce runtime rules, manage scopes and calls. | Output and in-run state changes, or a runtime error. |

A syntax error after a valid statement prevents the entire file from
running. A runtime error after a successful `show` preserves that output.
A failed assignment skips its final write, but other effects already
performed remain. There is no rollback. A new run starts with fresh
globals, native bindings, call tracking and a fresh step budget.

The [embedding API](language-core-v0.1.md#interpreter-api-and-verification)
accepts a parsed program and an optional output stream. The language does
not run Python source supplied by the program. That is not sandboxing.

### What limits cover

- `--max-steps N` counts instructions, loop checks and valid invocations.
  It is optional, shared across calls, and begins at interpretation.
- The default maximum number of active Auren function calls is 64.
  It does not limit nested syntax or all host recursion.
- File size, parsing, time, memory and output are not fully bounded.
  A deeply nested expression can currently surface a Python traceback.

## Next engineering work

| Proposed change | Acceptance condition |
| --- | --- |
| AUR-007A: diagnostics | Keep existing human messages for handled errors. Offer stable codes, phase, location where known and call chain in optional JSON on stderr. Preserve program stdout. Report host recursion exhaustion without a traceback or invented location. |
| AUR-007B: input limits | Test progress and boundary cases for malformed and deeply nested inputs. Fail deliberately rather than depending on Python's stack size. |
| AUR-007C: supervision | Measure and document process-level time, memory and output controls on each supported platform. Treat unavailable protections explicitly. |

These are separate changes. Reporting an exhausted resource does not
prevent exhaustion. A step count is not a timer or a memory quota.

## Proposed experiment: preserving behavior across changes

Run this check separately from normal program execution. Use the interpreter
as the reference for Auren programs. Keep product expectations independent
of the implementation being tested.

1. **Define a promise.** Record an observable result, what may change, and
   what must stay true. Decide who approves exceptions before testing.
2. **Freeze the inputs.** Identify both versions, initial state, action
   sequence and limits. Use synthetic fixtures and stub external effects.
3. **Run each version independently.** Compare return values, selected state,
   output and termination as relevant. Replaying the old output alone can
   preserve a bug; evaluate the explicit promise too.
4. **Report evidence.** Include the first observed divergence, a reproducible
   case and the scope checked. Separate intended changes, regressions and
   unknowns. A timeout or missing observation must not count as a pass.

### A small counterexample you can run today

[retry.aur](../examples/retry.aur) starts with one unit. Compare the checked-in
function with a hypothetical edit that checks for empty stock before looking
up a successful request. Both versions finish with zero stock.

| Action | Current rule | Hypothetical edit |
| --- | --- | --- |
| Reserve ID 0 | `true` | `true` |
| Retry ID 0 | `true` | `false` |
| Reserve ID 1 | `false` | `false` |
| Show stock | `0` | `0` |

The [test](../tests/test_retry_example.py) checks the current example's full
output. This is a conventional regression test, not an automated version
comparison. The in-memory list is not a persistent receipt store.

A second experiment could migrate saved progress and check whether a goal
that was reachable before a patch remains reachable afterward. One winning
route does not show that every reachable state still has a way to finish.
A bounded search must state which states it covered. This would require an
explicit model of the available actions, not just a source file.

## Decisions deliberately left open

- **Compiler and runtime:** keep the Python interpreter as a reference.
  Compare outputs, errors, effects and resource use on identical programs
  before selecting bytecode, native code or a Rust runtime. Any alternative
  must account for shared and cyclic lists.
- **Language extensions:** evaluate verification as an external tool first.
  No new type syntax, contracts, modules or commands are specified here.
- **Adoption:** compare against an equivalent Python test suite, including
  setup and maintenance time. Measure review time, missed regressions and
  false alarms on held-out changes. If a simpler test is as effective, keep it.
- **Scope:** no new engine, web framework or dependency on a model provider.
  Optional integrations should consume ordinary data and diagnostics.

For the current grammar and exact execution rules, the
[language reference](language-core-v0.1.md) takes precedence over the proposals here.
