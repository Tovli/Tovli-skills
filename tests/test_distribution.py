import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from skill_distribution import SOURCES, MARKETPLACES

MARKETS = {
    "tovli-planning": {"tovli-plan", "tovli-prd", "tovli-agentic-planner", "tovli-adr"},
    "tovli-explainer": {"tovli-explain"},
    "tovli-writer": {"tovli-post-writer", "tovli-community-newsletter"},
    "tovli-career": {"tovli-interview-prep", "tovli-cv-optimize"},
}
SKILL_SOURCES = {
    name: f"plugins/{market}/skills/{name}"
    for market, skills in MARKETS.items()
    for name in sorted(skills)
}


class DistributionTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name)
        self.checkout = self.workspace / "source checkout"
        self.checkout.mkdir()
        self.project = self.workspace / "target project"
        self.project.mkdir()
        shutil.copytree(ROOT / "scripts", self.checkout / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        self.git("init", "--quiet")
        self.git("config", "user.name", "Distribution test")
        self.git("config", "user.email", "test@tovli.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "core.autocrlf", "false")
        (self.checkout / "LICENSE").write_bytes(b"Test license\n")
        for skill, source in SKILL_SOURCES.items():
            folder = self.checkout / source
            (folder / "assets").mkdir(parents=True)
            (folder / "SKILL.md").write_bytes(
                f"---\nname: {skill}\ndescription: Test skill description.\n---\nTest skill.\n".encode()
            )
            (folder / "assets" / "example.txt").write_bytes(b"Original asset\n")
        self.revision = self.commit("Skill snapshot")

    def git(self, *args):
        result = subprocess.run(
            ["git", *map(str, args)], cwd=self.checkout, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def commit(self, message):
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", message)
        return self.git("rev-parse", "HEAD")

    def cli(self, *args, expected=0):
        result = subprocess.run(
            [sys.executable, "-B", str(self.checkout / "scripts" / "tovli_skills.py"), *map(str, args)],
            cwd=self.workspace, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def install(self, *args, **expectation):
        return self.cli("install", "--client", "codex", "--scope", "project",
                        "--project-dir", self.project, *args, **expectation)

    def load_json(self, path):
        return json.loads(path.read_text(encoding="utf-8"))

    def test_real_catalog_is_tracked_and_distributable(self):
        self.assertEqual(SKILL_SOURCES, SOURCES)
        self.assertEqual(MARKETS, {market.name: set(market.skills) for market in MARKETPLACES})
        for source in SKILL_SOURCES.values():
            skill = ROOT / source / "SKILL.md"
            self.assertTrue(skill.is_file(), f"Missing {skill}")
            for path in (ROOT / source).rglob("*"):
                if path.is_file():
                    ignored = subprocess.run(
                        ["git", "check-ignore", "-q", str(path.relative_to(ROOT))],
                        cwd=ROOT,
                    )
                    if ignored.returncode == 0:
                        continue
                    tracked = subprocess.run(
                        ["git", "ls-files", "--error-unmatch", str(path.relative_to(ROOT))],
                        cwd=ROOT, capture_output=True, text=True,
                    )
                    self.assertEqual(tracked.returncode, 0, f"Add {path} to Git")
            shutil.rmtree(self.checkout / source)
            shutil.copytree(ROOT / source, self.checkout / source, ignore=shutil.ignore_patterns("__pycache__"))
        self.commit("Real skill catalog")
        self.install("--all")
        self.cli("build-marketplaces", "--output", self.workspace / "real catalog", "--version", "0.1.0")

    def test_root_marketplace_packages_all_skills(self):
        codex = self.load_json(ROOT / ".agents/plugins/marketplace.json")
        claude = self.load_json(ROOT / ".claude-plugin/marketplace.json")
        self.assertEqual(codex["name"], claude["name"])
        expected = {name: f"./plugins/{name}" for name in MARKETS}
        self.assertEqual(len(codex["plugins"]), len(expected))
        self.assertEqual(len(claude["plugins"]), len(expected))
        self.assertEqual({entry["name"]: entry["source"] for entry in codex["plugins"]}, {
            name: {"source": "local", "path": path} for name, path in expected.items()
        })
        self.assertEqual({entry["name"]: entry["source"] for entry in claude["plugins"]}, expected)
        for name, skills in MARKETS.items():
            with self.subTest(plugin=name):
                folder = ROOT / expected[name]
                codex_manifest = self.load_json(folder / ".codex-plugin/plugin.json")
                claude_manifest = self.load_json(folder / ".claude-plugin/plugin.json")
                self.assertEqual(codex_manifest["name"], name)
                self.assertEqual(claude_manifest["name"], name)
                self.assertEqual(codex_manifest["version"], claude_manifest["version"])
                self.assertEqual((folder / codex_manifest["skills"]).resolve(), folder / "skills")
                self.assertEqual({path.parent.name for path in (folder / "skills").glob("*/SKILL.md")}, skills)

    def test_install_resolves_revisions_with_top_level_skill_sources(self):
        for name, source in SKILL_SOURCES.items():
            legacy = "git-branch-change-explainer" if name == "tovli-explain" else name
            (self.checkout / source).rename(self.checkout / legacy)
        legacy_revision = self.commit("Top-level skill source layout")
        output = self.install("--ref", legacy_revision, "--all")
        self.assertIn(legacy_revision, output)
        self.assertEqual(output.count("installed"), len(SKILL_SOURCES))
        installed = self.project / ".agents" / "skills"
        self.assertEqual({path.name for path in installed.iterdir() if path.is_dir()}, set(SKILL_SOURCES))

    def test_missing_scope_does_not_write(self):
        output = self.cli("install", "--client", "codex", "--all", expected=2)
        self.assertIn("Ask the user to choose project or user scope", output)
        self.assertEqual(list(self.project.iterdir()), [])
        self.assertFalse((self.workspace / ".agents").exists())
        self.assertIn("Unknown skill", self.install("../outside", expected=2))
        self.assertEqual(list(self.project.iterdir()), [])

    def test_names_and_resources_for_both_project_clients(self):
        (self.checkout / SKILL_SOURCES["tovli-explain"] / "assets/example.txt").write_bytes(b"Checkout edit\n")
        for client, folder in (("codex", ".agents"), ("claude", ".claude")):
            with self.subTest(client=client):
                output = self.cli("install", "--client", client, "--scope", "project",
                                  "--project-dir", self.project, "tovli-explain")
                self.assertIn(self.revision, output)
                root = self.project / folder / "skills"
                self.assertEqual([skill.name for skill in root.iterdir()], ["tovli-explain"])
                installed = root / "tovli-explain"
                self.assertIn("name: tovli-explain", (installed / "SKILL.md").read_text())
                self.assertEqual((installed / "assets" / "example.txt").read_bytes(), b"Original asset\n")

    def test_updates_restore_and_uninstall_preserve_unrelated_skills(self):
        self.install("--all")
        self.assertEqual(self.install("--all").count("already matches"), len(SKILL_SOURCES))
        skills = self.project / ".agents" / "skills"
        unrelated = skills / "my-skill"
        unrelated.mkdir()
        (unrelated / "SKILL.md").write_bytes(b"Unrelated skill\n")
        source_asset = self.checkout / SKILL_SOURCES["tovli-plan"] / "assets" / "example.txt"
        source_asset.write_bytes(b"New release\n")
        next_revision = self.commit("Updated plan skill")
        self.assertIn("tovli-plan: updated", self.install("--ref", next_revision, "tovli-plan"))
        installed_asset = skills / "tovli-plan" / "assets" / "example.txt"
        self.assertEqual(installed_asset.read_bytes(), b"New release\n")
        self.install("--ref", self.revision, "tovli-plan")
        self.assertEqual(installed_asset.read_bytes(), b"Original asset\n")
        self.cli("uninstall", "--client", "codex", "--scope", "project", "--project-dir", self.project, "--all")
        self.assertEqual(list(skills.iterdir()), [unrelated])

    def test_conflict_is_found_before_other_changes(self):
        self.install("tovli-post-writer")
        skills = self.project / ".agents" / "skills"
        local = skills / "tovli-post-writer" / "SKILL.md"
        local.write_bytes(b"User edit\n")
        output = self.install("--all", expected=1)
        self.assertIn("[ERROR]", output)
        self.assertIn("local changes", output)
        self.assertIn("No selected skills were changed by this operation", output)
        self.assertIn("Some may already be installed", output)
        self.assertFalse((skills / "tovli-plan").exists())
        output = self.cli("uninstall", "--client", "codex", "--scope", "project",
                          "--project-dir", self.project, "tovli-post-writer", expected=1)
        self.assertIn("Cannot complete uninstallation", output)
        self.assertEqual(local.read_bytes(), b"User edit\n")

    def test_recovers_an_interrupted_replacement(self):
        self.install("tovli-plan")
        skills = self.project / ".agents" / "skills"
        stage = skills / ".tovli-install-stage"
        backups = stage / "backups"
        backups.mkdir(parents=True)
        (stage / "owner").write_bytes(b"Tovli Skills installer v1\n")
        (skills / "tovli-plan").rename(backups / "tovli-plan")
        self.assertIn("already matches", self.install("tovli-plan"))
        self.assertEqual((skills / "tovli-plan" / "assets" / "example.txt").read_bytes(), b"Original asset\n")
        self.assertFalse(stage.exists())

    def test_rejects_linked_destination(self):
        outside = self.workspace / "other"
        outside.mkdir()
        try:
            (self.project / ".agents").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("This account cannot create directory symlinks.")
        output = self.install("tovli-plan", expected=1)
        self.assertIn("symbolic link", output)
        self.assertEqual(list(outside.iterdir()), [])

    def test_deterministic_packages_and_fast_forward_release_refs(self):
        one = self.workspace / "build one"
        two = self.workspace / "build two"
        self.cli("build-marketplaces", "--output", one, "--version", "0.1.0", "--git")
        bare = one / "marketplaces.git"
        self.cli("build-marketplaces", "--output", two, "--version", "0.1.0", "--git", "--base", bare)
        for name, skills in MARKETS.items():
            with self.subTest(market=name):
                catalog = one / name
                relative = f"./plugins/{name}"
                self.assertEqual(self.load_json(catalog / ".agents/plugins/marketplace.json")["plugins"][0]["source"]["path"], relative)
                self.assertEqual(self.load_json(catalog / ".claude-plugin/marketplace.json")["plugins"][0]["source"], relative)
                plugin = catalog / "plugins" / name
                self.assertEqual({path.name for path in (plugin / "skills").iterdir()}, skills)
                self.assertEqual(self.load_json(catalog / "SOURCE.json")["revision"], self.revision)
                files = [path.relative_to(catalog) for path in catalog.rglob("*") if path.is_file()]
                self.assertEqual(len(files), sum(path.is_file() for path in (two / name).rglob("*")))
                for path in files:
                    self.assertEqual((catalog / path).read_bytes(), (two / name / path).read_bytes())
                branch = f"refs/heads/marketplace/{name}"
                self.assertEqual(self.git("--git-dir", bare, "rev-parse", branch),
                                 self.git("--git-dir", two / "marketplaces.git", "rev-parse", branch))
        (self.checkout / SKILL_SOURCES["tovli-plan"] / "assets/example.txt").write_bytes(b"Update\n")
        self.commit("New release")
        third = self.workspace / "build three"
        result = self.cli("build-marketplaces", "--output", third, "--version", "0.1.0",
                          "--git", "--base", bare, expected=1)
        self.assertIn("Increase the release version", result)
        self.assertFalse(third.exists())
        self.cli("build-marketplaces", "--output", third, "--version", "0.2.0", "--git", "--base", bare)
        for name in MARKETS:
            branch = f"refs/heads/marketplace/{name}"
            previous = self.git("--git-dir", bare, "rev-parse", branch)
            self.assertEqual(self.git("--git-dir", third / "marketplaces.git", "rev-parse", branch + "^"), previous)

    def test_selected_marketplace_only_prepares_its_branch(self):
        baseline = self.workspace / "all marketplaces"
        self.cli("build-marketplaces", "--output", baseline, "--version", "0.2.0", "--git")
        base = baseline / "marketplaces.git"
        self.git("--git-dir", base, "update-ref", "-d", "refs/heads/marketplace/tovli-career")

        output = self.workspace / "career release"
        self.cli("build-marketplaces", "--marketplace", "tovli-career", "--output", output,
                 "--version", "0.1.0", "--git", "--base", base)
        self.assertEqual({path.name for path in output.iterdir()}, {"tovli-career", "marketplaces.git"})
        self.assertEqual(self.git("--git-dir", output / "marketplaces.git", "for-each-ref",
                                  "--format=%(refname)", "refs/heads"), "refs/heads/marketplace/tovli-career")

    def test_automatic_release_publishes_changed_and_new_skill_packages(self):
        explainer = self.checkout / SKILL_SOURCES["tovli-explain"] / "SKILL.md"
        explainer_content = explainer.read_bytes()
        explainer.write_bytes(explainer_content.replace(b"\n", b"\r\n"))
        self.commit("Store Windows line endings for the explainer")
        baseline = self.workspace / "published"
        self.cli("build-marketplaces", "--output", baseline, "--version", "0.2.0", "--git")
        base = baseline / "marketplaces.git"
        career = "refs/heads/marketplace/tovli-career"
        writer = "refs/heads/marketplace/tovli-writer"
        self.git("--git-dir", base, "update-ref", "-d", career)
        previous_writer = self.git("--git-dir", base, "rev-parse", writer)

        explainer.write_bytes(explainer_content)
        (self.checkout / SKILL_SOURCES["tovli-post-writer"] / "assets/example.txt").write_bytes(b"Updated content\n")
        self.commit("Update the writer skill")
        release = self.workspace / "release"
        self.cli("build-marketplaces", "--output", release, "--version", "auto", "--git", "--base", base)
        pending = release / "marketplaces.git"
        refs = self.git("--git-dir", pending, "for-each-ref", "--format=%(refname)", "refs/heads")
        self.assertEqual(set(refs.splitlines()), {career, writer})
        self.assertEqual(self.git("--git-dir", pending, "rev-parse", writer + "^"), previous_writer)
        self.assertEqual(self.load_json(release / "tovli-writer/SOURCE.json")["version"], "0.2.1")
        self.assertEqual(self.load_json(release / "tovli-career/SOURCE.json")["version"], "0.1.0")
        self.git("--git-dir", pending, "push", "--atomic", "--all", base)

        (self.checkout / "README.md").write_text("Unrelated edit\n", encoding="utf-8")
        self.commit("Change the repository README")
        retry = self.workspace / "retry"
        self.cli("build-marketplaces", "--output", retry, "--version", "auto", "--git", "--base", base)
        self.assertEqual(self.git("--git-dir", retry / "marketplaces.git", "for-each-ref", "refs/heads"), "")


if __name__ == "__main__":
    unittest.main()
