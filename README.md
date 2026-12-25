# LitBar · 文学线

把素材与初稿托举过文学门槛——**诺奖与现代名作原著实读 × 普通读者与专业编辑双席位盲选**的多宿主写作与审读工具（原名：作家那支笔 / `writer-pen`）。

[作品示例](#作品示例) · [邓煜专题文章集](#邓煜专题文章集) · [v3.0 核心升级](#v30-核心升级) · [安装并试写](#安装并试写) · [怎么改稿](#怎么改稿)

## 作品示例

| 小说与散文 | 纪实人物特写 | 创意文案 |
| :--- | :--- | :--- |
| 把一段经历写成故事。 | 从有出处的采访和细节写一个真人。 | 为一个主题找一种有辨识度的说法。 |
| [![周一见](docs/images/example-literary.svg)](examples/zhou-yi-jian/README.md) | [![邓煜专题](docs/images/example-profile.svg)](examples/deng-yu/README.md) | [![经还在西边](docs/images/example-creative.svg)](examples/journey-team/README.md) |
| **[读《周一见》](examples/zhou-yi-jian/README.md#周一见)** | **[邓煜专题文章集（3 篇）](#邓煜专题文章集)** | **[读《经还在西边》](examples/journey-team/README.md#经还在西边)** |
| 他以为这段关系有了下文，连回家的票都叫室友先别买。看一篇短篇怎样写出误会，又不替另一个人解释。 | 同一批公开一手资料，用三条完全互斥的切口写出三个不同侧面的邓煜：职业去留、格律秩序与同行群像。 | 取经团队要裁掉一人。五个角色各自开口，同样是说自己不能走，却不必照着同一份述职稿念。 |
| [原始提示词](examples/zhou-yi-jian/prompt.txt) · [看改稿取舍](examples/zhou-yi-jian/README.md#为什么这样改) | [写作提示词（整理版）](examples/deng-yu/writing-prompt.md) · [下载双新篇合辑 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/deng-yu/deng-yu-dual.html) | [初始提示词](examples/journey-team/prompt.txt) · [看朗读排版](examples/journey-team/story.html) |

点题名可直接在 GitHub 阅读全文；HTML 文件下载后可用本地浏览器离线阅读精排版。

### 邓煜专题文章集

同一批经过交叉核实的一手采访与报道材料，分别从三个完全独立的观察切口落笔，展示不同结构与收尾如何照见同一个人的不同侧面：

| 篇名 | 观察切口 | 篇幅 | 在线阅读 / 精排下载 |
| :--- | :--- | :--- | :--- |
| **[《邓煜：以数学为生》](examples/deng-yu/README.md)** | **职业去留线**：从 2009 年“我不在乎有多少钱”到 2017 年纽约高薪诱惑与留守学界的诚实选择（原版样文） | 约 3,000 字 | [GitHub 全文](examples/deng-yu/README.md) · [离线 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/deng-yu/story.html) |
| **[《八行与两百页》](examples/deng-yu/ba-hang-yu-liang-bai-ye.md)** | **格律与可读边界线**：从屏幕上李商隐《锦瑟》八行、芝加哥空客厅、纽约七律到巴黎一周无笔记讲两百页，收束于对 AI 划下的“人类可读版本”界线（v3 独立新篇） | 3,043 字 | [GitHub 全文](examples/deng-yu/ba-hang-yu-liang-bai-ye.md) · [微信读书双页 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/deng-yu/ba-hang-yu-liang-bai-ye.html) |
| **[《追一列火车》](examples/deng-yu/zhui-yi-lie-huo-che.md)** | **师友与同行群像线**：从南加大黑板前沉默一刻钟切入，借热尔曼、陈雅华、冯跃峰、岳海天、哈尼、马骁、加拉格尔与娜莫德的目光，写追赶与 2026 年的岔路口（v3 独立新篇） | 3,305 字 | [GitHub 全文](examples/deng-yu/zhui-yi-lie-huo-che.md) · [微信读书双页 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/deng-yu/zhui-yi-lie-huo-che.html) |

> 想在一本书里一键对照翻阅两篇新版独立特写，可直接下载 **[邓煜双新篇合辑 HTML](https://raw.githubusercontent.com/BobbyYue/litbar/main/examples/deng-yu/deng-yu-dual.html)**（内置微信读书双页对开 + 《收获》单栏 / 《读库》眉注 / 《单读》杂志 / 台版洪范直排 5 套出版范式切换）。

## v3.0 核心升级

- **75 篇诺奖与现代名作原文全文库（零文言文）**：内置 `profile` / `fiction` / `creative` 三大题材各 25 篇原著全文（含 25+ 位诺贝尔文学奖得主），`record-study` 通过磁盘子串逐字核验强制每次实读 `>= 5` 篇（跨 `>= 3` 位作者），彻底取消静态规则卡捷径。
- **普通读者 × 专业编辑 双席位 6 票拉丁方盲选**：3 位零理论先验普通读者直觉投票 + 3 位携带原著音叉的专业编辑按职能把关，1:1 等权计票，兼顾“好读抓人”与“事实/结构过硬”。
- **真独立防撞车硬门禁**：`record-study` 拦截高度重合的伪独立切口 brief；`prepare-vote` 自动检测多稿开篇/结尾撞车，明文禁止照搬一手报道原文收尾或把单一生活怪癖当万能留白模板。
- **最多 3 轮原班评委回访 + 全新 4 票正反双盲守门**：每轮微创减法必须递回原班事实责编与原班普通读者销项；终局经 4 席全新正反双盲对比（防“编辑叫好但普通读者觉得越改越干巴”）。
- **微信读书式双页仿真对开精排 HTML**：默认 `weread` 3D 书脊翻页与 5 套出版范式实时切换，支持多版本同册阅读。

## 安装并试写

**1. 在终端安装。** 已经安装过 `litbar`（或旧名 `writer-pen`）的读者直接看第 2 步。首次安装，在终端运行：

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/BobbyYue/litbar.git ~/.agents/skills/litbar
```

**2. 打开 Codex 或支持子 Agent 的 AI 宿主，把下面整段发到对话里。** 不需要先准备素材。

```text
用 litbar 写一篇 300 字以内的短篇，只在对话里给正文。
素材：合租三年，室友搬走前把两把钥匙都留在了桌上。我下班回家，还是按了门铃。
```

想写真人，可以从[邓煜案例的提示词与采访材料](examples/deng-yu/writing-prompt.md)开始；想试角色表达，可以直接用[取经团队的设定](examples/journey-team/prompt.txt)。完整作品默认交付离线双页精排 HTML，也可以像上面一样指定只要正文。

<details>
<summary>已安装，怎样更新？找不到技能怎么办？</summary>

用 Git 安装且没有待保留的修改时，在**原安装目录**运行 `git pull --ff-only`。早期按旧名安装的副本可能在 `~/.agents/skills/writer-pen` 或 `~/.codex/skills/writer-pen`，可直接重命名为 `litbar`，不必再克隆第二份。手动安装的副本请先备份本地改动，不要直接覆盖。

首次安装后若没有出现 `litbar`，重启 Codex 或宿主再试。参见 [Codex 的技能目录说明](https://developers.openai.com/codex/skills/)。

</details>

## 怎么改稿

已经有稿子，不必从头生成，直接进入 `trim`（纯减法剪刀轨）或 `diagnose`（静默审稿排雷轨）：

- **去 AI 味与瘦身（`trim`）**：“把这篇初稿里替人物解释心理、强行点题和采访话筒腔减干净，最后跑正反双盲确认没改干巴。”
- **静默排雷（`diagnose`）**：“只做审稿挑刺，不重写全文：指出哪些段落像编年简历、哪些细节存在时序或事实破绽。”
- **多角度重写（`race`）**：“换两个完全互斥的切口重新写这位人物，要求开篇和结尾各自原生，不能撞车。”

## 维护与许可

[技能总纲](SKILL.md) · [原著实读规范](references/exemplar-learning.md) · [四刀编辑流水线](references/editorial-pipeline.md) · [出版物精排规范](references/publication-typesetting.md) · [单元测试](tests/test_litbar_cli.py) · [版本记录](CHANGELOG.md)

原创代码和文档采用 [MIT License](LICENSE)；外部采访、名作原著语料与引用材料仅用于语感学习与纪实核验，不在此许可范围内。
