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
                                                  "x": 0, "y": 60, "width": 40, "height": 14},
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



if __name__ == "__main__":
    unittest.main()

