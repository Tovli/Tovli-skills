from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree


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
        self.plan = {"schema_version": "9.9", "diagrams": "unknown structure"}
        path = self.write_plan()
        result = self.run_tool("render", path)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("unsupported plan format '9.9'", result.stderr)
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


    def load_refund(self):
        self.plan = json.loads((SKILL / "examples/refund-plan.json").read_text(encoding="utf-8"))
        return self.plan["business_models"]

    def test_business_models_upgrade_preserves_embedded_tla(self):
        legacy = self.model
        self.load_refund()
        self.plan["diagrams"].append(legacy)
        path = self.write_plan()
        result = self.run_tool("render", path, use_schema=HAS_JSONSCHEMA)
        self.assertEqual(result.returncode, 0, result.stderr)
        page = path.with_suffix(".html").read_text(encoding="utf-8")
        embedded = page.split('id="plan-data" type="application/json">')[1].split("</script>")[0]
        self.assertEqual(json.loads(embedded), self.plan)
        self.plan["schema_version"] = "1.1"
        self.assertIn("requires format 1.2", self.run_tool("validate", self.write_plan()).stderr)

    def test_invalid_process_case_and_trace_fail_without_schema(self):
        process, case, _ = self.load_refund()
        process["edges"].pop()
        case["items"][0]["entry"] = ""
        self.plan["traceability"][0]["model_ids"] = ["missing"]
        result = self.run_tool("validate", self.write_plan())
        self.assertEqual(result.returncode, 1)
        for diagnostic in ("without a path to an end", "entry", "model_ids"):
            self.assertIn(diagnostic, result.stderr)

    def test_dmn_overlap_gap_and_priority(self):
        _, _, table = self.load_refund()
        table["rules"][0]["when"] = ["Within 30 days", "-"]
        result = self.run_tool("validate", self.write_plan())
        self.assertEqual(result.returncode, 1)
        self.assertIn("overlapping UNIQUE", result.stderr)
        self.assertIn("uncovered input", result.stderr)
        table["hit_policy"] = "FIRST"
        result = self.run_tool("validate", self.write_plan())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("shadowed FIRST rule R2", result.stderr)

    def test_trace_checks_source_identity_and_project_boundary(self):
        self.load_refund()
        record = {"id": "FR-01", "title": "Eligibility", "kind": "requirement", "url": "prd.md#policy"}
        self.plan["steps"]["records"] = [record]
        self.plan["traceability"][0]["record_ids"] = ["FR-01"]
        source = self.directory / "prd.md"
        source.write_text("## FR-01 Eligibility", encoding="utf-8")
        args = ["validate", self.write_plan(), "--project-root", self.directory]
        self.assertEqual(self.run_tool(*args).returncode, 0)
        source.write_text("## FR-010 Another rule", encoding="utf-8")
        self.assertIn("ID missing", self.run_tool(*args).stderr)
        record["url"] = "../prd.md"
        self.write_plan()
        self.assertIn("out-of-project", self.run_tool(*args).stderr)

    def test_model_interchange(self):
        models = self.load_refund()
        path = self.write_plan()
        expected = {"bpmn": "exclusiveGateway", "cmmn": "discretionaryItem", "dmn": "decisionTable"}
        for model in models:
            kind = model["type"]
            out = self.directory / ("refund." + kind)
            result = subprocess.run(
                [sys.executable, "-B", str(SKILL / "scripts/export_model.py"), str(path), model["id"], str(out)],
                text=True, capture_output=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIsNotNone(ElementTree.parse(out).find(".//{*}" + expected[kind]))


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
