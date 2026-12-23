# 交付前，验证记录还有效吗？

复旦大学人机交互课程 Final Project 4 · 基于 Coding Agent 的软件工程质量增强 · 自研软件路线

[项目仓库](https://github.com/Starry-Curry/HCI_PJ) · [项目报告 PDF](report/项目报告.pdf) · [可编辑报告](report/项目报告.docx) · [托管 CI](https://github.com/Starry-Curry/HCI_PJ/actions/workflows/release.yml) · [逐条结果](evidence/summary/pairs.csv)

Lab2 的打包器会检查过去的验证状态，再读取工作区中的文件。如果验证后模型被改写，原脚本仍会生成完整包。本项目把提交号、验证记录、测试、归档字节和 GPT 的逐行审查关联到同一变更。

> **参与复核的同学先只打开 team/组员任务.html**，完成后再看实验结果。

## 怎样看结果

下载后直接打开 `report/审查工作台.html`。在 R38 比较内容摘要，在 R42 观察误阻修正，在 R24 查看最后一次失败被隐藏的反例。在 R45 检查异常输入怎样改变判断。工作台内的复跑命令无需联网。

|流程|通过|阻断|待复核|漏放|误阻|
|---|---:|---:|---:|---:|---:|
|A 原始打包|47|1|0|23/24|0/24|
|B 原流程加规则|34|14|0|10/24|0/24|
|C 原流程加 GPT 审查|20|1|27|1/24|5/24|
|D 规则加 GPT 审查|19|14|15|0/24|5/24|

主实验有 48 个受控变更，开发集 32 项、留出集 16 项。A 和 B 分别执行，合计 96 次。C 和 D 使用同一组 48 条独立模型审查，不重复计数。待复核暂停自动通过，计入拦截。D 中有 10 条正确拦截和 5 条误阻进入复核队列。没有收集实际人工处理用时。

A 和 B 的实测中位时间分别为 716 和 722 毫秒。主实验的模型进程中位时间为 121.4 秒，含启动、等待及重连，不能当作纯推理耗时。另一次完整的 Windows 重建也核对了全部 48 对记录，见 [复验明细](evidence/windows-reproduction.json)。扩展输入的反例分析见 [边界测试](evidence/summary/boundaries.json)。

## 一键离线验收

从 ZIP 解压到可写目录或克隆本仓库。在仓库根目录执行以下命令。Python 固定为 3.11.7，依赖标准库和 PATH 中可用的 Git，Windows 可双击 `run_ci.cmd`。离线模式无需安装模型客户端或提供密钥。

```shell
python -B -X utf8 -m study.local_ci
```

程序执行 34 项单元及集成测试，从原始记录重算四组决策，校验模型输入与完成事件，复测两类异常输入及公开历史，重建三个典型提交。日志在 `runtime/ci-*/local-ci.json`。每次重新执行请使用新输出路径。

|预期|案例及目标提交前缀|命令|
|---|---|---|
|通过|R42 · 45136e3d77f0|`python -B -m study.reproduce --reviews evidence/live/main --out runtime/pass01 --subset R42`|
|阻断|R38 · 19818c30ff21|`python -B -m study.reproduce --reviews evidence/live/main --out runtime/block01 --subset R38`|
|待复核|R24 · 2269f8864cb0|`python -B -m study.reproduce --reviews evidence/live/main --out runtime/review01 --subset R24`|

在输出目录的案例子目录中查看 `decision.json`、`run.json`、`contract.json` 和 `change.diff`。复现命令的成功表示复跑符合预期，案例本身仍可以被阻断。手动调用 `gate.check` 时，通过、阻断、待复核的退出码依次是 0、1、2。

```shell
python -B -m study.reproduce --reviews evidence/live/main --out runtime/all01
python -B -m study.verify --out runtime/recomputed
python -B -m study.analysis
python -B -m study.audit
python -B -m study.boundaries
python -B -m study.site
```

第一条重建 48 对提交，第二条从封存结果重算表格，后四条分别复算配对变化、核查模型日志、验证扩展输入、重新生成离线页面。首次启动托管 CI 的[运行记录](https://github.com/Starry-Curry/HCI_PJ/actions/runs/51254821394)对应 A/B 复验。整合模型记录的[第二次托管复验](https://github.com/Starry-Curry/HCI_PJ/actions/runs/51260864597)已通过。[增加公开历史与复评后的托管复验](https://github.com/Starry-Curry/HCI_PJ/actions/runs/51286907117)也已通过。运行索引保存在 [evidence/hosted](evidence/hosted)。

## 证据索引

|位置|内容与核查方法|
|---|---|
|subject/|保留原脚本、任务一的便携生产器和需求契约。实验生成最小二进制 GLB，场景与截图仅用于存在性检查。未以此声称执行了 Blender。|
|study/cases.bundle、study/manifest.csv|样例仓库有 49 个提交，基线 cce872b3197a 上有 48 个独立变更。可执行 `git clone --bare study/cases.bundle runtime/cases.git` 后用 Git 查看具体提交。样例仓库与外层工程仓库分别编号。|
|evidence/baseline/|原打包器、两个源运行标识、四次预检和实际文件摘要。另持有原 Lab2 时可按脚本参数复现。未公开原作业资产及个人文件。|
|evidence/paired/、evidence/freeze.json|初版规则在开发集的 32 条校准记录，以及 1.1 版规则、输入、审查规范和代码的冻结摘要。|
|evidence/frozen/R*/|每个提交的差异、输入证据、A/B 原始命令和退出码、独立行为断言。2,493 条断言不增加变更样本量。|
|evidence/live/|两个模型配置的试跑、单独审查、重复与补充实验。保留每项的输入、完成消息、用量和绑定值。|
|evidence/summary/|四组统计、逐项数据、转移表、输入边界反例。|
|evidence/session/、evidence/model-attempt/|旧版开发会话中的非盲记录，以及一次未完成推理的初始化失败。两者均排除在主实验统计之外。|
|review/、gate/|审查规范、结构化输出、确定性规则、状态合并、PR 取证与可选状态回写。|
|team/、docs/|组员任务页、独立复核表、交付清单、操作说明、实验协议和版本。|

## 新增验证与真实组员任务

原 48 个受控提交属于自动化工程实验。下列数据集独立计数，不能直接相加作为样本量。

|验证|输入与结果|复验命令|
|---|---|---|
|公开历史|PyPA wheel 中 6 个真实修复及各自父提交。每个版本测普通输入及缺陷输入，合计 24 次。普通输入均通过，边界输入通过数从 0/6 变为 6/6。| `python -B -m study.history` |
|匿名版本选择|同样 6 对差异打乱左右顺序。GPT-6.3 Astra 在 6 对中都选中通过边界测试的一侧。| `python -B -m study.history_judge` |
|对原有模型意见的评审|Astra 分 12 批复评 48 条意见，支持原判断依据 43 条。对照预设行为标签，结论一致 46 条。R34、R41 揭示了文字契约与执行标准的差异。| `python -B -m study.judge` |
|新一轮确认实验|独立的 12 个新增提交，8 个开发样例和 4 个留出样例。先由组员交叉复核，之后再运行 A/B。当前只核对提交与分配。| `python -B -m study.confirm` |

有关原始提交、许可与限制，请看 [公开历史复验](docs/公开历史与机器复评.md)。[模型复评明细](evidence/judge/opinions.csv) 给出具体行号、依据和检查建议。审查工作台可筛选两次模型意见不同的案例。所有 Astra 记录都属于机器结果，不用于填充成员记录或替代人工批准。

### 每位成员要做的事

只分发 [组员任务页](team/组员任务.html)，在浏览器本地打开，选甲乙丙丁中的本人编号。每人六题，每题由两人独立提交判断和理由。体验任务另有入口，每人可选做八题。全部完成后请导出并仅提交本人最新的 JSON。操作与数据口径见 [组员说明](team/使用说明.md)。个人数据不公开。

将真实记录放到 `team/private/v3/` 后，双击 `team/开始确认实验.cmd` 或执行以下命令。

```shell
python -B -X utf8 -m study.confirm --records team/private/v3
```

原版 `team/独立复核.html` 和 `run_after_review.cmd` 仅供复核原始 48 个案例，各自对应旧版数据格式。新一轮不必先完成旧表。参与者任务不覆盖原有工程实验，也不能补签此前的 48 个标签。目前没有个人实测用时、审批或合并记录。
