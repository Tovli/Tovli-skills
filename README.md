# Tovli Skills

Tovli Skills is a public collection of skills for AI agents. Each skill lives in its own directory and contains its instructions in a `SKILL.md` file, with optional scripts, references, and examples.

Add the Tovli Skills marketplace from this repository in ChatGPT web, Codex CLI, or Claude Code. Codex CLI and Claude Code can also install individual skills from this repository.

## Skills

| Skill | Description |
| --- | --- |
| [`tovli-explain` (`/tovli-explain`)](plugins/tovli-explainer/skills/tovli-explain/) | Explains behavior and production impact across a Git branch, then creates a standalone HTML report. |
| [`tovli-post-writer`](plugins/tovli-writer/skills/tovli-post-writer/) | Drafts, reviews, and polishes credible LinkedIn posts while preserving the author's voice and factual accuracy. |
| [`tovli-community-newsletter`](plugins/tovli-writer/skills/tovli-community-newsletter/) | Drafts a newsletter with one featured event, verified events featuring members from a supplied roster, and one book or podcast recommendation. |
| [`tovli-prd`](plugins/tovli-planning/skills/tovli-prd/) | Helps product managers clarify feature decisions and write testable PRDs with a development-readiness verdict and coding-agent handoff. |
| [`tovli-agentic-planner`](plugins/tovli-planning/skills/tovli-agentic-planner/) | Turns an agent idea into a workflow and build plan with contracts, permissions, bounded execution, verification, and evaluation gates. |
| [`tovli-plan`](plugins/tovli-planning/skills/tovli-plan/) | Creates interactive plans with optional BPMN, CMMN and DMN models and links delivery steps to requirements, ADRs and tests. |
| [`tovli-adr`](plugins/tovli-planning/skills/tovli-adr/) | Records architecture decisions and required component interface changes, supports TLA+ verification with TLC, and indexes related ADRs through Ruflo or Claude Flow. |
| [`tovli-interview-prep`](plugins/tovli-career/skills/tovli-interview-prep/) | Provides interview coaching, research, and practice in the user's language, defaulting to Hebrew. |
| [`tovli-cv-optimize`](plugins/tovli-career/skills/tovli-cv-optimize/) | Analyzes job fit and tailors Hebrew or English CVs. |

This catalog grows as new skills are added. Each skill's directory may include its own README with specific usage instructions.

## Install from a marketplace

| Plugin | Skills |
| --- | --- |
| `tovli-planning` | `tovli-plan`, `tovli-prd`, `tovli-agentic-planner`, `tovli-adr` |
| `tovli-explainer` | `tovli-explain` |
| `tovli-writer` | `tovli-post-writer`, `tovli-community-newsletter` |
| `tovli-career` | `tovli-interview-prep`, `tovli-cv-optimize` |

Add the marketplace from `main` once, then choose the plugins you want. [ChatGPT web](INSTALL.md#chatgpt-web) · [Codex CLI](INSTALL.md#codex-cli) · [Claude Code](INSTALL.md#claude-code)

## Ask your agent to install

> Install Tovli Skills from https://github.com/Tovli/Tovli-skills for this project. Follow INSTALL.md and tell me how to invoke the installed skills.

To install a single skill, name it in the request. If you leave out the scope, the agent asks whether to install for the project or for your user account. [Read the installer guide](INSTALL.md#standalone-installer) to run it from your terminal.

## Contribute

Contributions that add or improve skills are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the repository conventions and pull request guidance. Read the [Code of Conduct](CODE_OF_CONDUCT.md) before participating.

## Security

For private vulnerability reports, follow [SECURITY.md](SECURITY.md). Do not post vulnerability details in a public issue.

## License

This repository is available under the [MIT License](LICENSE).
