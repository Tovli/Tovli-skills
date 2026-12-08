# PRD template

Adapt the headings to the project. Fill the bracketed guidance with project facts and decisions. Use brief sections for a bounded change, and include flows, constraints, and dependencies where they affect the build.

```markdown
# [Feature name] PRD

- **Development readiness** [Draft, Blocked, or Ready for development]
- **Scope assessed** [Release, feature, or slice covered by this verdict]

## Problem statement

[Who encounters the problem, when it occurs, how they handle it today, and what it costs them. Link supporting evidence or state what still needs to be validated.]

## Desired outcome

[Describe the improvement. Give the success signal and, when known, how and when it will be measured against its baseline and target.]

## Release scope

- **Included** [Users and capabilities in this release]
- **Excluded** [Adjacent behavior this release deliberately leaves out]

## User flows and product rules

[Describe the entry point, relevant roles or states, main journey, and material alternate paths. Define any product terms, state transitions, or rule precedence shared by several requirements.]

## Requirements and acceptance

### FR-01 [Short behavior name]

[When the actor takes an action or an event occurs under the relevant conditions, state the expected output or state change. Include validation and failure behavior where it matters.]

- **AC-01.1** Given [setup], when [action or event], then [observable result].
- **AC-01.2** Given [material boundary or failure], when [action or event], then [observable result or recovery].

## Constraints and dependencies

[Record applicable product constraints and required contracts. Link available designs, policies, integration specs, or repository paths. Identify prerequisites that affect when a slice can start or ship.]

## Decisions and open items

| Decision or open item | Affected requirements | Status | Source or next action |
| --- | --- | --- | --- |
| [Decision, assumption, or missing information] | [IDs or slice] | [Confirmed, assumption, build blocker, release prerequisite, or follow-up] | [Source, or specific action and owner if known] |

## Coding handoff

- **First slice** [The smallest ready outcome and entry point, or the prerequisite to resolve first]
- **Acceptance** [Requirement and check IDs that verify this slice]
- **Starting context** [Relevant code, links, data, constraints, and prerequisites]
- **Following slices** [When needed, list each outcome, requirement IDs, dependencies, and readiness in build order]
```

## Example of resolving an ambiguous requirement

Suppose the draft says that workspace admins can export the Activity page. The scope of the export is ambiguous when the results span multiple pages.

Ask the PM, “If the active filters match 53 records and the page shows 25, should the CSV include every match or only the rows on the current page?” Recommend every match if the intent is to share the full filtered report. Once confirmed, write the behavior and a check that distinguishes the choices.

**FR-01** When a workspace admin exports the Activity page, the CSV contains every record in that workspace matching the active filters across all pages.

- **AC-01.1** Given workspace A has 53 matching records across three pages and 12 filtered-out records, and workspace B has five matching records, when a workspace A admin exports from page two, then the CSV has exactly 53 data rows, one for each matching record in workspace A.
