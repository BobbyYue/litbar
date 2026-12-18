# 实际审读调用与恢复

正常写作使用 [统一入口](workflow.md)；本页供底层排错与维护，不替代文学方法或实际阅读。

## 模块职责

- writing_run负责稿件、人物关联、自查、编辑取舍和原生交付。
- writing_lifecycle负责写前/写中阶段、候选、隔离材料、文学轮次和呈现证据。
- writing_execution负责稳定宿主任务ID、实际派发、原始返回绑定和受检出口。
- writing_host负责原生工具的真实调用、采集和恢复。

workflow.json只保存不可变路径和输入关联，不复制以上模块的轮次、状态或结论。
新任务固定代码、配置、方法和模板的独立副本；恢复时使用原副本和原登记库。
本包独立运行，不依赖其他skill的安装，不以修改本包同步改变其他skill。
发布文件清单由runtime_bundle生成与验证，不凭“以前相同”推断其他包仍一致。

宿主提供稳定请求/作品方向ID，同任务修订累计三轮；不同请求不因素材相同而合并。
默认登记库是~/.local/state/writing-skills/tasks.sqlite3，可在初始化明确指定，恢复时不得换库清零。
SQLite事务、文件锁和原子写入保护正常并发；这不是同用户防篡改的安全隔离。

## 真正派发与收集

candidate返回本轮精确材料路径及三种等价接入方式（`host_bridge`、`portable_bridge`、`cli_bridge`），按宿主能力选择其一，全部复用同一隔离、去重与原始返回绑定规则：

1. **JS 宿主桥接（Codex / 通用适配器）：** 在宿主代码工具中加载固定运行副本的 `writing_host.js`，调用 `runWritingHost(tools, candidate.host_bridge.options)`。桥接器自动识别 Codex 原生工具或通用子 Agent 工具（`run_command`/`exec` + `spawn_agent`/`invoke_subagent` + `wait_agent`），也可显式传入 `options.adapter` 接入自定义宿主。
2. **通用子 Agent 协议（无 JS 沙箱的宿主，如 Antigravity / Claude Code / Cursor）：** 直接运行 `writing_host.py` 的 `prepare → claim → started --input → finish --input`。宿主使用自身隔离 subagent 工具（`fork_context: false`）执行 `prompt` 文件内容，并以 `protocol: "portable-subagent"` 封装原始返回（`{protocol, host, arguments, spawn, result: {completed}}`），通过 `--input` 传私有 JSON 文件，避免 PTY 长度限制。
3. **独立 CLI 后端：** 运行 `writing_execution.py review --backend <codex|claude|custom>`（或设置 `LITBAR_REVIEW_CLI`，兼容旧版 `WRITER_PEN_REVIEW_CLI`）。默认 `codex`（`codex exec --ephemeral --sandbox read-only`），另支持 `claude`（`claude -p --output-format json --no-session-persistence --permission-mode plan`）与 `custom`（由 `LITBAR_CUSTOM_RUNNER` 指定隔离执行命令，读 stdin 提示词并写 `LITBAR_ANSWER_PATH`，同时兼容旧版 `WRITER_PEN_*` 环境变量）。

无论使用哪种适配层，原始返回均原样保留；代码只能补身份和版本绑定、还原已提供的精确锚点，不能补评语、问题、理由或PASS。
专业与读者彼此不同、与作者不同，本任务以往轮次也未使用；读者不收作者意图、人物分析或专业意见。
共用方法由程序按角色分发。调用日志、原始事件、会话ID及派生结果留在私有任务目录，不自动变为公共案例。
缺少桥接能力就报告阻塞，不用作者手填回执冒充调用。
共享全局设置、文件访问能力和模型家族不属于实验隔离；只使用对应角色获准的材料。

## 中断恢复

相同任务与材料重试实际调用，复用已捕获返回，只补缺少或被阻塞的工作。
每项技术尝试最多两次，文学批次累计最多三轮；同一批只计一次，不另开目录清零。
已知仍在运行的审读者沿用原agent_id，不重复启动。

spawn返回丢失或启动状态不明时保留launch-uncertain，停止自动重发。
只有操作者确证没有任何子任务启动后，才使用：

```bash
python3 writing_host.py recover-launch LIFE --request REQUEST_ID --confirmed-no-agent --reason REASON
```

留下依据后允许本批下一次技术尝试，不增开文学轮次，不用于重发已知存活的审读者。
无法查明是否启动时保持阻塞。结构错误属于技术失败，格式正确的负面意见属于内容问题；
无效返回不能永久缓存成成功，也不能伪装成审美不通过。

## 汇总与交付

finish-review先导入真实角色结果；需要编辑决定时保持本批开启，作者另记取舍后继续同一批。
必须修复的问题不能用取舍豁免，可选建议不自动阻塞；原始返回和verdict不改写。
原生汇总、生命周期和实际交付必须绑定同一稿件版本，最终走统一入口的check/deliver。
三轮后当前稿仍未通过时，沿用带说明的草稿出口，不开第四轮，不以旧稿通过冒充当前通过。
缺少真实调用、未完成阶段和旧版本证据不能用草稿标志绕过。

呈现单独更新仍须绑定新HTML、资源和实际页面证据；正文或阅读影响改变时，旧文学审读不复用。
计量缓存只复用相同内容和依赖的程序计算，不复用缺失或变更的语义评语。
stats报告实际控制器耗时、输入输出字节和重试，不伪称模型token数、推理耗时或文学质量提升。

## 验证边界

受检入口只约束合作调用者，不能拦截宿主所有自由输出；本包不安装宿主全局钩子。
文件摘要、角色ID和实际调用记录不证明认真阅读、语义正确、真实生成顺序或人类共鸣。
旧任务先用runtime_bundle兼容性检查定位原版本需求，不自动改写历史摘要来让新程序放行。
版本固定是恢复性措施，不是防篡改存储；私稿、审读和页面证据只存获准私有目录。
