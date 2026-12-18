# Formal verification for an architecture decision

Use a formal model when an interleaving, partial failure or retry could break a consequential guarantee, or when requested. For a routine choice with no such question, record the decision directly.

## Before accepting a proposal

1. State which property could distinguish the alternatives. Give each safety invariant and progress property a stable ID, such as `INV-001` or `LIVE-001`. Link the source requirement, plan step, business model and affected tests by their existing IDs. An ambiguous business rule goes back to the plan for resolution.
2. Beside `ADR-014-refund-processing.md`, create `ADR-014-refund-processing/Refund.tla`, `Refund.cfg` and, after checking, `verification.md`. Follow local directory conventions. Keep the ADR concise and link these files with relative Markdown links. Renumber the companion directory and links together if the ADR ID changes.
3. Model the shared variables, initial states, atomic actions, allowed failures and retries. Define `Init`, `Next` and `Spec`. State assumptions about atomicity, provider behavior, fairness and recovery. Keep the configuration finite, name the specification and list the actual invariants and temporal properties to check. Preserve deadlock checking and model intended termination explicitly.
4. Run TLC on each design whose result affects the choice. Inspect the exploration counts and diagnostics. When practical, weaken a key assumption in a temporary copy and confirm the corresponding property fails. Compare any state illustration with the actual transitions, including retries.

## Running the checker

Use Python 3.10+, Java on PATH and a trusted local [TLA+ tools release](https://github.com/tlaplus/tlaplus/releases). Run from the ADR skill directory, replacing the example paths with the project's module and an unused evidence path.

```sh
python -B scripts/check_tla.py examples/Refund.tla --jar /path/to/tla2tools.jar --out verification.md --timeout 120
```

The helper runs TLC with one worker in a temporary directory containing the same-stem configuration and sibling TLA+ modules. For models with external dependencies use the project's own TLC invocation and capture equivalent evidence. A successful check exits 0. Violations, incomplete checks and setup errors return nonzero. Preserve prior evidence by choosing a fresh filename on reruns. If prerequisites are missing, record the pending check and exact command in the ADR.

The [example module](../examples/Refund.tla) and [configuration](../examples/Refund.cfg) model two workers submitting the same refund. The provider atomically deduplicates a shared logical payment key. Weak fairness of the next action gives progress while submissions remain possible. Replacing the deduplicating update with `paid' = paid + 1` allows both workers to pay and violates `AtMostOnce`.

## Decision evidence and feedback

Record the property IDs and meanings, module and configuration links, tool version, checked bounds, exact command, assumptions, outcome and limitations. The helper records input hashes, configuration and raw TLC output. Review the evidence for local paths and sensitive details before sharing. A successful exploration covers only the configured model. Explain how the implementation enforces each assumption and link the corresponding tests.

For a violation, summarize the shortest relevant action sequence, affected guarantee and design consequence. Link the trace, derive a regression scenario, and return any changed assumptions to the plan. Distinguish a counterexample from an invalid model, timeout, or missing tool. Keep acceptance status independent of the check result. Rerun when the model, assumptions, configuration or relevant implementation contract changes.
