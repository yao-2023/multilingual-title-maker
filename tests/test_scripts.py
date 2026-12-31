import http.server
import json
import subprocess
import sys
import threading
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_DIR / "scripts"


def run_script(name, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *map(str, args)],
        text=True,
        capture_output=True,
    )


def make_png(path, size, draw_fn):
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(img))
    img.save(path)


class ValidateDecoLayerTests(unittest.TestCase):
    def test_line_layer_ok_and_missing_line_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            golden = root / "golden.png"
            cand_ok = root / "cand-ok.png"
            cand_bad = root / "cand-bad.png"

            def draw_line(d):
                d.rectangle((5, 40, 195, 41), fill=(205, 155, 105, 120))

            make_png(golden, (200, 100), draw_line)
            make_png(cand_ok, (200, 100), draw_line)
            make_png(
                cand_bad,
                (200, 100),
                lambda d: d.rectangle((5, 40, 10, 60), fill=(205, 155, 105, 120)),
            )

            res = run_script(
                "validate_deco_layers.py",
                "--candidate", cand_ok,
                "--golden", golden,
                "--check-golden-wide-lines",
                "--out", root / "ok.json",
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertTrue(json.loads((root / "ok.json").read_text())["ok"])

            res = run_script(
                "validate_deco_layers.py",
                "--candidate", cand_bad,
                "--golden", golden,
                "--check-golden-wide-lines",
                "--out", root / "bad.json",
            )
            self.assertNotEqual(res.returncode, 0)
            report = json.loads((root / "bad.json").read_text())
            self.assertFalse(report["ok"])
            failed = [c["name"] for c in report["checks"] if not c["ok"]]
            self.assertIn("wide_rows", failed)

    def test_edge_alpha_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            golden = root / "golden.png"
            cand = root / "cand.png"
            make_png(golden, (200, 100), lambda d: d.rectangle((20, 20, 180, 80), fill=(200, 200, 200, 255)))
            make_png(cand, (200, 100), lambda d: d.rectangle((20, 0, 180, 80), fill=(200, 200, 200, 255)))
            res = run_script(
                "validate_deco_layers.py",
                "--candidate", cand,
                "--golden", golden,
                "--edge-threshold", 2,
                "--edge-tolerance", 10,
                "--out", root / "edge.json",
            )
            self.assertNotEqual(res.returncode, 0)
            report = json.loads((root / "edge.json").read_text())
            failed = [c["name"] for c in report["checks"] if not c["ok"]]
            self.assertIn("edge_alpha", failed)


class CheckGeneratedTitleTests(unittest.TestCase):
    def test_clean_and_cut(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            good = root / "good.png"
            cut = root / "cut.png"
            make_png(good, (200, 100), lambda d: d.rectangle((40, 20, 160, 80), fill=(220, 170, 100, 255)))
            make_png(cut, (200, 100), lambda d: d.rectangle((40, 0, 160, 80), fill=(220, 170, 100, 255)))

            res = run_script("check_generated_title.py", "--image", good, "--out", root / "good.json")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertTrue(json.loads((root / "good.json").read_text())["ok"])

            res = run_script("check_generated_title.py", "--image", cut, "--out", root / "cut.json")
            self.assertNotEqual(res.returncode, 0)
            report = json.loads((root / "cut.json").read_text())
            failed = {c["name"] for c in report["checks"] if not c["ok"]}
            self.assertIn("truncation", failed)
            self.assertIn("safe_margin", failed)
            self.assertIn("edge_alpha", failed)

    def test_background_residue_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            clean = root / "clean.png"
            bad = root / "bad.png"
            make_png(clean, (200, 100), lambda d: d.rectangle((40, 20, 160, 80), fill=(255, 255, 255, 255)))

            def draw_bad(d):
                d.rectangle((40, 20, 160, 80), fill=(254, 232, 207, 255))
                d.rectangle((60, 30, 140, 70), fill=(255, 255, 255, 255))

            make_png(bad, (200, 100), draw_bad)
            res = run_script("check_generated_title.py", "--image", clean, "--out", root / "clean.json")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            res = run_script("check_generated_title.py", "--image", bad, "--out", root / "bad.json")
            self.assertNotEqual(res.returncode, 0)
            report = json.loads((root / "bad.json").read_text())
            failed = {c["name"] for c in report["checks"] if not c["ok"]}
            self.assertIn("background_residue", failed)


class CliSmokeTests(unittest.TestCase):
    def test_help(self):
        for name in ["inspect_psd.py", "extract_title_layers.py"]:
            res = run_script(name, "--help")
            self.assertEqual(res.returncode, 0, res.stderr)


class PromptBuilderTests(unittest.TestCase):
    def test_builds_prompts_with_hard_constraint(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "spec.json").write_text(json.dumps({"languages": ["CN", "EN", "TH"]}), encoding="utf-8")
            trans = {"CN": {"title": "年度回顾"}, "EN": {"title": "Year in Review"}, "TH": {"title": "สรุปความทรงจำแห่งปี"}}
            (root / "t.json").write_text(json.dumps(trans, ensure_ascii=False), encoding="utf-8")
            ref = root / "ref.png"
            make_png(ref, (20, 10), lambda d: d.rectangle((2, 2, 18, 8), fill=(255, 255, 255, 255)))
            res = run_script(
                "mivo_prompt_builder.py",
                "--spec", root / "spec.json",
                "--translations", root / "t.json",
                "--reference", ref,
                "--out", root / "p.json",
                "--negative", "Do not add an extra brown stroke.",
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            data = json.loads((root / "p.json").read_text(encoding="utf-8"))
            self.assertEqual(data["count"], 2)
            self.assertEqual([i["code"] for i in data["items"]], ["EN", "TH"])
            prompt = data["items"][0]["prompt"]
            self.assertIn("Year in Review", prompt)
            self.assertIn("strictly copied", prompt)
            self.assertIn("brown stroke", prompt)
            self.assertIn("letterform character", prompt)

    def test_style_notes_negatives_and_mandatory_line_break(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            spec = {
                "languages": ["CN", "EN"],
                "mivo": {
                    "styleNotes": "LETTERFORM: chubby rounded bouncy lettering",
                    "negatives": ["Do not fill the gaps between letters with cream"],
                },
            }
            (root / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
            trans = {"CN": {"title": "年度回顾"}, "EN": {"title": "Year in Review"}}
            (root / "t.json").write_text(json.dumps(trans, ensure_ascii=False), encoding="utf-8")
            ref = root / "ref.png"
            make_png(ref, (20, 10), lambda d: d.rectangle((2, 2, 18, 8), fill=(255, 255, 255, 255)))
            res = run_script(
                "mivo_prompt_builder.py",
                "--spec", root / "spec.json",
                "--translations", root / "t.json",
                "--reference", ref,
                "--out", root / "p.json",
                "--line-break", "EN=Year in|Review",
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            data = json.loads((root / "p.json").read_text(encoding="utf-8"))
            prompt = data["items"][0]["prompt"]
            self.assertIn("LINE LAYOUT (MANDATORY)", prompt)
            self.assertIn('Line 1 = "Year in"', prompt)
            self.assertIn('Line 2 = "Review"', prompt)
            self.assertIn("chubby rounded bouncy lettering", prompt)
            self.assertIn("fill the gaps between letters with cream", prompt)

    def test_rejects_malformed_line_break(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "spec.json").write_text(json.dumps({"languages": ["CN", "EN"]}), encoding="utf-8")
            (root / "t.json").write_text(json.dumps({"CN": {"title": "年度"}, "EN": {"title": "Year in Review"}}), encoding="utf-8")
            ref = root / "ref.png"
            make_png(ref, (20, 10), lambda d: d.rectangle((2, 2, 18, 8), fill=(255, 255, 255, 255)))
            for bad in ("EN=A|B|C", "EN=A|", "EN=|B"):
                res = run_script(
                    "mivo_prompt_builder.py",
                    "--spec", root / "spec.json",
                    "--translations", root / "t.json",
                    "--reference", ref,
                    "--out", root / "p.json",
                    "--line-break", bad,
                )
                self.assertNotEqual(res.returncode, 0, bad)

    def test_line_break_read_from_spec_and_cli_overrides(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            spec = {"languages": ["CN", "EN", "DE"],
                    "lineBreak": {"EN": "Year in|Review", "DE": ["Jahr im", "Rückblick"]}}
            (root / "spec.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            trans = {"CN": {"title": "年度回顾"}, "EN": {"title": "Year in Review"},
                     "DE": {"title": "Jahr im Rückblick"}}
            (root / "t.json").write_text(json.dumps(trans, ensure_ascii=False), encoding="utf-8")
            ref = root / "ref.png"
            make_png(ref, (20, 10), lambda d: d.rectangle((2, 2, 18, 8), fill=(255, 255, 255, 255)))
            res = run_script(
                "mivo_prompt_builder.py",
                "--spec", root / "spec.json",
                "--translations", root / "t.json",
                "--reference", ref,
                "--out", root / "p.json",
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            data = json.loads((root / "p.json").read_text(encoding="utf-8"))
            by_code = {i["code"]: i for i in data["items"]}
            self.assertIn('Line 1 = "Year in"', by_code["EN"]["prompt"])
            self.assertIn('Line 2 = "Review"', by_code["EN"]["prompt"])
            self.assertIn('Line 1 = "Jahr im"', by_code["DE"]["prompt"])
            self.assertIn('Line 2 = "Rückblick"', by_code["DE"]["prompt"])
            # 命令行覆盖 spec
            res = run_script(
                "mivo_prompt_builder.py",
                "--spec", root / "spec.json",
                "--translations", root / "t.json",
                "--reference", ref,
                "--out", root / "p2.json",
                "--line-break", "EN=Year|in Review",
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            data = json.loads((root / "p2.json").read_text(encoding="utf-8"))
            prompt = {i["code"]: i for i in data["items"]}["EN"]["prompt"]
            self.assertIn('Line 1 = "Year"', prompt)
            self.assertIn('Line 2 = "in Review"', prompt)

    def test_rejects_malformed_spec_line_break_and_mivo_block(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "t.json").write_text(json.dumps({"CN": {"title": "年度"}, "EN": {"title": "Year in Review"}}), encoding="utf-8")
            ref = root / "ref.png"
            make_png(ref, (20, 10), lambda d: d.rectangle((2, 2, 18, 8), fill=(255, 255, 255, 255)))
            (root / "spec.json").write_text(json.dumps({"languages": ["EN"], "lineBreak": {"EN": "only one line"}}), encoding="utf-8")
            res = run_script("mivo_prompt_builder.py", "--spec", root / "spec.json",
                             "--translations", root / "t.json", "--reference", ref, "--out", root / "p.json")
            self.assertNotEqual(res.returncode, 0)
            (root / "spec.json").write_text(json.dumps({"languages": ["EN"], "mivo": "not-an-object"}), encoding="utf-8")
            res = run_script("mivo_prompt_builder.py", "--spec", root / "spec.json",
                             "--translations", root / "t.json", "--reference", ref, "--out", root / "p.json")
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("mivo", res.stderr + res.stdout)


class ComposeAndValidateTests(unittest.TestCase):
    def _fixture(self, root):
        spec = {
            "languages": ["EN"],
            "frame": {"width": 200, "height": 100},
            "assetCanvas": {"width": 100, "height": 50, "anchor": [0, 0]},
            "titleRegion": {"x": 0, "y": 10, "width": 100, "height": 50},
            "textRules": {"maxLines": 3},
            "layers": [
                {"name": "标题装饰 / 线谱", "type": "image", "z": 0, "tightAlpha": True},
                {"name": "主标题", "type": "image", "z": 1},
                {"name": "副标题 / 文字", "type": "text", "z": 2},
            ],
        }
        (root / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
        make_png(root / "deco.png", (100, 50), lambda d: d.rectangle((10, 20, 59, 29), fill=(200, 150, 100, 255)))
        make_png(root / "title.png", (100, 50), lambda d: d.rectangle((5, 5, 95, 45), fill=(220, 180, 90, 255)))
        compose = {
            "languages": {
                "EN": {
                    "layers": [
                        {"name": "标题装饰 / 线谱", "type": "image", "file": str(root / "deco.png")},
                        {"name": "主标题", "type": "image", "file": str(root / "title.png"), "fit": "titleRegion"},
                        {"name": "副标题 / 文字", "type": "text", "text": "Hello wonderful world", "fontSize": 10,
                         "x": 5, "y": 60, "maxWidth": 60},
                    ]
                }
            }
        }
        (root / "compose.json").write_text(json.dumps(compose), encoding="utf-8")

    def test_compose_then_validate(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._fixture(root)
            res = run_script("compose_frames.py", "--spec", root / "spec.json", "--compose", root / "compose.json",
                             "--out", root / "out", "--no-preview")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            manifest = json.loads((root / "out" / "manifest.json").read_text(encoding="utf-8"))
            layers = manifest["languages"]["EN"]["layers"]
            deco = layers[0]
            self.assertAlmostEqual(deco["x"], 10.0, places=1)
            self.assertAlmostEqual(deco["y"], 30.0, places=1)
            self.assertAlmostEqual(deco["width"], 50.0, places=1)
            self.assertAlmostEqual(deco["height"], 10.0, places=1)
            text_layer = layers[2]
            self.assertLessEqual(text_layer["lineCount"], 3)
            self.assertGreaterEqual(text_layer["lineCount"], 2)

            res = run_script("validate_outputs.py", "--spec", root / "spec.json",
                             "--manifest", root / "out" / "manifest.json", "--out", root / "val.json")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertTrue(json.loads((root / "val.json").read_text(encoding="utf-8"))["ok"])

    def test_validate_catches_out_of_frame(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._fixture(root)
            run_script("compose_frames.py", "--spec", root / "spec.json", "--compose", root / "compose.json",
                       "--out", root / "out", "--no-preview")
            mpath = root / "out" / "manifest.json"
            manifest = json.loads(mpath.read_text(encoding="utf-8"))
            manifest["languages"]["EN"]["layers"][0]["x"] = 190
            mpath.write_text(json.dumps(manifest), encoding="utf-8")
            res = run_script("validate_outputs.py", "--spec", root / "spec.json", "--manifest", mpath,
                             "--out", root / "val.json")
            self.assertNotEqual(res.returncode, 0)
            report = json.loads((root / "val.json").read_text(encoding="utf-8"))
            self.assertFalse(report["ok"])

    def test_validate_catches_title_over_max_width(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._fixture(root)
            spec_path = root / "spec.json"
            spec = json.loads(spec_path.read_text(encoding="utf-8"))
            spec["maxTitleWidth"] = 50
            spec_path.write_text(json.dumps(spec), encoding="utf-8")
            run_script("compose_frames.py", "--spec", spec_path, "--compose", root / "compose.json",
                       "--out", root / "out", "--no-preview")
            res = run_script("validate_outputs.py", "--spec", spec_path,
                             "--manifest", root / "out" / "manifest.json", "--out", root / "val.json")
            self.assertNotEqual(res.returncode, 0)
            report = json.loads((root / "val.json").read_text(encoding="utf-8"))
            self.assertFalse(report["ok"])

    def test_validate_max_title_width_zero_is_respected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._fixture(root)
            spec_path = root / "spec.json"
            spec = json.loads(spec_path.read_text(encoding="utf-8"))
            spec["maxTitleWidth"] = 0
            spec_path.write_text(json.dumps(spec), encoding="utf-8")
            run_script("compose_frames.py", "--spec", spec_path, "--compose", root / "compose.json",
                       "--out", root / "out", "--no-preview")
            res = run_script("validate_outputs.py", "--spec", spec_path,
                             "--manifest", root / "out" / "manifest.json", "--out", root / "val.json")
            self.assertNotEqual(res.returncode, 0)
            report = json.loads((root / "val.json").read_text(encoding="utf-8"))
            self.assertFalse(report["ok"])
            self.assertTrue(any("上限" in issue for issue in report["issues"]))

    def test_box_width_narrower_than_max_width_wraps(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._fixture(root)
            compose_path = root / "compose.json"
            compose = json.loads(compose_path.read_text(encoding="utf-8"))
            text_layer = compose["languages"]["EN"]["layers"][2]
            text_layer.update({"maxWidth": 100, "boxWidth": 40})
            compose_path.write_text(json.dumps(compose), encoding="utf-8")
            res = run_script("compose_frames.py", "--spec", root / "spec.json", "--compose", compose_path,
                             "--out", root / "out-box", "--no-preview")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            boxed = json.loads((root / "out-box" / "manifest.json").read_text(encoding="utf-8"))
            boxed_layer = boxed["languages"]["EN"]["layers"][2]
            self.assertEqual(boxed_layer["width"], 40.0)
            # 只有 maxWidth=100 时两行；boxWidth=40 更窄，必须折成三行
            text_layer.pop("boxWidth")
            compose_path.write_text(json.dumps(compose), encoding="utf-8")
            res = run_script("compose_frames.py", "--spec", root / "spec.json", "--compose", compose_path,
                             "--out", root / "out-max", "--no-preview")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            wide = json.loads((root / "out-max" / "manifest.json").read_text(encoding="utf-8"))
            wide_layer = wide["languages"]["EN"]["layers"][2]
            self.assertGreater(boxed_layer["lineCount"], wide_layer["lineCount"])

    def test_text_options_and_explicit_newline(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._fixture(root)
            compose_path = root / "compose.json"
            compose = json.loads(compose_path.read_text(encoding="utf-8"))
            compose["languages"]["EN"]["layers"][2].update({
                "text": "Hello\nWorld",
                "boxWidth": 80,
                "align": "center",
                "lineHeight": 14,
                "fontStyle": "Bold",
            })
            compose_path.write_text(json.dumps(compose), encoding="utf-8")
            res = run_script("compose_frames.py", "--spec", root / "spec.json", "--compose", compose_path,
                             "--out", root / "out", "--no-preview")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            manifest = json.loads((root / "out" / "manifest.json").read_text(encoding="utf-8"))
            layer = manifest["languages"]["EN"]["layers"][2]
            self.assertEqual(layer["lines"], ["Hello", "World"])
            self.assertEqual(layer["width"], 80.0)
            self.assertEqual(layer["align"], "center")
            self.assertEqual(layer["lineHeight"], 14.0)
            self.assertEqual(layer["fontStyle"], "Bold")

    def test_image_layer_custom_transform(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._fixture(root)
            compose_path = root / "compose.json"
            compose = json.loads(compose_path.read_text(encoding="utf-8"))
            compose["languages"]["EN"]["layers"][0]["transform"] = {
                "scale": 2.0, "offsetX": 1.0, "offsetY": 2.0,
            }
            compose_path.write_text(json.dumps(compose), encoding="utf-8")
            res = run_script("compose_frames.py", "--spec", root / "spec.json", "--compose", compose_path,
                             "--out", root / "out", "--no-preview")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            manifest = json.loads((root / "out" / "manifest.json").read_text(encoding="utf-8"))
            deco = manifest["languages"]["EN"]["layers"][0]
            self.assertAlmostEqual(deco["x"], 1.0 + 10.0 * 2.0, places=1)
            self.assertAlmostEqual(deco["width"], 50.0 * 2.0, places=1)

    def test_explicit_newline_overflow_keeps_all_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._fixture(root)
            compose_path = root / "compose.json"
            compose = json.loads(compose_path.read_text(encoding="utf-8"))
            compose["languages"]["EN"]["layers"][2].update({
                "text": "Heartopia\nMidnight\nRadio\nLive",
                "maxLines": 3,
            })
            compose_path.write_text(json.dumps(compose), encoding="utf-8")
            res = run_script("compose_frames.py", "--spec", root / "spec.json", "--compose", compose_path,
                             "--out", root / "out", "--no-preview")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            manifest = json.loads((root / "out" / "manifest.json").read_text(encoding="utf-8"))
            layer = manifest["languages"]["EN"]["layers"][2]
            self.assertEqual(len(layer["lines"]), 3)
            joined = "".join("".join(layer["lines"]).split())
            self.assertEqual(joined, "HeartopiaMidnightRadioLive")
            res = run_script("validate_outputs.py", "--spec", root / "spec.json",
                             "--manifest", root / "out" / "manifest.json", "--out", root / "val.json")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)

    def test_validate_catches_dropped_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._fixture(root)
            run_script("compose_frames.py", "--spec", root / "spec.json", "--compose", root / "compose.json",
                       "--out", root / "out", "--no-preview")
            mpath = root / "out" / "manifest.json"
            manifest = json.loads(mpath.read_text(encoding="utf-8"))
            text_layer = manifest["languages"]["EN"]["layers"][2]
            text_layer["lines"] = text_layer["lines"][:-1]
            text_layer["lineCount"] = len(text_layer["lines"])
            mpath.write_text(json.dumps(manifest), encoding="utf-8")
            res = run_script("validate_outputs.py", "--spec", root / "spec.json",
                             "--manifest", mpath, "--out", root / "val.json")
            self.assertNotEqual(res.returncode, 0)
            report = json.loads((root / "val.json").read_text(encoding="utf-8"))
            self.assertFalse(report["ok"])


class FigmaBuildDryRunTests(unittest.TestCase):
    def test_dry_run_writes_js(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            spec = {"languages": ["EN"], "frame": {"width": 200, "height": 100},
                    "componentSet": {"name": "测试组件", "variantProperty": "语言"}}
            manifest = {"frame": {"width": 200, "height": 100},
                        "languages": {"EN": {"transform": {"scale": 1, "offsetX": 0, "offsetY": 0},
                                             "layers": [
                                                 {"name": "主标题", "type": "image", "file": "x.png",
                                                  "x": 0, "y": 0, "width": 100, "height": 50},
                                                 {"name": "副标题 / 文字", "type": "text", "text": "Hi",
                                                  "lines": ["Hi"], "font": "Inter", "fontSize": 12,
                                                  "x": 0, "y": 60, "width": 40, "height": 14,
                                                  "lineHeight": 14, "align": "center", "fontStyle": "Bold",
                                                  "fill": "#FFFFFF", "stroke": "#000000", "strokeWeight": 2,
                                                  "letterSpacingPct": 5},
                                             ]}}}
            (root / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
            (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            res = run_script("figma_build_component_set.py", "--spec", root / "spec.json",
                             "--manifest", root / "manifest.json", "--out", root / "build.json", "--dry-run")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            js = (root / "figma-build-create.js").read_text(encoding="utf-8")
            self.assertIn("combineAsVariants", js)
            self.assertIn("语言=", js)
            self.assertIn("createComponentFromNode", js)
            self.assertIn("CENTER", js)
            self.assertIn("lineHeight", js)
            self.assertIn("Bold", js)
            self.assertIn("OUTSIDE", js)
            # data actually injected into the generated JS (not only template literals)
            self.assertIn('"fontStyle": "Bold"', js)
            self.assertIn('"letterSpacingPct": 5', js)
            self.assertIn('"align": "center"', js)
            self.assertIn('"lineHeight": 14', js)
            # 字体回退：加载与写入共用同一个 fontName 对象，避免用未加载字重
            self.assertIn("let fontName = ", js)
            self.assertIn("t.fontName = fontName", js)
            self.assertIn('fontName = {family: fontName.family, style: "Regular"}', js)
            self.assertIn('fontName = {family: "Inter", style: "Regular"}', js)
            self.assertNotIn("t.fontName = {family", js)
            # hex 颜色兜底：3/4/8 位与非法值都不再返回 NaN
            self.assertIn("/^[0-9a-fA-F]{6}$/", js)
            self.assertIn('s = "000000"', js)
            self.assertIn("s.length === 8", js)



class _FakeHTTPServer:
    def __init__(self, handler_cls):
        self.server = http.server.HTTPServer(("127.0.0.1", 0), handler_cls)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class UploadAssetsTests(unittest.TestCase):
    def test_upload_with_cache(self):
        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                self.rfile.read(n)
                body = json.dumps({"success": True, "imageHash": "hash123"}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        srv = _FakeHTTPServer(H)
        try:
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                helper = root / "fake_figma.py"
                code = (
                    "import json\n"
                    "def session_id(): return 'test-session'\n"
                    "def call_tool(name, args):\n"
                    "    if name == 'upload_assets':\n"
                    "        ups = [{'submitUrl': 'http://127.0.0.1:PORT/u/' + nid, 'targetNodeId': nid}\n"
                    "               for nid in args['nodeIds']]\n"
                    "        return {'result': {'content': [{'type': 'text', 'text': json.dumps({'uploads': ups})}]}}\n"
                    "    return {'result': {'content': [{'type': 'text', 'text': '{}'}]}}\n"
                ).replace("PORT", str(srv.port))
                helper.write_text(code, encoding="utf-8")
                make_png(root / "a.png", (8, 8), lambda d: d.rectangle((0, 0, 7, 7), fill=(1, 2, 3, 255)))
                (root / "map.json").write_text(json.dumps([
                    {"nodeId": "1:1", "file": str(root / "a.png")},
                    {"nodeId": "1:2", "file": str(root / "a.png")},
                ]), encoding="utf-8")
                res = run_script("upload_assets.py", "--file-key", "K", "--helper", helper,
                                 "--map", root / "map.json", "--out", root / "r1.json",
                                 "--cache", root / "cache.json", "--sleep", "0")
                self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
                r1 = json.loads((root / "r1.json").read_text(encoding="utf-8"))
                self.assertEqual(r1["uploaded"], 2)
                self.assertEqual(r1["skipped"], 0)

                res = run_script("upload_assets.py", "--file-key", "K", "--helper", helper,
                                 "--map", root / "map.json", "--out", root / "r2.json",
                                 "--cache", root / "cache.json", "--sleep", "0")
                self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
                r2 = json.loads((root / "r2.json").read_text(encoding="utf-8"))
                self.assertEqual(r2["uploaded"], 0)
                self.assertEqual(r2["skipped"], 2)
        finally:
            srv.close()


class ScreenshotTests(unittest.TestCase):
    def test_screenshot_202_retry(self):
        state = {"hits": 0}

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                state["hits"] += 1
                if state["hits"] < 3:
                    self.send_response(202)
                    self.end_headers()
                else:
                    import io as _io
                    buf = _io.BytesIO()
                    Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(buf, format="PNG")
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.end_headers()
                    self.wfile.write(buf.getvalue())

            def log_message(self, *a):
                pass

        srv = _FakeHTTPServer(H)
        try:
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                helper = root / "fake_figma.py"
                payload = json.dumps({"image_url": "http://127.0.0.1:%d/img.png" % srv.port, "width": 4, "height": 4})
                code = (
                    "def session_id(): return 'test-session'\n"
                    "def call_tool(name, args):\n"
                    "    return {'result': {'content': [{'type': 'text', 'text': " + repr(payload) + "}]}}\n"
                )
                helper.write_text(code, encoding="utf-8")
                res = run_script("screenshot.py", "--file-key", "K", "--helper", helper,
                                 "--node", "1:1=" + str(root / "shot.png"),
                                 "--out", root / "shot.json", "--retries", "5", "--backoff", "0.01")
                self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
                self.assertTrue((root / "shot.png").is_file())
                report = json.loads((root / "shot.json").read_text(encoding="utf-8"))
                self.assertTrue(report["ok"])
                self.assertEqual(state["hits"], 3)
        finally:
            srv.close()

    def test_screenshot_multi_content_json_with_note(self):
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                import io as _io
                buf = _io.BytesIO()
                Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(buf, format="PNG")
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.end_headers()
                self.wfile.write(buf.getvalue())

            def log_message(self, *a):
                pass

        srv = _FakeHTTPServer(H)
        try:
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                payload = json.dumps({"image_url": "http://127.0.0.1:%d/img.png" % srv.port, "width": 4, "height": 4})
                for idx, order in enumerate(("note_first", "json_first")):
                    helper = root / ("fake_figma_%d.py" % idx)
                    if order == "note_first":
                        items = "[{'type': 'text', 'text': 'screenshot ready'}, {'type': 'text', 'text': " + repr(payload) + "}]"
                    else:
                        items = "[{'type': 'text', 'text': " + repr(payload) + "}, {'type': 'text', 'text': 'screenshot ready'}]"
                    code = (
                        "def session_id(): return 'test-session'\n"
                        "def call_tool(name, args):\n"
                        "    return {'result': {'content': " + items + "}}\n"
                    )
                    helper.write_text(code, encoding="utf-8")
                    out_png = root / ("shot-%d.png" % idx)
                    out_json = root / ("shot-%d.json" % idx)
                    res = run_script("screenshot.py", "--file-key", "K", "--helper", helper,
                                     "--node", "1:1=" + str(out_png),
                                     "--out", out_json, "--retries", "3", "--backoff", "0.01")
                    self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
                    self.assertTrue(out_png.is_file())
                    report = json.loads(out_json.read_text(encoding="utf-8"))
                    self.assertTrue(report["ok"])
        finally:
            srv.close()



class MivoBatchTests(unittest.TestCase):
    def _prompts(self, root):
        make_png(root / "ref.png", (8, 8), lambda d: d.rectangle((0, 0, 7, 7), fill=(255, 255, 255, 255)))
        prompts = {"items": [
            {"code": "EN", "prompt": "p-en", "promptSha256": "a" * 64, "referenceSha256": "b" * 64,
             "reference": str(root / "ref.png")},
            {"code": "TH", "prompt": "p-th", "promptSha256": "c" * 64, "referenceSha256": "b" * 64,
             "reference": str(root / "ref.png")},
        ]}
        (root / "prompts.json").write_text(json.dumps(prompts), encoding="utf-8")

    def test_submit_then_cache_skip(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._prompts(root)
            helper = root / "mivo_helper.py"
            helper.write_text(
                "from shutil import copyfile\n"
                "def submit(item):\n"
                "    copyfile(item['reference'], item['out'])\n"
                "    return {'status': 'done', 'invocationId': 'inv-' + item['code'], 'output': item['out']}\n",
                encoding="utf-8",
            )
            res = run_script("mivo_batch.py", "--prompts", root / "prompts.json",
                             "--out", root / "mivo", "--helper", helper, "--concurrency", "2")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            r1 = json.loads((root / "mivo" / "mivo-report.json").read_text(encoding="utf-8"))
            self.assertEqual(r1["done"], 2)
            self.assertTrue((root / "mivo" / "EN.png").is_file())

            res = run_script("mivo_batch.py", "--prompts", root / "prompts.json",
                             "--out", root / "mivo", "--helper", helper, "--concurrency", "2")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            r2 = json.loads((root / "mivo" / "mivo-report.json").read_text(encoding="utf-8"))
            self.assertEqual(r2["done"], 0)
            self.assertEqual(r2["skipped"], 2)

    def test_pending_then_poll_done(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._prompts(root)
            helper = root / "mivo_helper.py"
            helper.write_text(
                "state = {'polls': 0}\n"
                "def submit(item):\n"
                "    return {'status': 'pending', 'invocationId': 'inv-' + item['code']}\n"
                "def poll(inv):\n"
                "    return {'status': 'pending'}\n",
                encoding="utf-8",
            )
            res = run_script("mivo_batch.py", "--prompts", root / "prompts.json",
                             "--out", root / "mivo", "--helper", helper, "--max-polls", "2",
                             "--poll-interval", "0.01")
            self.assertNotEqual(res.returncode, 0)  # pending only, no failure
            r1 = json.loads((root / "mivo" / "mivo-report.json").read_text(encoding="utf-8"))
            self.assertEqual(r1["pending"], 2)
            self.assertEqual(r1["failed"], 0)

            helper.write_text(
                "def submit(item):\n"
                "    raise RuntimeError('must not resubmit while pending')\n"
                "def poll(inv):\n"
                "    return {'status': 'done', 'output': inv.replace('inv-', '') + '.png'}\n",
                encoding="utf-8",
            )
            # make poll return an existing file through the reference path
            helper.write_text(
                "from pathlib import Path\n"
                "def submit(item):\n"
                "    raise RuntimeError('must not resubmit while pending')\n"
                "def poll(inv):\n"
                "    code = inv.split('-')[-1]\n"
                "    return {'status': 'done', 'output': str(Path(__file__).parent / 'ref.png')}\n",
                encoding="utf-8",
            )
            res = run_script("mivo_batch.py", "--prompts", root / "prompts.json",
                             "--out", root / "mivo", "--helper", helper, "--max-polls", "2",
                             "--poll-interval", "0.01")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            r2 = json.loads((root / "mivo" / "mivo-report.json").read_text(encoding="utf-8"))
            self.assertEqual(r2["done"], 2)


class OrchestratorTests(unittest.TestCase):
    def test_local_then_handoff_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            work = root / "task"
            work.mkdir()
            spec = {
                "languages": ["EN"],
                "frame": {"width": 200, "height": 100},
                "assetCanvas": {"width": 100, "height": 50, "anchor": [0, 0]},
                "titleRegion": {"x": 0, "y": 10, "width": 100, "height": 50},
                "textRules": {"maxLines": 3},
                "layers": [
                    {"name": "主标题", "type": "image", "z": 0},
                    {"name": "副标题 / 文字", "type": "text", "z": 1},
                ],
            }
            (work / "deliverable-spec.json").write_text(json.dumps(spec), encoding="utf-8")
            make_png(root / "title.png", (100, 50), lambda d: d.rectangle((5, 5, 95, 45), fill=(220, 180, 90, 255)))
            compose = {"languages": {"EN": {"layers": [
                {"name": "主标题", "type": "image", "file": str(root / "title.png"), "fit": "titleRegion"},
                {"name": "副标题 / 文字", "type": "text", "text": "Hi", "fontSize": 12, "x": 5, "y": 65, "maxWidth": 150},
            ]}}}
            (work / "compose.json").write_text(json.dumps(compose), encoding="utf-8")
            res = run_script("orchestrator.py", "local", "--workdir", work,
                             "--spec", work / "deliverable-spec.json", "--compose", work / "compose.json")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            state = json.loads((work / "pipeline-state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["steps"]["compose"]["status"], "done")
            self.assertEqual(state["steps"]["validate_outputs"]["status"], "done")
            self.assertTrue((work / "check-report.md").is_file())
            self.assertIn("全部通过", (work / "check-report.md").read_text(encoding="utf-8"))

            res = run_script("orchestrator.py", "handoff", "--workdir", work,
                             "--file-key", "K", "--parent-id", "1:1", "--helper", "x.py")
            self.assertEqual(res.returncode, 2)
            self.assertIn("--confirm", res.stdout + res.stderr)

            res = run_script("orchestrator.py", "status", "--workdir", work)
            self.assertEqual(res.returncode, 0)



class CheckFontsTests(unittest.TestCase):
    def test_dry_run_lists_required(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            spec = {"languages": ["TC"], "textRules": {"fonts": {"TC": "Noto Sans TC"}}, "layers": []}
            (root / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
            res = run_script("check_fonts.py", "--spec", root / "spec.json",
                             "--out", root / "fonts.json", "--dry-run")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            report = json.loads((root / "fonts.json").read_text(encoding="utf-8"))
            self.assertFalse(report["checked"])
            self.assertIn("Noto Sans TC", report["required"])

    def test_missing_with_fallback_passes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            spec = {"languages": ["TC", "SC"], "textRules": {"fonts": {"TC": "Noto Sans TC", "SC": "Noto Sans SC"}},
                    "layers": []}
            (root / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
            helper = root / "fake_figma.py"
            payload = json.dumps({"ok": True, "families": {"Noto Sans TC": ["Regular"]},
                                  "candidates": ["Noto Sans TC"], "total": 10})
            code = (
                "def session_id(): return 'test-session'\n"
                "def call_tool(name, args):\n"
                "    return {'result': {'content': [{'type': 'text', 'text': " + repr(payload) + "}]}}\n"
            )
            helper.write_text(code, encoding="utf-8")
            res = run_script("check_fonts.py", "--spec", root / "spec.json", "--file-key", "K",
                             "--helper", helper, "--fallback", "Noto Sans SC=Inter",
                             "--out", root / "f1.json")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            r1 = json.loads((root / "f1.json").read_text(encoding="utf-8"))
            self.assertEqual(r1["missing"], ["Noto Sans SC"])
            self.assertEqual(r1["fallbacks"]["Noto Sans SC"], "Inter")

            res = run_script("check_fonts.py", "--spec", root / "spec.json", "--file-key", "K",
                             "--helper", helper, "--out", root / "f2.json")
            self.assertNotEqual(res.returncode, 0)


class PsdMetaCacheTests(unittest.TestCase):
    def test_cache_hit_and_status(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            psd = root / "dummy.psd"
            psd.write_bytes(b"not a real psd but cached")
            st = psd.stat()
            info = {"psd": str(psd.resolve()), "width": 10, "height": 10, "depth": 8,
                    "colorMode": "RGB", "summary": {"layerCount": 7}, "layers": []}
            cache = {"version": 1, "entries": {str(psd.resolve()): {
                "mtime": st.st_mtime, "size": st.st_size, "cachedAt": "2026-01-01 00:00:00", "info": info}}}
            (root / "cache.json").write_text(json.dumps(cache), encoding="utf-8")

            res = run_script("psd_meta_cache.py", "get", "--psd", psd,
                             "--cache", root / "cache.json", "--out", root / "out.json")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertIn('"cache": "hit"', res.stdout)
            out = json.loads((root / "out.json").read_text(encoding="utf-8"))
            self.assertEqual(out["summary"]["layerCount"], 7)

            res = run_script("psd_meta_cache.py", "status", "--cache", root / "cache.json")
            self.assertEqual(res.returncode, 0)
            self.assertIn("entries=1", res.stdout)

            res = run_script("psd_meta_cache.py", "clear", "--cache", root / "cache.json")
            self.assertEqual(res.returncode, 0)
            cleared = json.loads((root / "cache.json").read_text(encoding="utf-8"))
            self.assertEqual(cleared["entries"], {})



class GlowTests(unittest.TestCase):
    def test_apply_glow_dry_run(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            res = run_script("figma_apply_glow.py", "--component-set-id", "1:1",
                             "--radius", "2.5", "--color", "FEFDD9", "--opacity", "79",
                             "--out", root / "glow.json", "--dry-run")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            data = json.loads((root / "glow.json").read_text(encoding="utf-8"))
            eff = data["effect"]
            self.assertEqual(eff["type"], "DROP_SHADOW")
            self.assertEqual(eff["spread"], 0)
            self.assertTrue(eff["showShadowBehindNode"])
            self.assertEqual(eff["radius"], 2.5)
            self.assertEqual(eff["color"], [254, 253, 217])
            self.assertEqual(data["skipLanguages"], ["CN"])

    def test_glow_problems(self):
        sys.path.insert(0, str(SCRIPTS))
        import figma_audit
        good = [{"type": "DROP_SHADOW", "visible": True, "radius": 2.5, "spread": 0,
                 "color": {"r": 254 / 255, "g": 253 / 255, "b": 217 / 255, "a": 0.79},
                 "showShadowBehindNode": True}]
        exp = {"radius": 2.5, "color": [254, 253, 217], "opacity": 0.79}
        self.assertEqual(figma_audit._glow_problems(good, exp), [])
        bad = [{"type": "DROP_SHADOW", "visible": True, "radius": 2.5, "spread": 0.06,
                "color": good[0]["color"], "showShadowBehindNode": False}]
        probs = figma_audit._glow_problems(bad, exp)
        self.assertTrue(any("spread" in p for p in probs))
        self.assertTrue(any("showShadowBehindNode" in p for p in probs))



class GlowGeneralityTests(unittest.TestCase):
    """Glow params for arbitrary PSDs (not just the annual-review #FEFDD9 / 79% / radius 2.5 set)."""

    def test_apply_glow_other_params_and_shorthand_hex(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            res = run_script("figma_apply_glow.py", "--component-set-id", "9:9",
                             "--radius", "5.5", "--color", "#36F", "--opacity", "55",
                             "--offset-x", "1.5", "--offset-y", "-2",
                             "--skip-languages", "CN,JP",
                             "--out", root / "glow.json", "--dry-run")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            data = json.loads((root / "glow.json").read_text(encoding="utf-8"))
            eff = data["effect"]
            self.assertEqual(eff["color"], [0x33, 0x66, 0xFF])
            self.assertEqual(eff["colorHex"], "#3366FF")
            self.assertAlmostEqual(eff["opacity"], 0.55, places=4)
            self.assertEqual(eff["radius"], 5.5)
            self.assertEqual(eff["spread"], 0)
            self.assertEqual(eff["offset"], {"x": 1.5, "y": -2.0})
            self.assertTrue(eff["showShadowBehindNode"])
            self.assertEqual(data["skipLanguages"], ["CN", "JP"])

    def test_apply_glow_rejects_invalid_params(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base = ["figma_apply_glow.py", "--component-set-id", "9:9", "--out", root / "g.json", "--dry-run"]
            cases = [
                (["--radius", "2.5", "--spread", "0.06"], "spread"),
                (["--radius", "-1"], "radius"),
                (["--radius", "2.5", "--opacity", "150"], "opacity"),
                (["--radius", "2.5", "--color", "ZZZZZZ"], "color"),
            ]
            for extra, word in cases:
                res = run_script(*(base + extra))
                self.assertNotEqual(res.returncode, 0, extra)
                self.assertIn(word, (res.stderr + res.stdout).lower(), extra)

    def test_glow_problems_general_params(self):
        sys.path.insert(0, str(SCRIPTS))
        import figma_audit
        # blue glow, 55%, radius 5.5, offset 1.5/-2, hex expected color, percent-style opacity
        eff = [{"type": "DROP_SHADOW", "visible": True, "radius": 5.5, "spread": 0,
                "offset": {"x": 1.5, "y": -2},
                "color": {"r": 0x33 / 255, "g": 0x66 / 255, "b": 0xFF / 255, "a": 0.55},
                "showShadowBehindNode": True}]
        exp = {"radius": 5.5, "offset": {"x": 1.5, "y": -2}, "color": "#3366FF", "opacity": 55}
        self.assertEqual(figma_audit._glow_problems(eff, exp), [])

        # radius within tolerance passes, outside fails
        self.assertEqual(figma_audit._glow_problems(eff, dict(exp, radius=5.7), tol=0.3), [])
        self.assertTrue(any("radius" in p for p in figma_audit._glow_problems(eff, dict(exp, radius=6.0))))

        # color / opacity / offset mismatches are caught
        self.assertTrue(any("color" in p for p in figma_audit._glow_problems(eff, dict(exp, color="#FF0000"))))
        self.assertTrue(any("opacity" in p for p in figma_audit._glow_problems(eff, dict(exp, opacity=0.79))))
        self.assertTrue(any("offset" in p for p in figma_audit._glow_problems(eff, dict(exp, offset={"x": 0, "y": 0}))))

    def test_glow_problems_edge_cases(self):
        sys.path.insert(0, str(SCRIPTS))
        import figma_audit
        exp = {"radius": 3.0, "color": [10, 20, 30], "opacity": 0.4}
        self.assertEqual(figma_audit._glow_problems(None, exp), ["missing DROP_SHADOW effect"])
        self.assertEqual(figma_audit._glow_problems([], exp), ["missing DROP_SHADOW effect"])
        # only non-drop-shadow effects -> missing
        self.assertEqual(figma_audit._glow_problems([{"type": "LAYER_BLUR", "radius": 3}], exp),
                         ["missing DROP_SHADOW effect"])
        # hidden drop shadow is reported and not silently accepted
        hidden = [{"type": "DROP_SHADOW", "visible": False, "radius": 3, "spread": 0,
                   "color": {"r": 10 / 255, "g": 20 / 255, "b": 30 / 255, "a": 0.4},
                   "showShadowBehindNode": True}]
        probs = figma_audit._glow_problems(hidden, exp)
        self.assertTrue(any("not visible" in p for p in probs))
        # multiple shadows: picks the visible drop shadow
        multi = hidden + [{"type": "DROP_SHADOW", "visible": True, "radius": 3, "spread": 0,
                           "color": {"r": 10 / 255, "g": 20 / 255, "b": 30 / 255, "a": 0.4},
                           "showShadowBehindNode": True}]
        self.assertEqual(figma_audit._glow_problems(multi, exp), [])


class CheckReportTests(unittest.TestCase):
    def _fixture(self, root):
        (root / "spec.json").write_text(json.dumps({
            "task": "测试任务",
            "languages": ["CN", "EN"],
            "frame": {"width": 592, "height": 348},
        }, ensure_ascii=False), encoding="utf-8")
        (root / "manifest.json").write_text(json.dumps({"languages": {
            "EN": {"layers": [
                {"name": "副标题 / 底", "type": "image", "x": 0, "y": 40, "width": 300, "height": 100},
                {"name": "副标题 / 文字", "type": "text", "x": 10, "y": 50, "width": 280, "height": 80,
                 "lines": ["line one", "line two"], "lineCount": 2},
            ]}
        }}, ensure_ascii=False), encoding="utf-8")
        (root / "validate.json").write_text(json.dumps({
            "ok": True,
            "checks": [
                {"name": "languages", "ok": True, "detail": "missing=[]"},
                {"name": "frame_size", "ok": True, "detail": "ok"},
                {"name": "lang:EN", "ok": True, "detail": "ok"},
            ],
        }), encoding="utf-8")
        (root / "validation").mkdir(exist_ok=True)
        (root / "validation" / "check-en-v2.json").write_text(json.dumps({
            "ok": True, "image": "en-v2.png",
            "metrics": {"min_margin_pct": 4.2, "reference": {"color_diff": 30.5}},
            "checks": [
                {"name": "non_empty", "ok": True, "detail": ""},
                {"name": "edge_alpha", "ok": True, "detail": ""},
                {"name": "truncation", "ok": True, "detail": ""},
                {"name": "corner_alpha", "ok": True, "detail": ""},
                {"name": "safe_margin", "ok": True, "detail": ""},
                {"name": "color_diff", "ok": True, "detail": ""},
            ],
        }), encoding="utf-8")
        (root / "validation" / "deco-lines.json").write_text(json.dumps({
            "ok": True, "candidate": "deco-lines-full.png",
            "checks": [
                {"name": "ring_golden", "ok": True, "detail": ""},
                {"name": "wide_rows", "ok": True, "detail": ""},
                {"name": "golden_support", "ok": True, "detail": ""},
                {"name": "edge_alpha", "ok": True, "detail": ""},
            ],
        }), encoding="utf-8")
        (root / "glow.json").write_text(json.dumps({
            "skipLanguages": ["CN"], "mainLayerName": "主标题",
            "effect": {"type": "DROP_SHADOW", "radius": 2.5, "spread": 0,
                       "color": [254, 253, 217], "opacity": 0.79, "showShadowBehindNode": True},
        }), encoding="utf-8")
        (root / "audit.json").write_text(json.dumps({
            "ok": True,
            "variantGroupProperties": {"语言": {"values": ["CN", "EN"]}},
            "checks": [
                {"name": "variantProperty", "ok": True, "detail": ""},
                {"name": "variantCount", "ok": True, "detail": ""},
                {"name": "variant:EN", "ok": True, "detail": "ok"},
                {"name": "glow:EN", "ok": True, "detail": "ok"},
                {"name": "crossPageAudit", "ok": True, "detail": "unchanged pages=3"},
            ],
        }), encoding="utf-8")

    def test_report_plain_chinese_all_ok(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._fixture(root)
            res = run_script("check_report.py", "--workdir", root, "--out", root / "report.md")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            md = (root / "report.md").read_text(encoding="utf-8")
            for phrase in ["2 个语言都在", "主标题边缘没有白边/切边", "外发光和简中一致，半径可调",
                           "副标题底能包住两行字", "其它页面没有被改动", "全部通过"]:
                self.assertIn(phrase, md)
            # no raw JSON dump
            self.assertNotIn('"checks"', md)

    def test_report_flags_plain_language_failures(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._fixture(root)
            (root / "audit.json").write_text(json.dumps({
                "ok": False,
                "variantGroupProperties": {"语言": {"values": ["CN"]}},
                "checks": [
                    {"name": "variantProperty", "ok": False, "detail": "missing EN"},
                    {"name": "glow:EN", "ok": False,
                     "detail": "spread=0.06 must be 0; showShadowBehindNode must be true"},
                ],
            }), encoding="utf-8")
            (root / "validate.json").write_text(json.dumps({
                "ok": False,
                "checks": [
                    {"name": "languages", "ok": False, "detail": "missing=['EN']"},
                    {"name": "lang:EN", "ok": False, "detail": "副标题 / 底 does not contain 副标题 / 文字: x"},
                ],
            }), encoding="utf-8")
            res = run_script("check_report.py", "--workdir", root, "--out", root / "report.md")
            self.assertNotEqual(res.returncode, 0)
            md = (root / "report.md").read_text(encoding="utf-8")
            self.assertIn("有语言缺失", md)
            self.assertIn("副标题底没有包住文字", md)
            self.assertIn("扩展不是 0", md)
            self.assertIn("显示在透明区域后面", md)
            self.assertIn("需要处理", md)

    def test_report_background_residue_conclusion(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._fixture(root)
            report_path = root / "validation" / "check-en-v2.json"
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["checks"].append({"name": "background_residue", "ok": True, "detail": "largest_cream_blob_ratio=0.010"})
            report_path.write_text(json.dumps(report), encoding="utf-8")
            res = run_script("check_report.py", "--workdir", root, "--out", root / "report.md")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            md = (root / "report.md").read_text(encoding="utf-8")
            self.assertIn("主标题背景干净", md)

            report["ok"] = False
            report["checks"][-1] = {"name": "background_residue", "ok": False, "detail": "largest_cream_blob_ratio=0.560"}
            report_path.write_text(json.dumps(report), encoding="utf-8")
            res = run_script("check_report.py", "--workdir", root, "--out", root / "report2.md")
            self.assertNotEqual(res.returncode, 0)
            md2 = (root / "report2.md").read_text(encoding="utf-8")
            self.assertIn("背景不干净", md2)

    def test_refuses_to_write_into_skill_dir(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._fixture(root)
            res = run_script("check_report.py", "--workdir", root, "--out", SKILL_DIR / "should-not-exist.md")
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("skill", (res.stderr + res.stdout).lower())
            self.assertFalse((SKILL_DIR / "should-not-exist.md").exists())

    def test_example_annual_review_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            example = SKILL_DIR / "examples" / "annual-review-2026"
            res = run_script("check_report.py", "--workdir", example, "--out", root / "report.md")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            md = (root / "report.md").read_text(encoding="utf-8")
            self.assertIn("主标题边缘没有白边/切边", md)
            self.assertIn("外发光和简中一致，半径可调", md)
            self.assertIn("装饰横线齐全", md)


class FigmaAuditLocalTests(unittest.TestCase):
    """Run figma_audit.py end-to-end with a fake Figma helper (no Figma access)."""

    def test_audit_ok_with_glow_and_baseline(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            spec = {"languages": ["EN"], "frame": {"width": 200, "height": 100}}
            (root / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
            manifest = {"languages": {"EN": {"layers": [
                {"name": "主标题", "type": "image", "x": 0, "y": 10, "width": 100, "height": 50},
                {"name": "副标题 / 文字", "type": "text", "text": "Hi", "lines": ["Hi"],
                 "x": 5, "y": 65, "width": 40, "height": 14},
            ]}}}
            (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            glow = {"skipLanguages": ["CN"], "mainLayerName": "主标题",
                    "effect": {"type": "DROP_SHADOW", "offset": {"x": 0, "y": 0}, "radius": 4.0,
                               "spread": 0, "color": [51, 102, 255], "opacity": 0.6,
                               "showShadowBehindNode": True}}
            (root / "glow.json").write_text(json.dumps(glow), encoding="utf-8")
            baseline = [{"id": "p1", "name": "other", "children": [{"id": "n1", "name": "x", "type": "FRAME"}]},
                        {"id": "p2", "name": "target", "children": []}]
            (root / "baseline.json").write_text(json.dumps(baseline), encoding="utf-8")
            payload = {
                "ok": True, "setId": "s1", "setName": "测试组件", "pageId": "p2",
                "variantGroupProperties": {"语言": {"values": ["EN"]}},
                "variants": [{
                    "id": "v1", "name": "语言=EN", "type": "COMPONENT", "width": 200, "height": 100,
                    "variantProperties": {"语言": "EN"},
                    "children": [
                        {"name": "主标题", "type": "RECTANGLE", "x": 0, "y": 10, "width": 100, "height": 50,
                         "hasImage": True,
                         "effects": [{"type": "DROP_SHADOW", "visible": True, "radius": 4.0, "spread": 0,
                                      "offset": {"x": 0, "y": 0},
                                      "color": {"r": 51 / 255, "g": 102 / 255, "b": 1.0, "a": 0.6},
                                      "showShadowBehindNode": True}]},
                        {"name": "副标题 / 文字", "type": "TEXT", "x": 5, "y": 65, "width": 40, "height": 14,
                         "characters": "Hi", "effects": []},
                    ],
                }],
                "pages": [{"id": "p1", "name": "other",
                           "children": [{"id": "n1", "name": "x", "type": "FRAME"}]},
                          {"id": "p2", "name": "target", "children": []}],
            }
            helper = root / "fake_figma.py"
            helper.write_text(
                "def session_id(): return 'test-session'\n"
                "def call_tool(name, args):\n"
                "    return {'result': {'content': [{'type': 'text', 'text': " + repr(json.dumps(payload)) + "}]}}\n",
                encoding="utf-8",
            )
            res = run_script("figma_audit.py", "--spec", root / "spec.json",
                             "--manifest", root / "manifest.json", "--component-set-id", "s1",
                             "--file-key", "K", "--helper", helper, "--baseline", root / "baseline.json",
                             "--glow-json", root / "glow.json", "--out", root / "audit.json")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            report = json.loads((root / "audit.json").read_text(encoding="utf-8"))
            self.assertTrue(report["ok"])
            names = {c["name"]: c["ok"] for c in report["checks"]}
            self.assertTrue(names["glow:EN"])
            self.assertTrue(names["crossPageAudit"])


class ExampleRegressionTests(unittest.TestCase):
    """Local, Figma-free regression on examples/annual-review-2026 committed fixtures."""

    def test_example_compose_and_validate(self):
        example = SKILL_DIR / "examples" / "annual-review-2026"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            compose = json.loads((example / "inputs" / "compose.json").read_text(encoding="utf-8"))
            # rewrite relative task/ paths to committed example outputs
            for lang in compose["languages"].values():
                for layer in lang["layers"]:
                    if layer.get("type") == "image":
                        src = layer["file"]
                        name = Path(src).name
                        if "titles" in src:
                            cand = example / "outputs" / "titles" / name
                        elif "deco-lines" in name:
                            cand = example / "outputs" / "deco-lines-full.png"
                        elif "deco-notes" in name:
                            cand = example / "outputs" / "deco-notes-full.png"
                        else:
                            cand = example / "outputs" / name
                        layer["file"] = str(cand)
            (root / "compose.json").write_text(json.dumps(compose, ensure_ascii=False), encoding="utf-8")
            res = run_script("compose_frames.py", "--spec", example / "inputs" / "spec-small.json",
                             "--compose", root / "compose.json", "--out", root / "out", "--no-preview")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            res = run_script("validate_outputs.py", "--spec", example / "inputs" / "spec-small.json",
                             "--manifest", root / "out" / "manifest.json", "--out", root / "validate.json")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertTrue(json.loads((root / "validate.json").read_text(encoding="utf-8"))["ok"])

            res = run_script("figma_build_component_set.py", "--spec", example / "inputs" / "spec-small.json",
                             "--manifest", root / "out" / "manifest.json",
                             "--out", root / "build.json", "--dry-run")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            res = run_script("figma_apply_glow.py", "--component-set-id", "4025:15",
                             "--radius", "2.5", "--color", "FEFDD9", "--opacity", "79",
                             "--out", root / "glow.json", "--dry-run")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)


if __name__ == "__main__":
    unittest.main()

