---
name: litbar
description: "现代文学与创意写作、审稿去 AI 味技能（小说散文 fiction / 纪实人物特写 profile / 角色独白·台词·说唱词作·杂文 creative）：写新稿强制现场实读 >=5 篇诺奖与现当代原著全文校准语感，经三切口独立起草、普通读者×专业编辑 6 席盲选、最多 3 轮原班回访减法与 4 票双盲防改干巴定稿，默认交付微信读书双页精排 HTML（内置 5 套出版版式）。亦支持现成稿纯减法瘦身（trim）与静默审稿（diagnose）。兼容 LitBar、文学线、writer-pen、作家那支笔、writer-editor、编辑那把剪刀、litbar-spark。"
---

# LitBar · 文学线

核心原则：**不靠静态二手写作口诀教 AI 套模板，也不用古奥文言污染现代白话语感**——写新稿前由 `litbar_cli.py` 强制现场通读 `>= 5` 篇对口现代/诺奖原著全文（[corpus/manifest.json](corpus/manifest.json)，0 文言文），再经多切口双席盲选与单向减法双盲守门定稿。

---

## 1. 三轨分流与按需加载模块（Progressive Disclosure）

先判断任务轨道，**只按需读取当前轨道用到的参考规范**，不必预加载无关模块：

| 轨道 | 触发场景 | 核心流程与硬门禁 | 按需读取的模块 |
| :--- | :--- | :--- | :--- |
| **`race`**<br>实读赛马轨 | 从零创作小说/散文（`fiction`）、纪实特写（`profile`）、文案/对白/说唱/杂文（`creative`），或把流水账重构成完整作品 | `init`（自动输出推荐书单）→ `read_file` 通读 `>= 5` 篇原著全文（跨 `>= 3` 位作者）→ `record-study`（子串硬核验 + 切口防撞车）→ 3 子 Agent 隔离起草 → 3 读者 + 3 编辑双拉丁方盲选 `v1` → 最多 3 轮原班回访减法 → 4 票正反双盲守门 | [原著实读与纪实红线](references/exemplar-learning.md)<br>[四刀编辑流水线](references/editorial-pipeline.md) |
| **`trim`**<br>纯减法剪刀轨 | 用户已有初稿，要求去 AI 味、删心理翻译句、压缩篇幅或局部精修 | `init --track trim` → 预检扫描 + 零背景盲读 + 单向减法（禁扩写加戏，字数 `<= 原稿×1.05+10`，禁塞“怎么说呢/害”伪松弛）→ 原班回访 + 4 票正反双盲防改干巴 | 仅看 [四刀编辑流水线](references/editorial-pipeline.md) 第三、四节（**无需加载书库**） |
| **`diagnose`**<br>静默审稿轨 | 只点评、审稿挑刺、判断某条修改意见是否站得住（不改写正文） | `init --track diagnose` → 排查工整匠气与事实硬伤，保护野生留白与鲜活口语 → `finalize --diag-file`（未触发的禁令绝不在回复末尾背书） | 无需额外加载子模块 |

---

## 2. 标准 CLI 执行骨架

```bash
CLI=~/.agents/skills/litbar/scripts/litbar_cli.py

# 1. 初始化任务（race 轨自动按 3×5=15 类风格识别对口原著并输出推荐书单；亦可显式指定 --style <style_id>）
python3 "$CLI" init <work-dir> --track auto --genre auto [--style auto|<style_id>] --prompt-file prompt.txt [--source-file dossier.md] [--max-chars 4500]

# 2. [仅 race 轨] 并行 read_file 通读 >=5 篇对口原著全文（跨 >=3 位作者；外部原著可用 add-exemplar 入库）
python3 "$CLI" record-study <work-dir> --study-file study_record.json

# 3. [仅 race 轨] 3 个隔离子 Agent 并发起草 → 6 席（3 普通读者 + 3 专业编辑）双拉丁方盲选出 v1
python3 "$CLI" register-cut <work-dir> --cut <cut_1> --file cut1.txt
python3 "$CLI" register-cut <work-dir> --cut <cut_2> --file cut2.txt
python3 "$CLI" register-cut <work-dir> --cut <cut_3> --file cut3.txt
python3 "$CLI" prepare-vote <work-dir>
python3 "$CLI" tally-vote <work-dir> --votes votes.json            # 亦支持 --votes-dir <dir> 直读子 Agent 回复

# 4. 单向减法 + 原班责编/读者回访销项（硬上限 3 轮，自动附段落 Diff）+ 全新 4 票正反双盲守门
python3 "$CLI" register-revision <work-dir> --file rev_1.txt
python3 "$CLI" record-callback <work-dir> --verdict-file cb_r1.json # 亦支持 --editor-file a.md --reader-file b.md
python3 "$CLI" prepare-guard <work-dir>
python3 "$CLI" finalize <work-dir> --guard-votes guard.json --out output/<作品名>/<作品名>.txt  # 零硬伤可 --keep-v1

# 5. 出版物精排 HTML（默认 weread 微信读书双页 3D 翻页；若用户明确只要纯文本则跳过此步）
python3 "$CLI" render-html --text output/<作品名>/<作品名>.txt --out output/<作品名>/<作品名>.html [--preset weread|classic|duku|modern|vertical] [--editions-json editions.json] [--notes-file notes.txt]
```

---

## 3. 交付与版式路由边界

- **书单与 15 类风格动态查询**：不要凭记忆猜书库路径，书目以 `init` 生成的分风格书架或 `python3 "$CLI" list-corpus [--genre <genre>] [--style <style_id>] [--group-by-style]` 为准（15 类风格对照表见 [references/exemplar-learning.md](references/exemplar-learning.md)）。
- **纪实人物硬红线（`profile`）**：必须拉取精读一手专访/原声全文（禁只看二手摘要），严禁虚构事实，全文采访话筒句 `<= 2` 处且零喜报套话（详见 [references/exemplar-learning.md](references/exemplar-learning.md) 第四节）。
- **多版式精排与面板同步**：用户指定特定刊物风格或同台打样（`classic`《收获》单栏 / `duku`《读库》眉注 / `modern`《单读》杂志 / `vertical` 洪范直排 / `--showcase`）时，按需查阅 [出版物精排规范](references/publication-typesetting.md)。在支持 Artifact 面板的宿主中，同步用原生 `write_file` / `edit_file`（`ArtifactMetadata: {UserFacing: true, RequestFeedback: false}`）将 HTML 写入会话 Artifact 目录。
