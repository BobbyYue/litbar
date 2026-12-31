# LitBar · 文学线

让 AI Agent 写出耐读、有人味、经得起细挑的中文作品（原名：作家那支笔 / `writer-pen`）。

支持从零创作**小说与散文**、**纪实人物特写**、**创意文案（角色独白 / 台词 / 说唱词作 / 杂文）**，也支持给现成初稿**去 AI 味瘦身**或**只审稿挑刺**；默认交付可离线翻阅的微信读书式双页 HTML，也可指定只输出纯文本。

[作品示例](#作品示例) · [一分钟安装与试写](#安装并试写) · [改稿与排版用法](#怎么改稿) · [它为什么没有 AI 味](#它为什么没有-ai-味) · [参考与许可](#维护与许可)

---

## 作品示例

| 小说与散文 | 纪实人物特写 | 创意文案 |
| :--- | :--- | :--- |
| 把一段日常经历写成耐读的故事。 | 从有出处的采访与细节写一个真人。 | 为同一主题找到立得住的角色声音与体裁。 |
| [![过期一天 · 默认地址](docs/images/example-literary.svg)](examples/guo-qi-yi-tian/README.md) | [![邓煜专题](docs/images/example-profile.svg)](examples/deng-yu/README.md) | [![取经团队五裁一专题](docs/images/example-creative.svg)](examples/journey-team/README.md) |
| **[双视角短篇集（2 篇）](#双视角短篇集)** | **[邓煜专题文章集（3 篇）](#邓煜专题文章集)** | **[取经团队五裁一专题集（3 篇）](#取经团队五裁一专题集)** |
| 同一段网络情感素材，从留守者与出走者两面独立成篇。 | 同一批公开一手访谈，从三条互斥切口写数学家邓煜。 | 同一个“五裁一”设定，分别写成短章、闭门散文与说唱 Cypher。 |
| [提示词与素材](examples/guo-qi-yi-tian/writing-prompt.md) · [下载合辑 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/guo-qi-yi-tian/dual-stories.html) | [提示词与出处](examples/deng-yu/writing-prompt.md) · [下载合辑 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/deng-yu/deng-yu-dual.html) | [双体裁提示词](examples/journey-team/writing-prompt.md) · [下载合辑 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/journey-team/journey-team-dual.html) |

> **阅读方式**：点篇名可直接在 GitHub 读全文；下载 `.html` 后用本地浏览器打开，即可体验仿真双页翻书，并可在页面右侧 `Aa → 范式` 实时切换**微信读书双页、《收获》单栏、《读库》眉注、《单读》杂志、台版洪范直排** 5 种书刊版式。

### 双视角短篇集

同一段来自网络的分手搬离素材，分别从留守与出走两个人物视角独立成篇（[下载双视角合辑 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/guo-qi-yi-tian/dual-stories.html) · [提示词与原始素材](examples/guo-qi-yi-tian/writing-prompt.md)）：

| 篇名 | 视角与看点 | 篇幅 | 阅读与下载 |
| :--- | :--- | :--- | :--- |
| **[《过期一天》](examples/guo-qi-yi-tian/README.md)** | **男方留守视角（第一人称）**：玄关两箱酸橘子、过期一天的牛里脊，与取消五分钟又置回的对话框 | 3,314 字 | [在线全文](examples/guo-qi-yi-tian/README.md) · [双页 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/guo-qi-yi-tian/guo-qi-yi-tian.html) |
| **[《默认地址》](examples/guo-qi-yi-tian/mo-ren-di-zhi.md)** | **女方出走视角（第三人称限知）**：侥幸赴约、搬离后的夹层冷场，与“再来一单”忘改默认地址的香菜米线 | 3,334 字 | [在线全文](examples/guo-qi-yi-tian/mo-ren-di-zhi.md) · [双页 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/guo-qi-yi-tian/mo-ren-di-zhi.html) |

### 邓煜专题文章集

同一批交叉核实的一手访谈与报道，分别从三条互不重叠的切口写菲尔兹奖得主邓煜（[下载双新篇合辑 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/deng-yu/deng-yu-dual.html) · [写作提示词](examples/deng-yu/writing-prompt.md)）：

| 篇名 | 视角与看点 | 篇幅 | 阅读与下载 |
| :--- | :--- | :--- | :--- |
| **[《邓煜：以数学为生》](examples/deng-yu/README.md)** | **职业去留线**：从少年时“不在乎有多少钱”到纽约高薪邀约前的犹豫与留守 | 约 3,000 字 | [在线全文](examples/deng-yu/README.md) · [刊物 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/deng-yu/story.html) |
| **[《八行与两百页》](examples/deng-yu/ba-hang-yu-liang-bai-ye.md)** | **格律与可读边界线**：从《锦瑟》八行、芝加哥空客厅到巴黎无笔记讲完两百页证明 | 3,043 字 | [在线全文](examples/deng-yu/ba-hang-yu-liang-bai-ye.md) · [双页 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/deng-yu/ba-hang-yu-liang-bai-ye.html) |
| **[《追一列火车》](examples/deng-yu/zhui-yi-lie-huo-che.md)** | **师友与同行群像线**：借围棋与奥数老师、合作者与审稿同行的目光看追赶与分岔 | 3,305 字 | [在线全文](examples/deng-yu/zhui-yi-lie-huo-che.md) · [双页 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/deng-yu/zhui-yi-lie-huo-che.html) |

### 取经团队五裁一专题集

同一个“《西游记》取经团队裁掉一人”的设定，分别用角色短章、闭门散文独白与中文说唱 Cypher 写出三种声部（[下载双新篇合辑 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/journey-team/journey-team-dual.html) · [双体裁提示词](examples/journey-team/writing-prompt.md)）：

| 篇名 | 视角与看点 | 篇幅 | 阅读与下载 |
| :--- | :--- | :--- | :--- |
| **[《经还在西边》](examples/journey-team/README.md)** | **角色短章小品**：五人各取两三桩西行旧事自陈心志，留白简净，点到即止 | 约 900 字 | [在线全文](examples/journey-team/README.md) · [朗读 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/journey-team/story.html) |
| **[《驿站夜闩》](examples/journey-team/yi-zhan-ye-shuan.md)** | **闭门散文独白**：荒山驿站落闩单谈，五人卸下场面话亮出各自不可替代的组织底牌 | 2,226 字 | [在线全文](examples/journey-team/yi-zhan-ye-shuan.md) · [双页 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/journey-team/yi-zhan-ye-shuan.html) |
| **[《一盏油灯五道闩》](examples/journey-team/yi-zhan-you-deng-wu-dao-shuan.md)** | **中文说唱 Cypher**：4 行重鼓短引开场，切入木鱼低音、急拍密押等五人五种说唱 Flow | 2,400 字 | [在线全文](examples/journey-team/yi-zhan-you-deng-wu-dao-shuan.md) · [双页 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/journey-team/yi-zhan-you-deng-wu-dao-shuan.html) |

---

## 安装并试写

支持 Codex、Claude Code、Antigravity 等兼容 `SKILL.md` 且具备子 Agent 能力的 AI 宿主。

**1. 克隆到技能目录**（已安装过可直接看第 2 步）：

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/BobbyYue/litbar.git ~/.agents/skills/litbar
```

**2. 打开对话直接试写**（无需配置参数，也不用先准备长篇素材）：

```text
用 litbar 写一篇 300 字以内的短篇，只在对话里给正文。
素材：合租三年，室友搬走前把两把钥匙都留在了桌上。我下班回家，还是按了门铃。
```

想体验完整长文与双页精排 HTML，可直接复制上方三组案例的提示词：[双视角短篇小说](examples/guo-qi-yi-tian/writing-prompt.md) · [纪实人物特写](examples/deng-yu/writing-prompt.md) · [角色独白与说唱词作](examples/journey-team/writing-prompt.md)。

<details>
<summary>其他宿主路径、版本更新与常见问题</summary>

- **其他宿主目录**：若你的宿主从 `~/.codex/skills` 或 `~/.claude/skills` 读取技能，把克隆目标换为对应目录下的 `litbar` 即可；首次安装后若未识别，重启宿主再试（参见 [Codex 技能目录说明](https://developers.openai.com/codex/skills/)）。
- **如何更新**：在原安装目录运行 `git pull --ff-only`（若有未提交的本地修改请先备份）。
- **旧名兼容**：早期按 `writer-pen` 安装的目录可直接重命名为 `litbar`，对话中说“用 `litbar`”或“用作家那支笔 / `writer-pen`”均可触发。

</details>

---

## 怎么改稿

手里已经有初稿，或者想换一种体裁与书刊版式时，直接在对话里用自然语言吩咐即可：

| 你想做的事 | 直接这样对 AI 说（按需替换素材） | 对应工作方式 |
| :--- | :--- | :--- |
| **给现成草稿去 AI 味、挤水分** | “用 `litbar` 把这篇草稿里替人物解释心理、强行点题和采访话筒腔减干净，别扩写加戏。” | **纯减法剪刀轨**：只删赘肉与硬伤，最后跑正反双盲确认没把原文改干巴 |
| **只审稿挑刺，不动原文** | “用 `litbar` 只做审稿诊断，不要重写：指出哪些段落像简历罗列、哪些时间和细节有破绽。” | **静默审稿轨**：只指出当前文本真实存在的问题，不背诵无关规则 |
| **同一素材换视角、换体裁或指定风格** | “用 `litbar` 按冷峻冰山对白风（或罗生门反转 / 科幻寓言 / 祛魅人物志 / 说唱韵律 / 辛辣杂文）写这段材料” | **15 类风格精准路由**：自动从对应细分风格书架选读 `>= 5` 篇对口名作全文校准语感，并拦截多稿撞车 |
| **指定出版物排版风格** | “交付 HTML 时默认用《读库》宽边眉注版（或《收获》单栏 / 《单读》杂志 / 台版洪范直排）” | **多范式精排**：既可在生成时指定默认版式，也可在网页右侧 `Aa` 菜单随时切换 |

---

<a id="v30-核心升级"></a>

## 它为什么没有 AI 味

大模型直接写文章容易滑向“细节堆砌、替读者总结中心思想、段尾强行升华”，而靠塞一堆“禁止排比、禁止升华”的口诀往往只会越写越僵。`litbar` 把一次写作拆成了接近真实编辑部的四道工序：

- **动笔前先按 15 类风格读真原著，不背二手口诀**：内置 **105 篇**中外现当代名家与 **42 位诺贝尔文学奖得主**的白话原著全文（小说散文、纪实特写、高张力创意表达各 **35 篇**，细分为冷峻冰山、都市褶皱、罗生门冷讽、现代寓言科幻、学者肖像、亲缘自传、一线口述、说唱韵律、戏剧交锋、辛辣杂文等 **15 类风格流派**，**0 篇文言文**）。每次写新稿前，Agent 先按目标风格现场通读至少 **5 篇**对口原著全文（跨 ≥ 3 位作者）校准语感；也可用 `add-exemplar` 随时添入偏爱的作家作品。
- **三切口独立试写，硬拦截模板撞车**：同一题目由 3 个隔离的子 Agent 从三条互斥切口同时起草；系统自动拦截雷同大纲与相似开头/结尾，禁止把某一个生活小动作当成万能“松弛留白”结尾反复套用。
- **普通读者 × 专业编辑 1:1 盲选**：三份初稿打乱顺序匿名编号，交给 **3 位普通读者席**（不喂写作理论，只凭直觉投“好不好看、像不像真人”）和 **3 位专业编辑席**（分别把关结构节奏、事实逻辑与 AI 匠气）等权计票，避免选出“技巧工整但没人爱看”的考场作文。
- **单向减法回访 + 双盲防改干巴**：改稿只做减法与硬伤核销，每轮修改必须递回**原班责编与原班读者**复核（最多 3 轮）；定稿前再由 **4 席全新评委**做正反顺序双盲对比——一旦编辑叫好但普通读者觉得“删得太干巴了”，自动退回保护原稿。

---

## 维护与许可

[技能执行总纲](SKILL.md) · [原著实读规范](references/exemplar-learning.md) · [四刀编辑流水线](references/editorial-pipeline.md) · [出版物精排规范](references/publication-typesetting.md) · [原著书目清单](corpus/manifest.json) · [单元测试](tests/test_litbar_cli.py) · [版本记录](CHANGELOG.md)

原创代码和文档采用 [MIT License](LICENSE)；内置或引用的外部访谈、名作原著语料仅用于本地语感学习与纪实核验，不在此开源许可范围内。
