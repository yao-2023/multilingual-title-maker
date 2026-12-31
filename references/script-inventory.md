# 脚本清单（P0 优先）

## 通用约定

- 所有脚本输出写任务目录（不写 skill 目录），输出 JSON report，支持 `--dry-run`（写图/改 Figma 的脚本必须实现）。
- manifest / report 记录 `source_kind` / `source_size` / `render_scale` / `image_hash` / `targetNodeId`。
- 重跑幂等；写 Figma 的脚本必须有授权门与写前重读；不把任务特定节点 ID 写死在脚本里。
- 可复用旧 skill（`multilingual-title-reflow`）的脚本：`inspect_psd.py`（本 skill 已按新需求重写）、`check_render_fidelity.py`、`validate_layers.py`。
- P0 = 不先做就会返工 / 交付不可靠；P1 = 提速降错；P2 = 收益有限。
- 测试：`python3 -m unittest discover -s tests -v`（validate / check / 检查报告 / 外发光 / CLI smoke / 示例本地回归）。

## P0

| 脚本 | 状态 | 作用 | 输入 → 输出 | 关键校验 / 备注 |
|---|---|---|---|---|
| `inspect_psd.py` | ✅ 已实现 | 读 PSD 图层树、bbox、效果、矢量描边、mask、文字 | PSD → `psd.json` | 记录 Stroke 的 size/position/color、group mask、零高度矢量描边、图层顺序；支持 `--find` / `--print-tree` |
| `extract_title_layers.py` | ✅ 已实现 | 从**完整 PSD 画布**按锚点渲染各层（vector_group / vector_shapes / composite） | PSD + plan + `deliverable-spec.json` → `<id>-full.png` + `<id>-tight.png` + `layers.json` | 不从 tight-bbox 裁片再拼；参数化读取 Stroke size/position/color、vstk alignment、group mask；输出 full canvas（对位）+ tight bbox + offset（Figma 摆放）；重建标 `source_kind: "vector_reconstructed"` |
| `validate_deco_layers.py` | ✅ 已实现 | 与 CN 原图（PSD 合成 / 完整渲染）对照 | candidate PNG + golden PNG（可选 `--exclude` 文字掩膜）→ `report.json` | alpha bbox、support/IoU、像素差、边界 alpha（与 golden 对比容差）、padding、ring 漏描边、行/列投影（`--check-golden-wide-lines` 抓缺横线） |
| `check_generated_title.py` | ✅ 已实现 | Mivo 生成主标题的切边 / 质量校验（取代 `find_title_cuts.py`） | 生成图（可选 `--reference`）→ `report.json` | 四边/四角 alpha、border mask 截断、safe margin、aspect（`--expected-aspect`）、长直线接缝 run、颜色/alpha 分布对比参考图；不替代人工逐字核对文案 |
| `mivo_prompt_builder.py` | ✅ 已实现 | 生成 11 语言 Mivo 提示词 | spec + 翻译 → `prompts.json` | 套 `references/mivo-prompt-template.md`；硬约束固定；任务级负向约束只放任务配置 |
| `compose_frames.py` | ✅ 已实现 | 12 语言本地合成预览 + manifest | `layers.json` + spec → `out/` + `manifest.json` | 每语言一个唯一 transform（scale+offset）；每个装饰用自身 alpha bbox × transform 算矩形；副标题 TEXT 排版（塞不下才换行，最多 3 行） |
| `validate_outputs.py` | ✅ 已实现 | 输出校验 | spec + manifest → `report.json` | 同尺寸、不越界、无空层、紧 bbox、比例/scaleMode、命名合同、副标题底包含文本 |
| `figma_build_component_set.py` | ✅ 已实现 | Figma 组件集一步到位 | manifest + spec + 授权页 → component set → `report.json` | 直接建 COMPONENT → `combineAsVariants` → 重命名 `语言=XX` → 读 `variantGroupProperties` 校验；幂等；写前重读 |
| `figma_apply_glow.py` | ✅ 已实现 | 给非 CN 变体主标题加 Figma 投影（外发光） | component set → `figma-glow.json` | DROP_SHADOW：offset 0/0、spread 0、showShadowBehindNode=true；输出参数与节点 ID 供 audit 复核 |
| `figma_audit.py` | ✅ 已实现 | 写后跨页 audit | spec + component set（可选 `--glow-json`）→ `report.json` | 变体数/属性/尺寸/图层顺序/位置/图片 hash；带 `--glow-json` 时复核主标题 DROP_SHADOW（spread=0、showShadowBehindNode=true、半径/颜色/透明度）；未授权页面未变 |

