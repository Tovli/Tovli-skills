# Install Tovli Skills

Add the Tovli Skills marketplace to a ChatGPT workspace, Codex CLI, or Claude Code. The standalone installer for Codex CLI and Claude Code can install one skill, a selection, or the full collection.

## Native marketplaces

The `tovli-skills` marketplace on `main` lists four independently installable plugins. The CLI examples use `tovli-planning`. Substitute another plugin name to choose its skills.

| Plugin name | Skills | Claude Code plugin commands |
| --- | --- | --- |
| `tovli-planning` | `tovli-plan`, `tovli-prd`, `tovli-agentic-planner`, `tovli-adr` | `/tovli-planning:tovli-plan`, `/tovli-planning:tovli-prd`, `/tovli-planning:tovli-agentic-planner`, `/tovli-planning:tovli-adr` |
| `tovli-explainer` | `tovli-explain` | `/tovli-explainer:tovli-explain` |
| `tovli-writer` | `tovli-post-writer`, `tovli-community-newsletter` | `/tovli-writer:tovli-post-writer`, `/tovli-writer:tovli-community-newsletter` |
| `tovli-career` | `tovli-interview-prep`, `tovli-cv-optimize` | `/tovli-career:tovli-interview-prep`, `/tovli-career:tovli-cv-optimize` |

### ChatGPT web

As a workspace admin, go to **Admin Console → Plugins → Add → Import marketplace**. [OpenAI's marketplace import guide](https://help.openai.com/en/articles/20001504-importing-and-syncing-plugin-marketplaces-from-github)

| Field | Value |
| --- | --- |
| Source | `https://github.com/Tovli/Tovli-skills` |
| Path | Leave empty |
| Branch, tag, or commit | Leave empty to use `main` |

Select **Import marketplace** and authorize GitHub if prompted. The import results list the four plugins.

### Codex CLI

```sh
codex plugin marketplace add Tovli/Tovli-skills
codex plugin add tovli-planning@tovli-skills
```

Start a fresh session and use the skill picker or mention the plugin's namespaced skill, for example `$tovli-planning:tovli-plan`. Check your installation with `codex plugin list`.

To update and reinstall the package at the catalog's newer version, run these commands.

```sh
codex plugin marketplace upgrade tovli-skills
codex plugin add tovli-planning@tovli-skills
```

To remove the plugin, use `codex plugin remove tovli-planning@tovli-skills`. To also remove the catalog, use `codex plugin marketplace remove tovli-skills`.

### Claude Code

```sh
claude plugin marketplace add Tovli/Tovli-skills
claude plugin install tovli-planning@tovli-skills
```

Start a fresh session and invoke the namespaced command from the table. Check your installation with `claude plugin list`.

To update the plugin, run these commands.

```sh
claude plugin marketplace update tovli-skills
claude plugin update tovli-planning@tovli-skills
```

To remove the plugin, use `claude plugin uninstall tovli-planning@tovli-skills`. To also remove the catalog, use `claude plugin marketplace remove tovli-skills`.

[Codex marketplace reference](https://developers.openai.com/plugins/build/plugins) · [Claude Code marketplace reference](https://code.claude.com/docs/en/plugins/host-marketplace)

### Switch from a retired marketplace

For a CLI installation from a retired marketplace, uninstall the plugin and remove the old catalog using its original name, such as `tovli-planning`. Then add `tovli-skills` and install the plugin using the instructions above.

### Plan file compatibility

Update the planning plugin or standalone skill before editing format 1.2 plans with business models or traceability. Formats 1.0 and 1.1 remain supported, including embedded TLA+ diagrams. Share the standalone HTML for review. New TLA+ specifications live beside ADRs. Optional TLC checks require Java and a local `tla2tools.jar`. See the [verification guide](plugins/tovli-planning/skills/tovli-adr/references/verification.md).

## Standalone installer

Requires Git and Python 3.10 or later. Use `python3` wherever your system uses that name for Python. A checkout is needed to run the installer. Installed skills carry their own resources and can run after you remove the checkout.

1. Identify the target client and the named skills or collection. If your user did not specify scope, ask whether to install for the current project or for their user account, then wait for the answer.
2. Clone `https://github.com/Tovli/Tovli-skills` to a directory separate from the target project, or reuse a checkout you already have. Use an available release tag or commit with `--ref` to select a reproducible source. The default is the checkout's committed `HEAD`.
3. Run the installer from that checkout. For project scope, pass the actual project directory as `--project-dir`. For user scope, omit that argument.
4. Report the selected Git revision, paths and invocation. Start a fresh client session in the target project to discover the skills.

For example, install just the planning skill in a Codex project, or install the whole collection for the current Claude Code user.

```sh
python scripts/tovli_skills.py install --client codex --scope project --project-dir "/path/to/project" tovli-plan
python scripts/tovli_skills.py install --client claude --scope user --all
```

| Client | Project scope | User scope | Standalone invocation example |
| --- | --- | --- | --- |
| Codex CLI | `.agents/skills/` in the chosen project | `~/.agents/skills/` | `$tovli-plan` |
| Claude Code | `.claude/skills/` in the chosen project | `~/.claude/skills/` | `/tovli-plan` |

Run the same install command with a newer local ref to update an unmodified installer-managed copy, or with an earlier ref to restore named skills. For a full-collection rollback, check out the earlier release and run its own installer with --all so its catalog matches that release. An identical install succeeds without copying. The installer reports conflicts for divergent files and preserves them. A matching manually installed copy stays under manual ownership.

Use `uninstall` with the same client, scope, and skill selection to remove installer-managed copies. It preserves unmanaged copies and stops if a selected installed skill has local edits.

```sh
python scripts/tovli_skills.py uninstall --client codex --scope project --project-dir "/path/to/project" tovli-plan
```

The planning and branch-report skills require Python when you run their renderers. The planning skill can use `jsonschema` for full schema and format validation. See each skill's documentation for workflow requirements.

`tovli-adr` can create Markdown ADRs locally. Indexing and graph registration use a Ruflo or Claude Flow MCP connection or CLI configured for the target project. See the [Ruflo integration guide](plugins/tovli-planning/skills/tovli-adr/references/ruflo.md).

## Prepare a marketplace release

GitHub Actions validates the committed collection on pull requests and pushes to `main`. The marketplace reads its packages directly from `plugins/` on `main`. When updating a plugin version, set the same version in its `.codex-plugin/plugin.json` and `.claude-plugin/plugin.json`.

Run the distribution tests before releasing.

```sh
python -B -m unittest discover -s tests -v
```

Add the repository checkout as a marketplace in clean CLI profiles to verify installation and skill discovery. Publish the release on `main`, then verify fresh installs using the public instructions. To roll back a plugin, restore its known-good contents on `main` at a new version so clients can pick up the restored package on refresh.
