from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugins/tovli-planning/skills/tovli-plan"
EXAMPLE = SKILL / "examples" / "sample-plan.json"
HAS_JSONSCHEMA = find_spec("jsonschema") is not None


class PlanValidationTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.plan = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.model = next(diagram for diagram in self.plan["diagrams"] if diagram["type"] == "tla_plus")

    def run_tool(self, *args, use_schema=False):
        flags = ["-B"] if use_schema else ["-B", "-I", "-S"]
        return subprocess.run(
            [sys.executable, *flags, str(SKILL / "scripts" / "plan_tool.py"), *map(str, args)],
            text=True, capture_output=True, check=False,
        )

    def write_plan(self):
        path = self.directory / "plan.json"
        path.write_text(json.dumps(self.plan), encoding="utf-8")
        return path

    def test_existing_format_and_tla_example_validate_without_jsonschema(self):
        legacy = ROOT / "planning" / "PLAN-001-install-tovli-skills-in-codex-and-claude.json"
        for path in (legacy, EXAMPLE):
            with self.subTest(path=path.name):
                result = self.run_tool("validate", path)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("absent from tla_source", result.stderr)

    def test_new_blank_plan_uses_legacy_format(self):
        path = self.directory / "blank.json"
        result = self.run_tool("init", path)
        self.assertEqual(result.returncode, 0, result.stderr)
        blank = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(blank["schema_version"], "1.0")
        self.assertEqual(blank["diagrams"], [])

    def test_unsupported_version_is_reported_before_reading_new_fields(self):
        self.plan = {"schema_version": "1.2", "diagrams": "unknown structure"}
        path = self.write_plan()
        result = self.run_tool("render", path)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("unsupported plan format '1.2'", result.stderr)
        self.assertFalse(path.with_suffix(".html").exists())

    def test_format_1_0_rejects_tla_diagrams(self):
        self.plan["schema_version"] = "1.0"
        result = self.run_tool("validate", self.write_plan())
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("TLA+ diagrams require format 1.1", result.stderr)
        if HAS_JSONSCHEMA:
            from jsonschema import Draft202012Validator
            schema = json.loads((SKILL / "references" / "plan.schema.json").read_text(encoding="utf-8"))
            self.assertFalse(Draft202012Validator(schema).is_valid(self.plan))

    def test_disconnected_cycle_is_rejected(self):
        self.model["nodes"].append({"id": "orphan", "label": "Orphan"})
        self.model["edges"].append({"from": "orphan", "to": "orphan", "label": "StayPublished"})
        result = self.run_tool("validate", self.write_plan())
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("states unreachable from Init: orphan", result.stderr)

    def test_action_in_comments_or_strings_still_warns(self):
        self.model["edges"][0]["label"] = "NoSuchAction"
        self.model["tla_source"] = self.model["tla_source"].replace(
            "====\n", '\n\\* NoSuchAction\n(* (* nested *) NoSuchAction *)\n'
            'Message == "NoSuchAction"\n====\n',
        )
        path = self.write_plan()
        result = self.run_tool("validate", path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("action 'NoSuchAction' is absent from tla_source", result.stderr)
        if HAS_JSONSCHEMA:
            strict = self.run_tool("validate", path, "--strict", use_schema=True)
            self.assertEqual(strict.returncode, 1, strict.stderr)
            self.assertIn("action 'NoSuchAction' is absent from tla_source", strict.stderr)

    @unittest.skipUnless(HAS_JSONSCHEMA, "jsonschema is optional")
    def test_schema_reports_a_structural_error_once(self):
        del self.model["initial_state_ids"]
        result = self.run_tool("validate", self.write_plan(), use_schema=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        errors = [line for line in result.stderr.splitlines() if line.startswith("ERROR:")]
        self.assertEqual(len(errors), 1, result.stderr)
        self.assertIn("initial_state_ids", errors[0])


class PlanSkillMirrorTests(unittest.TestCase):
    def test_repo_local_copy_matches_distributed_skill(self):
        def tracked(p):
            paths = subprocess.check_output(["git", "ls-files", "-z", "--", p], cwd=ROOT, text=True)
            return {Path(path).relative_to(p) for path in paths.split("\0") if path}

        source, mirror = SKILL.relative_to(ROOT), ".agents/skills/tovli-plan"
        source_files = tracked(source)
        self.assertIn(Path("SKILL.md"), source_files)
        self.assertEqual(source_files, tracked(mirror))
        for path in sorted(source_files):
            with self.subTest(path=path):
                self.assertTrue((ROOT / source / path).read_bytes() == (ROOT / mirror / path).read_bytes(),
                                f"Sync {path} to {mirror}")