## P1（全部✅已实现）

- `upload_assets.py` — 批量上传（单次 ≤60 个，按 hash 去重、记录 targetNodeId 映射、失败重试、限流、crop 支持）。
- `screenshot.py` — 批量截图（并行限流、202 按 Retry-After / 退避轮询、curl 下载；只用于布局/层级验收，像素核对用 2x 导出/原图）。
- `mivo_batch.py` — 多语言并行提交 + 缓存（按 prompt / reference / copy hash 缓存；超时不盲目重提；记录 invocation id；pending 只轮询不重提）。
- `orchestrator.py` — 两段式：local pipeline（生成 → 校验 → preview，checkpoint / resume）+ Figma handoff（授权门、写前重读、幂等、写后 audit）。不要一个脚本自动跨过人工验收和授权门。local 末尾会自动跑 `check_report.py` 生成 `check-report.md`。
- `check_report.py` — 设计师能看懂的一页中文检查报告：读 validate_outputs / check_generated_title / validate_deco_layers / figma_audit / figma_apply_glow 的报告，自动发现（`--workdir`）或显式传路径，输出 `<workdir>/check-report.md`（默认不写 skill 目录），如「12 个语言都在」「主标题边缘没有白边」「外发光和简中一致，半径可调」「副标题底能包住两行字」；有未通过项时退出码 1（`--allow-fail` 可强制 0）。

## P2（全部✅已实现）

- `check_fonts.py` — 写 TEXT 前用 `listAvailableFontsAsync` 检查字体可用性，缺失时按 `--fallback` 记录替代字体。
- `psd_meta_cache.py` — PSD 元数据缓存（路径 + mtime + size），避免反复打开大 PSD。

## 用法示例（全部已实现）

### inspect_psd.py

```bash
python3 scripts/inspect_psd.py --psd <psd> --out task/psd.json --find 音符
python3 scripts/inspect_psd.py --psd <psd> --out task/psd.json --print-tree --max-depth 5
```

### extract_title_layers.py

```bash
python3 scripts/extract_title_layers.py \
  --psd <psd> --plan task/extract-plan.json \
  --spec task/deliverable-spec.json --out task/raw
```

`task/extract-plan.json`：

```json
{
  "schema_version": 1,
  "entries": [
    { "name": "标题装饰 / 线谱", "id": "deco-lines", "kind": "vector_group",
      "path": "中间纸+文案/文案/主标题/线谱" },
    { "name": "标题装饰 / 音符星点", "id": "deco-notes", "kind": "vector_shapes",
      "paths": ["中间纸+文案/文案/主标题/音符/*", "中间纸+文案/文案/主标题/椭圆 2546*"] }
  ]
}
```

- `kind`：`vector_group`（含 group mask / 矢量描边 / 零高度线）/ `vector_shapes`（shape + 图层 Stroke effect）/ `composite`（psd-tools 合成，兜底）。
- `paths` 支持 `*` 通配；`canvas` 默认读 `deliverable-spec.json` 的 `assetCanvas`（也可在 plan 里覆盖 `canvas`）。
- 输出 `layers.json` 记录每个层的 `file` / `tightFile` / `alpha_bbox` / `offset` / `size` / `alpha_sum`。

### validate_deco_layers.py

```bash
# 音符星点：抓缺描边（对比 golden 时 ring 漏像素过多）
python3 scripts/validate_deco_layers.py \
  --candidate task/raw/deco-notes-full.png \
  --golden task/out/cn-figma-title.png \
  --max-ring-golden 0.15 --out task/val-notes.json

# 线谱：抓缺横线（行投影）
python3 scripts/validate_deco_layers.py \
  --candidate task/raw/deco-lines-full.png \
  --golden task/out/cn-figma-title.png \
  --check-golden-wide-lines --out task/val-lines.json
```

- `--golden-mode`：`auto`（按像素量自动判断 deco / full）、`deco`（同层 golden：校验 IoU / 像素差）、`full`（CN 完整图）。
- `--exclude` 传文字掩膜可在 full 模式下忽略标题文字，做更准的缺线/缺描边检测。
- 退出码非 0 表示校验失败（report 里 `ok: false`）。

