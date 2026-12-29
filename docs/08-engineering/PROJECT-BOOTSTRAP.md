# 从空目录到可跟踪的研发项目

## 1. 在可信 Starter 中执行一次

需要 Python 3.10+ 与支持 `--since-as-filter` 的 Git 2.37+。本地全景仅用标准库。提供两个等价入口，按需选一条。示例使用全新同级目录。

```powershell
./scripts/New-AIProject.ps1 -Target ../inventory -Name '仓储盘点' -Mode full -Platform mobile,admin-web,backend -Goal '员工盘点，主管复核'
```

```powershell
python -I -B -X utf8 scripts/bootstrap.py --target ../inventory --name '仓储盘点' --mode full --platform mobile admin-web backend --goal '员工盘点，主管复核'
```

- 个人 MVP 可用 `--mode lite --platform mobile`。多人、多端和并行开发可用 full。纯 API 选 backend。桌面工作台选 desktop。通用站点选 web。目标路径必须在模板和已有 Git 仓库之外，且尚不存在。
- 可选 `--owner`、`--backend`、`--frontend`、`--storage`。未指定的决定留在 W0 核对。移动端选 `--brand-ip` 和 `--motion` 追加品牌角色与动效。选 `--no-canvas` 会跳过首次构建并将 canvas.enabled 设为 false。完整模板仍会带入版本化脚本。要恢复全景，先启用该开关，再运行第三节的 build 命令。参数不放凭据或业务秘密。
- Git 模板取当前 HEAD 中允许的文件，工作树中的临时改动不会被带入。下载版仅使用可信干净的完整解压目录。先在同级临时目录初始化本地 main，生成成功后再交付。不会自动提交、绑定 origin、推送、启动监听、开通共享或改写来源仓库。
- `.ai/project-config.json` 记录模板提交、端型、设计步骤和工具开关。生产脚本和 VERSION 随新项目固定，存量项目无自动升级。SSOT、已批准裁决和技术基线仍是规则依据。

## 2. 在新项目中完成 W0

读 AGENTS.md、WORK_STATE.md 和 FIRST-PROMPT.md。按业务修改待核对草案、边界、角色、审核人和项目级检查命令。全景自检会提示 W0 阶段 AGENTS.md、SSOT 和技术基线中的占位符，业务内容仍由主控审核。只有治理框架时，不能把 CI 配置的存在当作业务测试已通过。项目仍处于 W0，形成首批候选切片与人工待决项。开工、合并和发布依项目授权分别处理。

任务卡用 planning/issues/<ID>.md。台账的 notes 可填 `issues/<ID>.md`，source 与 pr_or_evidence 可填仓库相对路径。可选列 feature_id 用于功能归组。候选 CSV 放在 planning/progress/<日期>/<专题>/ISSUE_CATALOG.csv，按编号去重且独立计数。正式任务与工作状态由主控维护。设计交接参见[场景关联](../06-prototype/README.md)。

## 3. 打开全景

默认启用时，初始 HTML 和 Markdown 在 docs/diagram/ 下，均是本机资料，已加入忽略规则。双击“研发全景.html”打开离线快照。持续更新需在新项目根目录使用控制台打印出的本机地址。

| 意图 | 命令 |
|---|---|
| 前台监听并打开页面 | `python scripts/canvas_panel.py` |
| 不自动打开浏览器 | `python scripts/canvas_panel.py watch --no-open` |
| 仅生成静态快照 | `python scripts/canvas_panel.py build` |
| 在另一终端查询或停止 | `python scripts/canvas_panel.py status` 或 `python scripts/canvas_panel.py stop` |

每个工作树只允许一个发布进程。默认使用 127.0.0.1 随机端口，Ctrl+C 也可停止。编辑项目配置后重新启动。默认不注册开机任务。

## 4. 阅读与核对

| 视图 | 主要用法 |
|---|---|
| 01 总览、02 自检 | 查看台账、提交、未决事项、缺失引用和外部依赖。状态异常先查 status 的 checked、generated、error 和 remoteError |
| 03 分支交付 | 当前研发取启动工作区的文件、未提交台账和状态。分支动态另列全仓库本地分支和 Worktree，其他工作树不覆盖主控台账 |
| 04 Wave、05 功能、06 验收 | 按批次、负责人、状态和 feature_id 找任务，打开对应资料。报告分类只是检索线索 |
| 07 版本、08 文件 | 核对各自提交和可达标签，查看文档、任务和设计文件的直接引用。动态依赖需另行检查 |
| 09 日周报、10 裁决 | 近 30 个北京时间自然日。提交数含合并，文件按非合并提交的路径去重，增删行按源码后缀统计。DONE 为日末存量。授权以原始文件为准 |
| 11 UI 设计中心 | 按终端查阅设计阶段、任务、组件与证据。只为当前工作区的收录文件提供本地链接 |

例如新建 feat/Wave30-orders 后，未检出也能在 03 查到。已检出、文件有变更、独有提交、开放 PR 各自取证。领先数相对本地集成分支，“已包含”指提交已可达，同一基线也可能显示。不会据此标记 DONE。默认本地每轮完成后约 5 秒再查，浏览器前台每 4 秒探测。输入或弹窗期间暂缓换版。台账格式异常保留上次成功结果。

## 5. 可选连接

默认只读取本地分支。首次基线提交和创建集成分支后才能比较本地提交。分支名在 development.integrationBranch、releaseBranch 指定。空仓库不自动创建开发分支。

- 获得远端读取授权后，将 canvas.fetchRemote 设为 true。须先配置不含凭据的 origin 并确保两个分支存在。只抓取到本工作树 Git 目录下的 starter-canvas 独立裸镜像，约 120 秒一轮。读取失败保留可用缓存，首次无缓存显示未知。镜像会占用额外磁盘空间。
- 另启 canvas.githubMetadata 需要已授权的 GitHub CLI。查面向集成分支的开放 PR、匹配分支与 SHA 的 push 事件中名称为 CI 的工作流及已发布 Release。各取最多 100 条。分支合入、CI、标签、发布、设备验收分别核对。
- 如需本机以外的只读摘要，先核对可信 IPv4 网卡和可公开范围，启用 canvas.lanSharing，安装 Node.js 后传入 `--lan <本机私网IPv4>`。同一端口由独立进程只提供五类状态计数和时间，范围限制在实际网段与 /24 的交集。网段内免密，关闭本机控制台时停止。不提供源文件、管理入口、任务名称或原始 HTML。
- 回退时先停止当前项目的监听，关闭相关开关。升级前保留原脚本和 VERSION，在隔离副本验证后整套切换。不要向在研项目批量覆盖文件。
