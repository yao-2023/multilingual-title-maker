# Pitfall Log

按需查阅：只在处理多语言标题字、PSD 拆层、Mivo 生成或 Figma 落版时按关键词搜索，不整份加载。例如 `rg -n "描边|切边|组件|202" references/pitfalls.md`。

## 维护规则

- 每条 2–4 行：症状 → 根因 → 处理/防回归；写清关键词，便于搜索。
- 新坑先查重；同一根因合并到已有条目。
- 已由脚本/校验自动拦截的坑标 `[已校验]`，只保留触发条件和入口。
- 日志控制在约 130 行；超出时把稳定规则提升到 SKILL.md / reference / 校验脚本后从日志移除。
- 每次修复后：发现新坑或新边界追加/更新一条；没有新坑不写。

## 条目

### 1. 装饰层看起来还被平切（缺描边/缺横线） [已校验]

- 症状：音符/星点顶部被平切，或标题后面少了几条横线。
- 根因：PSD 数据没丢（Stroke 2.0 启用、4 条横线是零高度矢量描边）；是按 layer bbox 紧裁导出时，超出 bbox 的 2px 外描边被裁掉、零高度矢量描边被丢。1528×397 的裁片只覆盖了 (1191,900)-(2719,1297)，本来就装不下外描边。
- 处理：从**完整 PSD 画布**按锚点渲染（1531×412，锚点 (1191,895)），不要从 tight bbox 裁片贴回；参数化读取 Stroke 的 size/position/color，不手调 1.85px 之类常量；导出后做边界 alpha 断言 + ≥2px padding。

### 2. 装饰层做成全画布透明矩形 / 共用一套 x/y/w/h

- 症状：装饰层很大、互相重叠、难选中难移动，也让紧裁切失效或掩盖问题。
- 根因：把“共享 transform”误写成“共享矩形”。旧规范要求每个装饰按自身 alpha bbox 紧裁。
- 处理：每个语言定义一个唯一 transform（scale+offset）；每个装饰用**自身 alpha bbox × transform** 算自己的 x/y/w/h；同一语言多个装饰共享 transform，不共享矩形；统一 scaleMode（FIT 或严格等比 FILL）。

### 3. 装饰图被 FILL 裁切

- 症状：装饰图片上下或左右被切掉一条。
- 根因：图片宽高比与矩形宽高比不一致，又用了 cover 语义的 FILL。
- 处理：图片画布尺寸与矩形比例一致（见 1 的完整画布），或统一 FIT；写完用 `getImageByHash().getSizeAsync()` 核对实际尺寸与比例。

### 4. 同语言两个装饰层坐标不一致

- 症状：线谱和音符星点相对简中偏了（本次 EN 偏 2.87 / 0.99）。
- 根因：两层分别手填坐标。
- 处理：同一 transform 统一计算；audit 断言同语言装饰共享同一 transform / 同一偏移规则。

### 5. 生成图切边被烘焙进源图 [已校验]

- 症状：主标题边缘像被切过，重试一次仍有残留（TC v1 上边缘 alpha=40，v2 还有 2，v3 才干净）。
- 根因：切边已烘焙进生成图/裁剪范围；同时 canvas_bbox 贴到上下边。
- 处理：重新生成并留 ≥3–5% 透明安全边距；合成时 contain + 2px inset；用 `check_generated_title.py` 自动断言四边/四角 alpha=0（阈值以上）。

### 6. 把 `find_title_cuts.py` 当切边检测用

- 症状：以为切边检测已有脚本可复用。
- 根因：`find_title_cuts.py` 只找断行处的竖向空隙，不检测边缘裁切/内部接缝。
- 处理：新增 `check_generated_title.py`：四边/四角 alpha、safe margin、aspect、bbox、边缘截断、长直线接缝、颜色/alpha 分布；文案仍必须人工逐字核对。

### 7. Mivo 提示词没写硬约束 / 写成通用规则

- 症状：纹理漂移、多出棕色描边、多出装饰。
- 根因：硬约束（“纹理照抄参考图”）没写；或把任务级负向约束（“不要额外棕色描边”）写死成通用规则。
- 处理：模板固定硬约束 + 精确文案/Unicode/换行 + 完整样式 2x 参考图（只关 Outer Glow、不裁边）+ 画布/比例/安全边距/透明底 + 禁止额外文字/描边/发光/装饰/背景；任务级负向约束放任务配置，不写死；生成后跑 copy / edge / style 校验。

### 8. 组件母版后补 / combineAsVariants 不接受 FRAME

- 症状：交付时还是 12 个普通 FRAME；或 `combineAsVariants` 报错 `COMPONENT_SET cannot have children of type other than COMPONENT`。
- 根因：先建 FRAME 后转组件；Figma 插件 API 要求先转 COMPONENT。
- 处理：一开始直接建 COMPONENT；或先 `figma.createComponentFromNode(frame)` 再 `combineAsVariants(comps, parent)`；合并前命名 `语言=CN`，合并后读 `variantGroupProperties` 校验（不要假设自动变 `=xxx`）；重跑幂等，避免重复组件集。

### 9. CN 变体旧命名/旧层没统一

- 症状：11 个新语言是合同命名，CN 仍是 `cn主标题 1` 等旧名/旧层。
- 根因：CN 沿用旧稿没纳入合同。
- 处理：12 个变体统一按交付合同命名；CN 是否带日期/活动时间等旧层先决定保留或移除。