### check_generated_title.py

```bash
python3 scripts/check_generated_title.py \
  --image task/mivo/en-v2.png \
  --reference task/out/cn-figma-title.png \
  --out task/check-en.json
```

- 默认门限：edge alpha ≤ 8、corner alpha ≤ 16、border mask px ≤ 4、safe margin ≥ 2%、color diff ≤ 60。
- `--expected-aspect` 可选（如 Mivo 4096×1024 的 4.0）；长直线接缝是提示性指标，可用 `--max-seam-run-frac` 开启门禁。
- 背景残留闸 `background_residue`：最大连片奶油色面积 / 字框面积 ≤ `--max-cream-blob-ratio`（默认 0.09），拦「字缝被底色填满」；`--disable-background-check` 可关（报告里就不出这项）。metrics 输出 `cream_blob_ratio`。奶油色是固定 RGB 窗口（R≥235、205≤G≤245、170≤B≤232）；若本轮主标题本体就是该奶油色大面积填充，先调 `--max-cream-blob-ratio` 或关闸并人工确认。

### mivo_prompt_builder.py

```bash
python3 scripts/mivo_prompt_builder.py \
  --spec task/deliverable-spec.json \
  --translations task/translations.json \
  --reference task/out/cn-title-ref.png \
  --out task/prompts.json \
  --style-notes "Gold gradient fill, thin beige stroke, soft outer glow." \
  --negative "Do not add an extra brown stroke." \
  --line-break "EN=Year in|Review"
```

- 默认给 spec 里除 CN 外的所有语言生成；`--languages EN,TH` 可只做最小验证。
- prompts.json 含 `prompt` / `promptSha256` / `referenceSha256` / `key`，可用于 P1 缓存去重。
- 固定写一条字形手感（letterform）通用约束，不写死具体风格词；任务级字形/材质词写进 `deliverable-spec.json` 的 `mivo.styleNotes`（字符串）与 `mivo.negatives`（字符串数组），脚本自动带入（`--negative` 在 spec 基础上叠加；`--style-notes` 传了则覆盖 spec 的 styleNotes）。
- `--line-break CODE=A|B` 输出硬约束 `LINE LAYOUT (MANDATORY): EXACTLY TWO lines ...`；必须恰好两段非空，否则报错退出。也可把断点写进 `deliverable-spec.json` 的 `lineBreak`（如 `{"EN": "Year in|Review"}`，值也支持 `["第一行", "第二行"]`），脚本自动读入；命令行 `--line-break` 优先覆盖 spec。
- `mivo` 块不是对象（例如误写成字符串）时给出中文报错并退出，不再抛 Python 异常。

### compose_frames.py

```bash
python3 scripts/compose_frames.py \
  --spec task/deliverable-spec.json --compose task/compose.json \
  --out task/out-local --contact-sheet
```

compose.json 每个语言：
```json
{
  "languages": {
    "EN": {
      "transform": {"scale": 0.30224, "offsetX": 82.87, "offsetY": 124.99},
      "layers": [
        {"name": "标题装饰 / 线谱", "type": "image", "file": "task/raw/deco-lines-full.png"},
        {"name": "主标题", "type": "image", "file": "task/out/titles/en.png", "fit": "titleRegion"},
        {"name": "副标题 / 文字", "type": "text", "text": "Heartopia Midnight Radio",
         "fontSize": 33.4, "x": 20.18, "y": 52.0, "maxWidth": 551.16}
      ]
    }
  }
}
```

- 省略 `transform` 时用 spec 的 titleRegion 映射（`scale = titleRegion.width / assetCanvas.width`）。
- 图片层按自身 alpha bbox × transform 算矩形并记录 `crop`（供 Figma 上传时裁切）；`fit: "titleRegion"` 的主标题直接铺 titleRegion；图片层可用 `transform: {scale, offsetX, offsetY}` 单独覆盖。
- 文本层自动换行（最多 3 行，来自 spec.textRules.maxLines）；折行宽度取 `maxWidth`（默认 frame 宽）与 `boxWidth`（文本框宽）中更窄的一个，文本框比 maxWidth 窄时按文本框折行；翻译里已有的 `\n` 是硬换行，超出行数时溢出合并到末行（不丢字）；可选 `boxWidth`、`align`（center/left）、`lineHeight`、`fontStyle`、`fill`、`stroke`、`strokeWeight`、`letterSpacingPct`；可选 `--font EN=/path/NotoSans.ttf`。
- 输出 `manifest.json` + `preview-<CODE>.png`（`--contact-sheet` 生成 `contact-sheet.png`）。

