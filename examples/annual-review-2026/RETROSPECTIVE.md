# 踩坑与优化记录 — 年终数据 KV 多语言标题字

案例：`examples/annual-review-2026`（Figma 组件母版 `4025:15`，12 语言）。
完整条目见 `references/pitfalls.md`（1–19）；这里是本案例的经过、评审结论与已落实的优化。

## 一、这轮踩过的坑（按发生顺序）

1. **装饰切线（误判 3 轮）**：先以为是 1528×397 图放进 1531×412 比例框被 FILL 裁切 → 补画布仍切；真正根因是 PSD 导出的装饰图本身少了音符/星点 2px 外描边和线谱 4 条横线 → 从完整画布按锚点重绘（pitfall 1）。
2. **装饰矩形 vs transform**：同一语言两个装饰共享 transform，不共享矩形；各自按自身 alpha bbox 算（pitfall 2）。
3. **图片比例 / FILL 裁切**：图片画布与矩形同比例或用 FIT（pitfall 3）。
4. **EN 音符星点偏移**（2.87 / 0.99）→ 与线谱层对齐（pitfall 4）。
5. **主标题切线**（TC v1→v4b，切边被烘焙进源图）→ 重生成 + 安全边距（pitfall 5）。
6. **Mivo 提示词**：把「纹理严格照抄参考图」写成硬约束；任务级负向约束只放配置（pitfall 7）。
7. **组件母版**：`combineAsVariants` 不接受 FRAME → 先 `createComponentFromNode`，再命名 `语言=XX`（pitfall 8）。
8. **外发光**：Figma 用 Drop shadow；PS choke 不能当 spread（会整块矩形发光，spread 必须 0）；必须勾选「显示在透明区域后面」（`showShadowBehindNode=true`，否则马赛克）（pitfall 15）。
9. 其它：截图 202 退避（11）、不写死节点 ID（12）、不照搬移动端两行规则（13）、可编辑性边界（14）。

## 二、评审（reviewer，2026-12-29）

- 方向对，但有几处归因要改：装饰切线是导出链路（tight bbox 裁片 + 零高度矢量描边）导致，PSD 数据没丢；装饰应按自身 bbox 紧裁、共享 transform 不共享矩形；`find_title_cuts.py` 不能当切边检测；组件应一开始就建 COMPONENT + 交付合同；不要写死任务节点 ID。
- P0：完整画布/效果提取 + CN 对照校验；装饰 tight bbox/shared transform + 切边校验；Mivo 模板 + 新 edge checker；交付合同 + COMPONENT_SET 一步到位；Figma 授权/幂等门禁。
- P1：批量上传/截图；Mivo 并行 + 缓存；orchestrator 两段式并保留授权门。
- P2：字体检查、PSD 元数据缓存。

## 三、已落实的优化

- 模板化 Mivo 提示词 + 生成后校验：`mivo_prompt_builder.py` / `check_generated_title.py`。
- 全画布重绘装饰（含描边/横线）：`extract_title_layers.py` + `validate_deco_layers.py`。
- 交付合同 + 本地合成预览 + 合同校验：`deliverable-spec.json` / `compose_frames.py` / `validate_outputs.py`。
- Figma 组件集一步到位 + 写后复核：`figma_build_component_set.py` / `figma_apply_glow.py` / `figma_audit.py --glow-json`。
- 效率：批量上传（`upload_assets.py`）、批量截图（`screenshot.py`，202 退避）、Mivo 并行缓存（`mivo_batch.py`）、orchestrator 断点续跑、PSD 元数据缓存（`psd_meta_cache.py`，2.8s → 0.09s）、字体检查（`check_fonts.py`）。
- 文档：19 条踩坑、脚本清单、交付合同、Mivo 模板、CHANGELOG、42 项测试。

## 四、本地缓存

- 大文件（源 PSD 中间产物 621MB、Mivo 原图 160MB、截图、PSD 解析 JSON 等）放在仓库根 `cache/annual-review-2026/`（已在 `.gitignore`），不进 git。
- 需要的小体积结果已挑选进 `examples/annual-review-2026/`。

