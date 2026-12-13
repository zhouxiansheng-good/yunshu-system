import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / "scripts" / "yunshu.py"
ISOLATED_HOME = """\
import os
from pathlib import Path
import runpy
import sys

Path.home = lambda root=Path(sys.argv[1]): root
os.environ.pop("YUNSHU_LIBRARY", None)
sys.argv[:] = sys.argv[2:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


class AssetLocatorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.home = self.root / "home"
        self.external = self.root / "外部资料"
        self.legacy = self.root / "skill"
        for name in ("yunshu.py", "naming.py", "assets.py"):
            destination = self.legacy / "scripts" / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(CLI.with_name(name), destination)

    def write(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf-8")
        return path

    def config(self, **settings):
        self.write(self.home / ".yunshu" / "config.json", json.dumps(settings))

    def brand(self, base, identifier="only-this", **files):
        folder = base / identifier
        return self.write(folder / "manifest.json", json.dumps({
            "id": identifier,
            "files": files or {"design": "DESIGN.md", "tokens": "tokens.css"},
        }))

    def command(self, *args, cli=None, exit_code=0):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "-c", ISOLATED_HOME, str(self.home),
             str(cli or self.legacy / "scripts" / "yunshu.py"), *args],
            capture_output=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, exit_code, result.stdout + result.stderr)
        value = json.loads(result.stdout)
        self.assertEqual(value["ok"], exit_code == 0)
        return value

    def test_explicit_selection_wins_over_config_and_reads_one_brand(self):
        base = self.external / "design-systems"
        manifest = self.brand(base)
        design = self.write(manifest.parent / "DESIGN.md", "one design")
        tokens = self.write(manifest.parent / "tokens.css", ":root {}")
        self.write(base / "ignore-this" / "manifest.json", "not JSON")
        self.config(assets_dir=str(self.root / "invalid-alternative"))
        value = self.command("assets", "brand", "only-this", "--assets-dir", str(self.external))
        self.assertEqual((value["status"], value["source"]), ("available", "explicit"))
        self.assertEqual(value["files"], {"manifest": str(manifest), "design": str(design), "tokens": str(tokens)})

    def test_config_visual_lists_manifest_or_exact_named_catalog(self):
        visual = self.external / "visual-references"
        manifest = self.write(visual / "manifest.json", json.dumps({"categories": [
            {"slug": "poster-flyer", "file": "poster.json"},
            {"slug": "unrelated", "file": "missing.json"},
        ]}))
        catalog = self.write(visual / "poster.json", '[{"id":1}]')
        self.config(assets_dir=str(self.external))
        index = self.command("assets", "visual", "manifest")
        result = self.command("assets", "visual", "poster-flyer")
        self.assertEqual(index["files"], {"manifest": str(manifest)})
        self.assertEqual(result["source"], "config")
        self.assertEqual(result["files"], {"manifest": str(manifest), "catalog": str(catalog)})
        self.assertEqual(self.command("assets", "visual", "unrelated")["status"], "missing")

    def test_unset_or_missing_root_does_not_scan_unrelated_stores(self):
        command = ("assets", "brand", "only-this")
        self.assertEqual(self.command(*command)["status"], "not_configured")
        manifest = self.brand(self.legacy / "domain-templates" / "design" / "design-systems")
        self.write(manifest.parent / "DESIGN.md", "# legacy")
        self.write(manifest.parent / "tokens.css", ":root {}")
        self.assertEqual(self.command(*command)["source"], "legacy")
        self.config(assets_dir=str(self.external))
        value = self.command(*command)
        self.assertEqual((value["status"], value["source"]), ("missing", "config"))

    def test_invalid_root_identifier_or_manifest_path_fails(self):
        command = ("assets", "brand", "only-this")
        relative = self.command(*command, "--assets-dir", "relative", exit_code=2)
        self.assertIn("absolute asset directory", relative["error"])
        invalid = self.command("assets", "brand", "../only-this", exit_code=2)
        self.assertIn("asset ID", invalid["error"])
        self.brand(self.external / "design-systems", design="../some-other-brand/DESIGN.md")
        rejected = self.command(*command, "--assets-dir", str(self.external), exit_code=2)
        self.assertIn("Invalid asset path", rejected["error"])

    def test_selected_link_cannot_escape_configured_root(self):
        target = self.write(self.root / "outside" / "DESIGN.md", "# outside")
        manifest = self.brand(self.external / "design-systems", design="DESIGN.md")
        try:
            (manifest.parent / "DESIGN.md").symlink_to(target)
        except OSError as error:
            self.skipTest(f"OS did not allow creating a fixture symlink: {error}")
        result = self.command("assets", "brand", "only-this", "--assets-dir", str(self.external), exit_code=2)
        self.assertIn("escapes root", result["error"])

    def test_assets_only_config_keeps_normal_offline_start_working(self):
        self.config(assets_dir=str(self.external))
        project = self.root / "project"
        project.mkdir()
        result = self.command("start", "--root", str(project), "--project", "sample",
                              "--domain", "software", "--mode", "execute", "--query", "增加过滤控件",
                              "--offline", cli=CLI)
        self.assertEqual(Path(result["library"]), CLI.parents[1] / "library")
        self.assertEqual(list(project.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