### validate_outputs.py

```bash
python3 scripts/validate_outputs.py --spec task/deliverable-spec.json \
  --manifest task/out-local/manifest.json --out task/out-local/validate.json
```

- 校验：语言齐全 / frame 同尺寸 / 不越界 / 无空层 / 图片 aspect / tight bbox 与 transform 一致 / 图层命名与 z 顺序 / text ≤ maxLines / text 与 lines 拼回一致（防丢字）/ 副标题底包含副标题文字 / 主标题宽度 ≤ `maxTitleWidth`（默认 2400，frame 坐标；按合同层名 `主标题` 精确匹配；显式写 `0` 按 0 校验，不回落 2400）。

### figma_build_component_set.py

```bash
# 先生成 JS 看一遍（不动 Figma）
python3 scripts/figma_build_component_set.py --spec task/deliverable-spec.json \
  --manifest task/out-local/manifest.json --out task/out-local/build.json --dry-run

# 实际执行（需要 figma_mcp helper：有 call_tool 和 session_id）
python3 scripts/figma_build_component_set.py --spec task/deliverable-spec.json \
  --manifest task/out-local/manifest.json --file-key <fileKey> \
  --parent-id <section-or-page-id> --page-id <page-id> --helper task/figma_mcp.py \
  --baseline-out task/out-local/baseline.json --out task/out-local/build.json
```

- 流程：快照页面 → 建 12 个 frame（含子层）→ `createComponentFromNode` → `combineAsVariants` → 重命名 `语言=XX` → 按 nodeId 批量上传图片（自动裁 `crop`）→ 校验 `variantGroupProperties`。
- 幂等：同 parent 下已有同名 COMPONENT_SET 时直接报错返回其 ID，不重复创建。
- 字体回退：按 `font`/`fontStyle` 加载 → 同 family 的 Regular → Inter Regular，加载和写入共用同一对 family/style；`fill`/`stroke` 的 hex 颜色支持 3/4/8 位，非法值兜底为黑色（`#000000`），不会把 NaN 写进 Figma。

### figma_apply_glow.py

```bash
python3 scripts/figma_apply_glow.py --component-set-id <setId> \
  --file-key <fileKey> --helper task/figma_mcp.py \
  --radius 2.5 --color FEFDD9 --opacity 79 --spread 0 \
  --out task/figma-glow.json
```

- 给所有非 CN 变体的 `主标题` 设 Figma 投影（外发光）：offset 0/0、spread 0、showShadowBehindNode=true（「显示在透明区域后面」）。
- `--dry-run` 只生成 glow json 不写 Figma；CN 原图自带发光，用 `--skip-languages CN`（默认）跳过。

### check_report.py

```bash
# 自动发现任务目录里的校验/审计/发光报告 → 一页中文总结
python3 scripts/check_report.py --workdir task

# 或显式指定
python3 scripts/check_report.py --spec task/deliverable-spec.json \
  --validate task/out-local/validate.json --manifest task/out-local/manifest.json \
  --generated task/validation/check-en-v2.json --deco task/validation/val-lines.json \
  --glow-json task/figma-glow.json --audit task/out-local/audit.json \
  --out task/check-report.md --json-out task/check-report.json
```

- 只做汇总翻译，不重新计算像素；输入缺失就跳过对应小节。
- 输出默认 `<workdir>/check-report.md`（无 workdir 时 `./check-report.md`）；拒绝写入 skill 目录。
- 有未通过项时退出码 1（`--allow-fail` 强制 0，便于流水线里先出报告）。

### figma_audit.py

```bash
python3 scripts/figma_audit.py --spec task/deliverable-spec.json \
  --manifest task/out-local/manifest.json --component-set-id <setId> \
  --file-key <fileKey> --helper task/figma_mcp.py \
  --baseline task/out-local/baseline.json --glow-json task/figma-glow.json --out task/out-local/audit.json
```

- 只读：核对 `语言` 变体属性 / 变体数 / 尺寸 / 子层名与顺序 / 几何 / 文本内容 / 图片填充；对比 baseline 确认其它页面未变。


