# AI Coding Starter — 多 AI 协作研发模板

一套沉淀自真实多端工程实践的 **AI 并发研发与治理模板**。核心目标是解决 AI 写代码最常见的四个失控问题：

1. **越写越偏** → 用 `SSOT > PRD > 技术基线 > 契约` 权威层级锁死产品与技术边界。
2. **上下文失忆** → 用仓库文件（`WORK_STATE.md`、`ISSUE_CATALOG.csv`、裁决补充）作为唯一长期记忆，不靠长对话硬撑。
3. **并发互踩** → 用 `Git Worktree` 物理隔离 + `.ai/OWNERSHIP.md` 独占编辑权 + 契约先行（CCR）支撑并行。
4. **虚假完成** → 用 CI 门禁 + 架构脚本 + `planning/progress/` 真实证据留痕，严禁拿 Mock 冒充真实联调。

## 快速建立独立项目

Starter 2.0 支持通过一条命令从当前已提交的模板新建项目，带入 W0 草案、按端型选择的 UI 计划和可离线打开的研发全景。原有手动方式继续保留。

```powershell
./scripts/New-AIProject.ps1 -Target ../inventory -Name '仓储盘点' -Mode full -Platform mobile,admin-web,backend
```

使用 Python 3.10+、Git 2.37+。进入新目录后，运行 `python scripts/canvas_panel.py` 打开自动刷新的本机全景。首次运行不提交、不配置远端。详见[初始化、三视角与验收](docs/08-engineering/PROJECT-BOOTSTRAP.md)。

使用个人 Codex Skills 时，可以说“用 $ai-project-bootstrap 建一个盘点项目，员工用手机，主管用后台，先做 W0”。命令行可独立运行。移动端、企业桌面与纯服务按[业务路径分配工作流](docs/05-ui-design/README.md)。

### 选择研发全景

省略参数时沿用经典版（`classic`）。桌面驾驶舱（`cockpit`）适合在大屏同时查看任务、分支、交付差异与设计稿。这个选项只决定研发工具界面。业务端型仍由 `-Platform` 指定，手机项目也可以使用桌面驾驶舱。

```powershell
./scripts/New-AIProject.ps1 -Target ../inventory-desk -Name '仓储盘点' -Mode full -Platform desktop,backend -CanvasTemplate cockpit
```

Python 入口对应 `--canvas-template cockpit`。选择驾驶舱时同时保留经典模板。Windows 下双击新项目的 `scripts/启动研发全景控制台.bat` 可开启本机自动同步。查看[驾驶舱与经典版切换说明](docs/08-engineering/PROJECT-BOOTSTRAP.md#cockpit)。

## 两种使用档位

| 档位 | 适用场景 | 需要启用 |
|---|---|---|
| **轻量版（Lite）** | 个人项目 / MVP / 单端或简单前后端 | `AGENTS.md` + `WORK_STATE.md` + `docs/00-ssot/` + `CCR` + `ci.yml` |
| **完整版（Full）** | 多端复杂业务 / 长周期 / 多 Agent 并行 | 全部目录（含 `.ai/roles/`、`OWNERSHIP.md`、Wave 协议、Worktree 脚本、证据留痕） |

## 手动使用本模板

1. 先核对目标版本含 `scripts/canvas/VERSION`。GitHub 的 **Use this template** 默认使用默认分支。若所需版本尚在功能分支，请检出对应分支按上文初始化，或使用该提交的干净导出包。不要复制本地 .git、origin 和历史快照。
2. 打开 [START-NEW-PROJECT.md](START-NEW-PROJECT.md)，按 **15 分钟填空清单**替换占位符。
3. 将 [FIRST-PROMPT.md](FIRST-PROMPT.md) 发给主控 AI，完成 `W0` 基线校验与首批候选规划。进入 W1 后按协议另行取得开工授权。

## 核心文件导览

- [START-NEW-PROJECT.md](START-NEW-PROJECT.md)：新项目 15 分钟启动填空清单
- [AGENTS.md](AGENTS.md)：所有 AI 执行前必读的项目红线与技术基线
- [WORK_STATE.md](WORK_STATE.md)：一页纸项目当前真相源（唯一进度入口）
- [WORK_EXECUTION_PROTOCOL.md](WORK_EXECUTION_PROTOCOL.md)：宏观波次（Wave）与微观切片/任务协议
- [HUMAN-CTO-GUIDE.md](HUMAN-CTO-GUIDE.md)：人类决策者操作手册与 AI 沟通规范
- [planning/AI_TEAM_OPERATING_MODEL.md](planning/AI_TEAM_OPERATING_MODEL.md)：多角色协作与并行运行模型
