---
name: tovli-prd
description: Write, refine, or review software product requirements documents (PRDs). Use when a product manager brings a feature idea, notes, or an existing PRD and wants a clear problem statement, testable requirements, and a development-ready handoff to a coding agent.
---

# Tovli PRD

Produce a product requirements document a coding agent can use in a fresh session. Match the user's language, document format, and level of detail. A small change can fit in a short PRD.

## Choose the deliverable

- **Interactive authoring or revision.** Ask the user about material decisions they can resolve during the conversation. If the user defers a decision or it requires new evidence, a prototype, or input from another decision-maker, record it as open with the next action and owner if known. Continue with available decisions, then deliver the PRD with those items open.
- **One-pass authoring or revision.** When the user requests a single pass, deliver the PRD in the current response using the available evidence. Label proposals and unresolved decisions explicitly.
- **Review only.** Apply the [readiness check](#check-development-readiness) to the supplied PRD as written. Return the verdict and prioritized findings that affect implementation or acceptance. For each finding, point to the affected section or requirement, explain the consequence, and suggest a correction or decision. Keep source files read-only.

## Establish the problem and resolve decisions

1. Start with the affected user, the situation or trigger, the current workflow, and the friction and its consequence. Ground the problem in available evidence and mark material gaps. If the input starts with a solution, establish which problem it solves and how the user's outcome should improve before settling release scope.
2. Read relevant supplied notes, designs, existing requirements, and repository docs, code, or tests before asking for facts. Use current behavior as evidence of the baseline. When sources disagree, follow any established precedence or cite the conflict and ask which behavior should govern the release.
3. Find the decisions that change scope, observable behavior, data handling, or acceptance. If two reasonable readers could implement different behavior, name the concrete difference. Resolve upstream choices about users, scope, and rules before asking about flows or edge cases that depend on them.
4. In an interactive interview, ask one focused question when the answer determines the next question. Batch a few independent decisions when that saves time. Offer a recommended answer and its trade-off when useful. Wait for the user's answer before asking questions that depend on it. Reuse confirmed answers. Skip the interview when the inputs settle the decisions.
5. Record material decisions with their source or the user's confirmation. If the user delegates a choice, record the choice and why it fits. Treat unanswered proposals about required behavior as open decisions. Keep low-impact, reversible assumptions explicit.

## Draft or revise the PRD

Use [the PRD template](references/prd-template.md) when writing or revising. Adapt it to the project's existing format and preserve stable requirement IDs when editing. Carry requirement and acceptance IDs into the planning handoff. When a linked process, case, rule, ADR or test already exists, cite its ID and flag any conflicting behavior for review.

- Define the desired user or business outcome, the release boundary, and explicit exclusions. State the success signal and include the baseline, target, and measurement window when established. Record a measurement gap if values are unknown.
- Give each required behavior or measurable constraint a stable ID. State the actor or trigger, relevant preconditions, applicable rules, and observable result or state change. Use project terminology consistently. When words like *all*, *latest*, or *fast* matter, define the set, ordering, or threshold. Specify role boundaries, data fields, units, limits, and rule precedence where they change behavior.
- Link each required behavior or measurable constraint to observable pass/fail checks. Give concrete starting conditions, an action, and an expected result. Cover the main flow and any boundary, empty, denied, failure, retry, or existing-data case that affects this scope. Describe the expected handling and side effects for those cases.
- Capture constraints, dependencies, and the expectation at any affected product or integration boundary. Put the behavior the implementer needs in the PRD. Link relevant designs, decisions, contracts, and known repository entry points for evidence and detail. Leave routine engineering choices to the implementer.
- Use the requested destination for edits or saves. If asked for a new file and the project has no PRD convention, use `docs/prds/<feature>.md`. Otherwise, return the Markdown in the conversation.

## Check development readiness

Read the PRD as a coding agent without access to the interview. Check that the requested scope has a grounded problem and desired outcome, a clear release boundary, and consistent behavior for the material scenarios. Trace each requirement to a scoped outcome and each acceptance check to a requirement. Confirm that product decisions are settled and that the necessary contracts and starting prerequisites are available for that scope.

- Use **Ready for development** when the check passes for the named scope.
- Use **Blocked** when an unresolved decision, contradiction, or missing prerequisite could change required behavior or acceptance, or prevents implementation from starting. Identify the affected requirements or slices, the decision or evidence needed, and the owner if known. Record release prerequisites with their release impact when development can proceed.
- Use **Draft** for a provisional document ahead of a readiness check. Include known gaps and what would resolve them.

## Complete the coding handoff

For an authored or revised PRD, include a coding handoff naming the smallest ready end-to-end slice, its requirement IDs and acceptance checks, and the relevant starting context and prerequisites. A single bounded change can be the whole slice. For larger work, order slices by dependencies and give each slice a readiness status. If a required later slice is blocked, show the overall block and identify any independent slice that is ready to start. If every slice is blocked, name the first decision or prerequisite to resolve.

Starting implementation or publishing to a tracker requires a separate instruction.