### upload_assets.py

```bash
python3 scripts/upload_assets.py --file-key <fileKey> --helper task/figma_mcp.py \
  --map task/upload-map.json --cache task/upload-cache.json \
  --page-id <page-id> --out task/upload-report.json
```

- upload-map.json：`[{"nodeId": "1:2", "file": "path.png", "crop": [x0,y0,x1,y1]?}]`；`crop` 会自动裁切 alpha bbox 后再上传。
- 按内容 hash（文件 + crop）缓存，二次运行同图同节点直接 skip；每次调用 ≤60（默认 40）个槽位，带重试与间隔。

### screenshot.py

```bash
python3 scripts/screenshot.py --file-key <fileKey> --helper task/figma_mcp.py \
  --node 2833:698=task/shots/section.png --node 2829:20=task/shots/en.png \
  --out task/shots/report.json --concurrency 3
```

- 也支持 `--tasks tasks.json`：`[{"nodeId": "...", "out": "path.png", "maxDimension": 2000}]`。
- MCP 调用串行（线程锁），下载并行；202 按退避轮询（默认 10 次）；只做布局/层级验收。

### mivo_batch.py

```bash
# 使用 helper 模块（submit/poll 协议见脚本 docstring）
python3 scripts/mivo_batch.py --prompts task/prompts.json --out task/mivo \
  --helper task/mivo_helper.py --concurrency 3

# 或同步命令模板
python3 scripts/mivo_batch.py --prompts task/prompts.json --out task/mivo \
  --runner-cmd 'mivo-run --prompt-file {prompt_file} --ref {reference} --out {out}'
```

- 缓存键 = code + promptSha256 + referenceSha256；done 且文件存在 → skip；pending 且有 invocationId → 只轮询不重提；timeout/unknown → 记 pending 不盲目重提。

### orchestrator.py

```bash
# 第一段：本地生成 → 校验 → 预览（可断点续跑）
python3 scripts/orchestrator.py local --workdir task --psd <psd> \
  --spec task/deliverable-spec.json --plan task/extract-plan.json \
  --golden task/out/cn-figma-title.png --translations task/translations.json \
  --compose task/compose.json --resume

# 第二段：Figma 落版（必须有本地 validate ok + 显式 --confirm）
python3 scripts/orchestrator.py handoff --workdir task \
  --file-key <fileKey> --parent-id <section-id> --page-id <page-id> \
  --helper task/figma_mcp.py --confirm
```

- 状态写入 `task/pipeline-state.json`；`status` 子命令查看。
- handoff 没有 `--confirm` 会退出码 2；本地 validate 不 ok 会拒绝执行；两步之间保留人工验收/授权门。


### check_fonts.py

```bash
python3 scripts/check_fonts.py --spec task/deliverable-spec.json \
  --manifest task/out-local/manifest.json \
  --file-key <fileKey> --helper task/figma_mcp.py \
  --fallback "Noto Sans SC=Inter" --out task/out-local/fonts.json
```

- 汇总 spec.textRules.fonts、spec.layers 与 manifest 文本层的 font 家族；
- 用 `listAvailableFontsAsync` 查可用性（`--dry-run` 只列需求不查 Figma）；缺失项按 `--fallback FAMILY=替代` 记录，缺 fallback 则退出码 1。

### psd_meta_cache.py

```bash
python3 scripts/psd_meta_cache.py get --psd <psd> --cache task/psd-cache.json --out task/psd.json
python3 scripts/psd_meta_cache.py status --cache task/psd-cache.json
python3 scripts/psd_meta_cache.py clear --cache task/psd-cache.json
```

- 按 路径 + mtime + size 缓存 inspect_psd 的 build_info 结果；命中直接写 out（实测 2.8s → 0.09s），`--force` 可强制重建。


## 实现顺序建议

1. ✅ `inspect_psd.py`、`extract_title_layers.py`、`validate_deco_layers.py`、`check_generated_title.py`
2. ✅ `mivo_prompt_builder.py`、`compose_frames.py`、`validate_outputs.py`
3. ✅ `figma_build_component_set.py`、`figma_apply_glow.py`、`figma_audit.py`
4. ✅ P1：`upload_assets.py`、`screenshot.py`、`mivo_batch.py`、`orchestrator.py`
5. ✅ P2：`check_fonts.py`、`psd_meta_cache.py`