### 10. 截图分辨率不足就下结论

- 症状：截图看不清切边/描边细节，或误以为 Figma 只能出 1x。
- 根因：`maxDimension` 只缩不放（当前节点/参数）。
- 处理：像素核对用 2x 导出 / `download_assets` 原图资产；截图只用于布局/层级/对齐。

### 11. 截图 URL 返回 202 当报错 / 串行等待放大

- 症状：截图下载为空 / 整体很慢。
- 根因：202 是异步 pending 不是错误；11 语言串行截图/上传/校验，Mivo 生成与人工验收才是主耗时。
- 处理：按 Retry-After / 退避轮询（或直接 curl）；上传/截图限流并行；Mivo 并行提交 + 缓存（prompt/reference/copy hash），超时不盲目重提；PSD 元数据缓存复用，不要并行 PhotoCraft 渲染超内存。

### 12. 把任务特定节点 ID 写死进规范

- 症状：规范里出现 `2792:35`、`2833:374` 等任务特定 ID，换任务就失效或误改。
- 根因：把一次任务的具体对象写死。
- 处理：规范写成“只写当前明确授权页面/节点；写前重读（旧 ID 可能 stale）；旧母版只读；写后跨页 audit”。

### 13. 照搬旧 skill 的移动端两行规则 / 字体缺失

- 症状：横向标题被强行拆两行；Figma 写入时字体不可用。
- 根因：旧 skill 是移动端 750×586 竖版规则；本任务 1531×412 是横向标题；字体未先查。
- 处理：换行按实际画布/文案判断（塞不下 2 行，2 行塞不下 3 行）；写入前 `listAvailableFontsAsync` 检查并记录 fallback；TH 分词、JP/KR 语义断点、FR `œ`、DE/ES/PT 变音符单独验收。

### 14. 可编辑性边界没说清

- 症状：交付后被要求“主标题能改字”。
- 根因：Mivo 主标题是位图，不是可编辑 TEXT；只有副标题/活动时间/日期是 TEXT。
- 处理：开工前确认主标题是否要求可编辑；需要可编辑就得换方案，不能默认 Mivo 能满足。

### 15. Figma 外发光（投影）整块发光 / 马赛克

- 症状：用 Drop shadow 给主标题补外发光时整条矩形发亮；或边缘出现马赛克。
- 根因：把 PSD 的 choke（如 6%）直接换算成 Figma spread 会让投影按 bounding box 铺满；未勾选「显示在透明区域后面」（`showShadowBehindNode=false`）会马赛克。
- 处理：spread 必须 0；勾选「显示在透明区域后面」（`showShadowBehindNode=true`）；用 `figma_apply_glow.py` 批量设置，`figma_audit.py --glow-json` 复核；CN 原图自带发光，不动。

### 16. 外发光参数写死成年终数据那一套

- 症状：换一个 PSD（不同发光颜色/强度/半径）时，直接照搬 `#FEFDD9` / 79% / 2.5，发光和简中对不上。
- 根因：把单个案例的 PSD OuterGlow 数值当成通用规范。
- 处理：每次都从**当前任务** PSD 的 OuterGlow 读 size / color / opacity，按 `radius = size × (titleRegion.width / assetCanvas.width)` 换算；spread 永远 0、`showShadowBehindNode=true`；`figma_apply_glow.py` 支持任意 3/6 位 hex、0–100% 不透明度、自定义跳过语言；`figma_audit.py --glow-json` 按同一份参数复核。详见 `references/deliverable-spec.md`「外发光」。

### 17. Mivo 忽略「Allowed line break」仍然排单行

- 症状：提示词里写了 `Allowed line break: A|B`，6 张里 5 张仍输出单行（宽高比 ~4.9–7）。
- 根因：措辞让模型把断行当可选项。
- 处理：改写成硬约束 `LINE LAYOUT (MANDATORY): EXACTLY TWO lines ... Do NOT render the whole phrase on one line.`；`mivo_prompt_builder.py --line-break A|B` 已默认输出这种硬约束；生成后看宽高比（两行约 2.5–4.2，单行约 4.6–7）快速判断。

### 18. 两行主标题字缝被奶油色填满（背景残留） [已校验]

- 症状：ID 两行版字缝里出现整片 #FEE8CF 奶油色，像带了一块底色；单行版没这个问题。
- 根因：Mivo 把「light cream edge」画厚了 / 连成片，旧检查（edge/alpha/色差）都看不出来。
- 处理：`check_generated_title.py` 新增 `background_residue` 闸（最大连片奶油色 / 字框面积 > 0.09 判废）；生成提示词里把「thin light-cream edge, do NOT thicken」写成硬约束；不合格重跑。

### 19. 只写材质不写字形 → 拉丁字母不 Q 弹

- 症状：中文参考是圆胖跳脱的手写风，换英文/拉丁字母后变成规矩的几何粗体；材质对，但「Q 弹感」没了。
- 根因：提示词只写了材质/颜色/描边/高光，还写「same stroke width / same scale」；`No extra decorations` 把可爱小装饰也挡住了。
- 处理：模板固定加一行「Match the reference's letterform character…」；**每轮先按 `references/cn-title-style-analysis.md` 分析本轮简中字形**，把本轮观察到的胖瘦/圆润度/倾斜/跳动写成 `mivo.styleNotes`（不要沿用上一轮的字形词）；复核时对照参考图看字形手感。
