# HCI_PJ · 面向三维资产交付的代码审查与验证

人机交互 Final Project 4，自研软件路线。仓库目标为 https://github.com/Starry-Curry/HCI_PJ 。本提交作为冻结的 A / B 实验快照。托管 CI 会在全新环境重建 48 个变更。查看 [Actions](https://github.com/Starry-Curry/HCI_PJ/actions) 核对对应提交的实际状态。

## 先看结果

- 打开 `report/审查工作台.html`，无需安装依赖。用 R38 查看验证后改写，用 R42 查看正确归一化，用 R24 查看硬规则的边界。选择“规则漏放”可定位 10 个残余问题。
- 打开 `report/项目报告.pdf`。可编辑稿与说明在同目录。结构化结果在 `evidence/summary/pairs.csv` 和 `metrics.json`。
- 独立标注前仅分发 `team/独立复核.html`。该表不显示判定答案。甲乙负责开发集、丙丁负责留出集，各自独立导出。实际反馈不随源码公开。
- 受控代码变更共 48 个。A 为原打包，B 为原流程加检查。96 次实跑，双方目标提交及输入证据逐对一致。C、D 只回放本次会话内已见代码的审查记录，不能用于独立模型效果推断。独立模型实验另行归档。此快照不包含组员交叉标注或交互测试数据。

## 安装与复验

本地测试使用 Windows、Python 3.11.7、Git 2.49.0.windows.1。运行核心、读报告和重算无需安装 Python 第三方库。Linux 需可执行的 Git 和 Python 3.11。终端进入解压后的仓库根目录。使用独立的输出目录以防覆盖旧实验。

```shell
python -B -m unittest discover -s tests -v
python -B -m study.verify
python -B -m study.local_ci
```

第三条是完整离线验收命令。它会执行 18 个测试、复算 48 对记录、重新运行 R42、R38 和 R24 并校对原判定，日志在 `runtime/ci-*/local-ci.json`。本地复验不需要登录 GitHub 或访问模型。如果从不包含 .git 的 ZIP 解压，复验程序使用随包记录的源码标识。需要完整宿主 Git 历史时，使用另附的 HCI_PJ.bundle。

```shell
python -B -m study.run --out runtime/pass01 --subset R42
python -B -m study.verify --pair runtime/pass01/R42
python -B -m study.run --out runtime/block01 --subset R38
python -B -m study.verify --pair runtime/block01/R38
python -B -m study.run --out runtime/all01
python -B -m study.verify --out runtime/recalculated
python -B -m study.site
```

`study.verify --out` 从封存数据重算，`--pair` 对新运行逐对核查。R42 在规则路径上通过，R38 触发 FILE 阻断。无可核验的模型审查时，发布工具不会凭借规则通过直接放行。新运行时间可变。原始输出含测试命令、退出码、规则版本、耗时和归档摘要。

## 证据目录

| 路径 | 内容 |
|---|---|
| subject/ | 原 Lab2 打包脚本、最小可运行生产器和需求契约。脚本按原字节固定，夹具只模拟第二项文件存在性 |
| study/cases.bundle | 独立 Git 对象，main 为基线，R01 至 R48 是同一父提交上的 48 个变更，可用 git clone --bare study/cases.bundle runtime/cases.git |
| study/manifest.csv | 完整提交号、来源类别、开发与留出分组、契约预期标签 |
| evidence/baseline/ | 本地原件预检数据与脚本。若另有原 Lab2，在本目录以外的临时副本执行 check_baseline.py --lab2 原目录。重跑会生成新 JSON |
| evidence/paired/ | 初版规则在 32 个开发样例上的校准数据 |
| evidence/freeze.json | 规则冻结时间与输入摘要。CSV 摘要按原始 CRLF 还原后比较 |
| evidence/frozen/R*/ | change.diff、evidence.json、run.json、contract.json 分别保存代码差异、输入证据、两组日志与单独的行为核对 |
| evidence/session/R*/ | 本次会话生成的 48 条非盲审阅意见。每条含文件行、风险、依据、复验动作和绑定值 |
| evidence/model-attempt/ | GPT-6.2 Sol high 的一次失败尝试，保留输入、错误摘要和状态。无成功回答 |
| evidence/local-ci.json | 本地 Git 干净克隆复验记录。托管 Actions 尚待运行 |
| review/ | 审查规则、输出 Schema、工作台模板 |
| .github/workflows/ | 推送、PR 和手动触发的 GitHub Actions 定义 |
| docs/ | 模型实验协议、使用边界与提交清单 |

## 模型和团队操作

详见 [实验与提交说明](docs/实验与提交说明.md)。每次外部实验显式指定参数。严禁把匿名样例判定文件、留出标注和参考实现送给审查模型，或把会话回放伪装成独立模型执行。

```shell
python -B -m study.participants --collect team/private
```

以上命令仅在收到成员分别导出的 JSON 并将其放入 team/private 后执行。合并结果会区分缺失、分歧和一致。需要人工裁决的项目单独记录。新的交叉标注不追认为原实验前的人工标注，完成正式预标注后应用独立实验编号重新运行。
