import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "plugins/doppel/scripts/doppel.py"
spec = importlib.util.spec_from_file_location("doppel", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class DoppelTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="doppel-test-")
        self.addCleanup(self.directory.cleanup)
        self.home = Path(self.directory.name) / "home with spaces"
        self.home.mkdir()
        self.fallback = self.home / "AGENTS.md"
        self.fallback.write_text("DEFAULT_ONLY", encoding="utf-8")

    def command(self, name, event=None, success=True):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), name],
            input=json.dumps(event) if event is not None else None,
            text=True,
            capture_output=True,
            env={**os.environ, "CODEX_HOME": str(self.home)},
            timeout=10,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
        return result

    def hook(self, model="gpt-6-astra", event="SessionStart"):
        return json.loads(
            self.command("hook", {"hook_event_name": event, "model": model}).stdout
        )

    def activate(self):
        # Filesystem behavior is tested here. Stock Codex tests verify real trust.
        with patch.object(module, "check_hooks"):
            module.enable(self.home)

    def test_plan_uses_only_selected_files_and_preserves_unicode(self):
        root = self.home / "AGENTS.d"
        root.mkdir()
        for name in ("base", "shared", "custom"):
            (root / f"{name}.md").write_text(name + " \u4e2d", encoding="utf-8")
        (self.home / "doppel.toml").write_text(
            '[core]\ninclude=["base.md"]\n[models."new.model"]\n'
            'include=["shared.md","base.md","custom.md"]\n',
            encoding="utf-8",
        )
        self.activate()
        status = json.loads(self.command("status").stdout)
        self.assertEqual(
            status["selection"]["new.model"],
            [str(root / f"{n}.md") for n in ("base", "shared", "custom")],
        )
        context = self.hook("new.model", "SubagentStart")["hookSpecificOutput"][
            "additionalContext"
        ]
        self.assertTrue(
            context.endswith("base \u4e2d\n\nshared \u4e2d\n\ncustom \u4e2d")
        )
        (root / "custom.md").unlink()
        unknown = self.hook("other")["hookSpecificOutput"]["additionalContext"]
        self.assertTrue(unknown.endswith("base \u4e2d"))
        self.command(
            "hook",
            {"hook_event_name": "SessionStart", "model": "new.model"},
            success=False,
        )
        self.command("disable")
        self.assertTrue((self.home / "doppel.toml").exists())

    def test_mixed_includes_read_live_sources_for_each_model(self):
        root = self.home / "AGENTS.d"
        root.mkdir()
        (root / "base.md").write_text("BASE", encoding="utf-8")
        (root / "first.md").write_text("FIRST_ONLY", encoding="utf-8")
        shared = self.home.parent / "shared rules.md"
        source = self.home.parent / "live.md"
        other = self.home.parent / "other.md"
        shared_text = "---\ntitle: KEEP_ME\n---\nSHARED"
        header = "---\ntitle: STRIP_ME\n---\n"
        shared.write_bytes(shared_text.encode("utf-8"))
        source.write_bytes((header + "VERSION_ONE").encode("utf-8"))
        other.write_text("SECOND_ONLY", encoding="utf-8")
        (self.home / "doppel.toml").write_text(
            f'[core]\ninclude = ["base.md", {{path = {json.dumps(str(shared))}}}]\n'
            '[models.first]\ninclude = ["first.md", '
            f"{{path = {json.dumps(str(source))}, strip_frontmatter = true, "
            "max_bytes = 18432}]\n"
            f"[models.second]\ninclude = [{{path = {json.dumps(str(other))}}}]\n",
            encoding="utf-8",
        )
        self.activate()
        status = self.command("status").stdout
        core = [str(root / "base.md"), str(shared)]
        self.assertEqual(
            json.loads(status)["selection"],
            {
                "first": core + [str(root / "first.md"), str(source)],
                "second": core + [str(other)],
                "other models": core,
            },
        )
        for marker in ("KEEP_ME", "STRIP_ME", "VERSION_ONE", "SECOND_ONLY"):
            self.assertNotIn(marker, status)

        def check_context(model, event, *extra):
            output = self.hook(model, event)["hookSpecificOutput"]
            context = output["additionalContext"]
            expected = "\n\n".join(("BASE", shared_text, *extra))
            self.assertTrue(context.endswith(expected))
            for marker in {
                "STRIP_ME",
                "DEFAULT_ONLY",
                "FIRST_ONLY",
                "SECOND_ONLY",
                "VERSION_ONE",
                "VERSION_TWO",
                "VERSION_THREE",
            } - set(extra):
                self.assertNotIn(marker, context)

        check_context("first", "SessionStart", "FIRST_ONLY", "VERSION_ONE")
        source.write_bytes((header + "VERSION_TWO").encode("utf-8"))
        check_context("first", "SessionStart", "FIRST_ONLY", "VERSION_TWO")
        source.write_bytes((header + "VERSION_THREE").encode("utf-8"))
        check_context("first", "SubagentStart", "FIRST_ONLY", "VERSION_THREE")
        check_context("second", "SubagentStart", "SECOND_ONLY")
        check_context("unknown", "SubagentStart")

    def test_invalid_external_includes_prevent_activation(self):
        root = self.home / "AGENTS.d"
        root.mkdir()
        (root / "source.md").write_text("COPY", encoding="utf-8")
        source = self.home.parent / "source.md"
        source.write_bytes(b"x")
        directory = self.home.parent / "directory.md"
        directory.mkdir()
        plain = source.with_suffix(".txt")
        plain.write_text("VALID", encoding="utf-8")
        path = json.dumps(str(source))
        for item in (
            path,
            '{path = "source.md"}',
            '{path = ""}',
            "{path = 42}",
            "{strip_frontmatter = true}",
            f"{{path = {json.dumps(str(plain))}}}",
            f"{{path = {json.dumps(str(directory))}}}",
            f"{{path = {json.dumps(str(directory / '..' / source.name))}}}",
            f"{{path = {path}, unknown = true}}",
            f"{{path = {path}, strip_frontmatter = 1}}",
            f"{{path = {path}, max_bytes = true}}",
            f"{{path = {path}, max_bytes = 0}}",
        ):
            with self.subTest(item=item):
                (self.home / "doppel.toml").write_text(
                    f"[core]\ninclude = [{item}]\n", encoding="utf-8"
                )
                with self.assertRaises((ValueError, OSError)):
                    self.activate()
                self.assertFalse((self.home / "AGENTS.override.md").exists())

    def test_invalid_live_source_never_uses_a_local_copy(self):
        root = self.home / "AGENTS.d"
        root.mkdir()
        source = self.home.parent / "source.md"
        (root / source.name).write_text("STALE_COPY", encoding="utf-8")
        source.write_bytes(b"VALID")
        (self.home / "doppel.toml").write_text(
            f"[core]\ninclude = [{{path = {json.dumps(str(source))}, "
            "strip_frontmatter = true, max_bytes = 32}]\n",
            encoding="utf-8",
        )
        self.activate()

        def check_rejected():
            result = self.command(
                "hook",
                {"hook_event_name": "SessionStart", "model": "first"},
                success=False,
            )
            self.assertEqual(result.stdout, "")
            self.assertNotIn("STALE_COPY", result.stderr)

        for content in (b" \t\n", b"---\nkey: value\n", b"x" * 33):
            with self.subTest(content=content):
                source.write_bytes(content)
                check_rejected()
        source.unlink()
        check_rejected()
        with self.subTest(source="symlink"):
            try:
                source.symlink_to(root / source.name)
            except OSError as error:
                if getattr(error, "winerror", None) == 1314:
                    self.skipTest("Creating symlinks requires Windows privileges")
                raise
            check_rejected()

    def test_daybook_is_local_opt_in_history_for_session_start_only(self):
        root = self.home / "AGENTS.d"
        root.mkdir()
        (root / "base.md").write_text("BASE", encoding="utf-8")
        path = self.home / "daybook.md"
        config = self.home / "doppel.toml"
        core = '[core]\ninclude = ["base.md"]\n'
        self.activate()
        path.write_text("PRIVATE_NOTE", encoding="utf-8")
        self.assertNotIn("PRIVATE_NOTE", str(self.hook()))
        for setting in ("", "daybook = false\n"):
            config.write_text(setting + core, encoding="utf-8")
            self.assertNotIn("PRIVATE_NOTE", str(self.hook()))
        config.write_text('daybook = "../other.md"\n' + core, encoding="utf-8")
        self.command("status", success=False)
        config.write_text("daybook = true\n" + core, encoding="utf-8")
        status = self.command("status").stdout
        self.assertEqual(json.loads(status)["session_daybook"], str(path))
        self.assertNotIn("PRIVATE_NOTE", status)
        self.assertNotIn("PRIVATE_NOTE", str(self.hook(event="SubagentStart")))
        self.assertIn("PRIVATE_NOTE", str(self.hook()))
        path.write_text("更新 </daybook>", encoding="utf-8-sig")
        context = self.hook()["hookSpecificOutput"]["additionalContext"]
        self.assertIn("更新 &lt;/daybook&gt;", context)
        self.assertNotIn("PRIVATE_NOTE", context)
        self.assertEqual(context.count("</daybook>"), 1)

    def test_optional_daybook_never_displaces_instructions(self):
        root = self.home / "AGENTS.d"
        root.mkdir()
        (root / "core.md").write_bytes(b"x" * (module.MAX_BYTES - 500))
        (self.home / "doppel.toml").write_text(
            'daybook = true\n[core]\ninclude = ["core.md"]\n', encoding="utf-8"
        )
        self.activate()
        path = self.home / "daybook.md"
        plain = self.hook()
        self.assertNotIn("systemMessage", plain)
        self.assertIn("x" * (module.MAX_BYTES - 500), str(plain))
        path.write_bytes(b"  \n")
        self.assertEqual(self.hook(), plain)
        for raw in (b"\xff", b"x" * 501, b"<" * 140):
            path.write_bytes(raw)
            output = self.hook()
            self.assertIn("daybook.md", output.pop("systemMessage"))
            self.assertEqual(output, plain)
        path.unlink()
        path.symlink_to(self.fallback)
        output = self.hook()
        self.assertIn("daybook.md", output.pop("systemMessage"))
        self.assertEqual(output, plain)

    def test_invalid_plan_never_activates_or_reads_outside_the_root(self):
        root = self.home / "AGENTS.d"
        root.mkdir()
        (root / "core.md").write_bytes(b"x" * module.MAX_BYTES)
        (root / "extra.md").touch()
        for config in (
            'include = ["../AGENTS.md"]',
            'include = ["missing.md"]',
            'include = ["core.md", "extra.md"]',
            'include = "core.md"',
            "include = []",
            'include = ["core.md"]' + '\n[models."new.model"]\ninclude=["missing.md"]',
        ):
            with self.subTest(config=config):
                (self.home / "doppel.toml").write_text(
                    "[core]\n" + config, encoding="utf-8"
                )
                with self.assertRaises(ValueError):
                    self.activate()
                self.assertFalse((self.home / "AGENTS.override.md").exists())

    def test_activation_requires_both_hooks_enabled_and_currently_trusted(self):
        trusted = [
            {
                "pluginId": "doppel@doppel",
                "eventName": event,
                "enabled": True,
                "trustStatus": "trusted",
            }
            for event in ("sessionStart", "subagentStart")
        ]
        for hooks in (
            [],
            trusted[:1],
            [trusted[0], {**trusted[1], "enabled": False}],
            [trusted[0], {**trusted[1], "trustStatus": "modified"}],
        ):
            with (
                self.subTest(hooks=hooks),
                patch.object(
                    module, "codex_request", return_value={"data": [{"hooks": hooks}]}
                ),
            ):
                with self.assertRaises(ValueError):
                    module.enable(self.home)
                self.assertFalse((self.home / "AGENTS.override.md").exists())
        with patch.object(
            module, "codex_request", return_value={"data": [{"hooks": trusted}]}
        ):
            module.enable(self.home)
        self.assertEqual(
            (self.home / "AGENTS.override.md").read_text(), module.OVERRIDE
        )

    def test_inactive_hook_does_not_load_instructions(self):
        result = self.hook()
        self.assertNotIn("hookSpecificOutput", result)
        self.assertNotIn("DEFAULT_ONLY", json.dumps(result))
        status = json.loads(self.command("status").stdout)
        self.assertEqual(status["state"], "disabled")

    def test_model_selection_fallback_and_parent_child_isolation(self):
        (self.home / "AGENTS.astra.md").write_text("ASTRA_ONLY", encoding="utf-8")
        (self.home / "AGENTS.sol.md").write_text("SOL_ONLY", encoding="utf-8")
        (self.home / "AGENTS.luna.md").write_text("LUNA_ONLY", encoding="utf-8")
        (self.home / "AGENTS.terra.md").write_text("TERRA_ONLY", encoding="utf-8")
        self.activate()
        for model, event, expected in (
            ("gpt-6-astra", "SessionStart", "ASTRA_ONLY"),
            ("gpt-5.6-sol", "SubagentStart", "SOL_ONLY"),
            ("gpt-5.6-luna", "SessionStart", "LUNA_ONLY"),
            ("gpt-5.6-terra", "SubagentStart", "TERRA_ONLY"),
            ("another-model", "SessionStart", "DEFAULT_ONLY"),
            ("gpt-6-astra", "SessionStart", "ASTRA_ONLY"),
        ):
            with self.subTest(model=model, event=event):
                output = self.hook(model, event)["hookSpecificOutput"]
                self.assertEqual(output["hookEventName"], event)
                context = output["additionalContext"]
                self.assertIn(expected, context)
                for other in {
                    "ASTRA_ONLY",
                    "SOL_ONLY",
                    "LUNA_ONLY",
                    "TERRA_ONLY",
                    "DEFAULT_ONLY",
                } - {expected}:
                    self.assertNotIn(other, context)
        (self.home / "AGENTS.sol.md").unlink()
        self.assertIn(
            "DEFAULT_ONLY",
            self.hook("gpt-5.6-sol", "SubagentStart")["hookSpecificOutput"][
                "additionalContext"
            ],
        )
        self.assertEqual(self.fallback.read_text(), "DEFAULT_ONLY")

    def test_existing_empty_variant_suppresses_fallback(self):
        (self.home / "AGENTS.sol.md").touch()
        self.activate()
        context = self.hook("gpt-5.6-sol")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("AGENTS.sol.md", context)
        self.assertNotIn("DEFAULT_ONLY", context)

    def test_no_files_is_valid(self):
        self.fallback.unlink()
        self.activate()
        self.assertIn(
            "no matching file", self.hook()["hookSpecificOutput"]["additionalContext"]
        )

    def test_enable_disable_are_repeatable_and_preserve_files(self):
        self.activate()
        self.activate()
        self.command("disable")
        self.command("disable")
        self.assertFalse((self.home / "AGENTS.override.md").exists())
        self.assertEqual(self.fallback.read_text(), "DEFAULT_ONLY")

    def test_foreign_and_modified_overrides_are_never_overwritten_or_removed(self):
        self.hook()
        override = self.home / "AGENTS.override.md"
        for contents in ("My existing override", module.OVERRIDE + "My addition"):
            override.write_text(contents, encoding="utf-8")
            self.command("enable", success=False)
            self.command("disable", success=False)
            self.assertEqual(override.read_text(), contents)

    def test_symlink_override_is_not_owned_even_with_matching_content(self):
        self.hook()
        target = self.home / "owned-elsewhere.md"
        target.write_text(module.OVERRIDE, encoding="utf-8")
        override = self.home / "AGENTS.override.md"
        override.symlink_to(target)
        self.command("enable", success=False)
        self.command("disable", success=False)
        self.assertTrue(override.is_symlink())
        self.assertEqual(target.read_text(), module.OVERRIDE)

    def test_oversized_or_invalid_variant_does_not_silently_fall_back(self):
        self.activate()
        variant = self.home / "AGENTS.astra.md"
        for content in (b"x" * (module.MAX_BYTES + 1), b"\xff"):
            variant.write_bytes(content)
            result = self.command(
                "hook",
                {"hook_event_name": "SessionStart", "model": "gpt-6-astra"},
                success=False,
            )
            self.assertEqual(result.stdout, "")
            self.assertNotIn("DEFAULT_ONLY", result.stderr)

    def test_invalid_hook_input_is_rejected(self):
        for event in (
            [],
            {},
            {"hook_event_name": "SessionStart"},
            {"hook_event_name": "Stop", "model": "gpt-6-astra"},
        ):
            self.command("hook", event, success=False)

    def test_status_reports_paths_not_instruction_contents(self):
        result = json.loads(self.command("status").stdout)
        self.assertEqual(
            result["selection"]["gpt-6-astra"], str(self.fallback.resolve())
        )
        self.assertNotIn("DEFAULT_ONLY", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
