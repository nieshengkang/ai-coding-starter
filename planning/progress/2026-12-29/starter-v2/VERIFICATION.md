# Starter 2.0 · 变更和验收

2026-12-29，Windows x64，Python 3.13.14、Git 2.54、PowerShell 7.7、Node.js 22.23.2、Edge。功能提交基于 `1d4a069`，全链路回归使用 `8c22a19`。下列数据来自一次性构造的仓储盘点样例。样例业务、任务和原型均为模拟数据。

## 范围和影响

- 将本地全景引擎、分支视角与设计中心固定到 scripts/canvas/VERSION。项目默认单次构建，不开启远端、登录自启或局域网分享。
- 新增设计角色、任务卡、按端型规划和项目初始化。自动化入口只向独立新目录写入，经初次构建再整体交付。W0 始终保留待审内容。现有人工初始化流程保留。
- 新项目工具配置为 .ai/project-config.json，交付关联表为 planning/UI_ROUTES.csv。原任务台账表头不变，支持可选 feature_id。无业务 API、数据库、事件、保护基线、审批流程或既有 CI 改动。
- 多工作区只汇总本地 Git 活动。当前研发保留启动目录台账，已检出、领先、PR 或提交可达均不会自动更新为 DONE。默认本地分支与显式授权的远端快照分别标识。

## 本机复测

在模板根目录运行。浏览器测试另需 Python Playwright 和 Edge，非 Windows 环境使用其 Chromium。最后一条检查需要 pwsh 及包含模板文件的 Git 提交。

| 复测命令 | 本次结果 |
|---|---|
| `python -I -B -X utf8 scripts/canvas/test_vcs.py -v` | 4/4 通过。空仓、同 SHA 分支、第二个工作区连续保存、变更量、台账断档、本地镜像和模拟 GitHub 响应 |
| `python -I -B -X utf8 scripts/canvas/test_server.py -v` | 4/4 通过。三视角、W0 缺口、正式与候选去重、台账损坏恢复、输出边界、断开远端与控制台启停 |
| `python -I -B -X utf8 scripts/test_bootstrap.py -v` | 7/7 通过。Lite / Full、业务草案、UI 选择、目标冲突拒绝、无历史数据、失败不发布和实际离线生成 |
| `node scripts/canvas/test_share.cjs` | 通过。只测试投影字段与地址范围，未开启网络分享 |
| `python -I -B -X utf8 scripts/canvas/verify_browser.py` | Edge 通过。11 个专题、1440 与 360 像素宽度、无提交空态、链接、筛选、弹窗、周报和模拟换版 |
| `python -I -B -X utf8 scripts/verify_starter.py --captures planning/progress/2026-12-29/starter-v2/screenshots` | Edge 通过。PowerShell 从真实模板提交初始化，确认空 main、无远端、两端设计流程、4 条 W0 提示。随后仅在隔离项目提交测试样例，实际打开本机原型，新增未检出分支后自动刷新并保留当前专题 |

共 15 项 Python 单元与集成测试，另有两套浏览器检查和一项 Node.js 检查。最初发现 Windows 测试子进程继承不完整的 Git 配置环境，隔离测试注入后全量通过。GitHub Actions 的既有 governance-check 文件存在性与冲突检查在本机复核通过，`git diff --check develop...HEAD` 通过。

[分支动态样例](screenshots/branches.png) · [UI 设计中心样例](screenshots/ui.png)

## 边界、风险与回退

本机真实执行 Git、PowerShell、浏览器和回环 HTTP。独立镜像使用临时裸仓库，GitHub PR、CI 和 Release 解析采用模拟响应。未执行项目全景的真实 GitHub 远端联调、跨设备连接、业务端真机验证或托管 CI。分支推送不会触发既有的 main / develop push 作业。提交样例不会证明产品获得批准或发布。

个人 Skills 在开发机独立维护。模板的初始化脚本与引擎无需访问个人目录。项目内 HTML 含本机资料，保持忽略，免密分享只投影限定的统计数字。可选分享只适用于已核准的可信私网。

回退时停止测试项目控制台，关闭选配连接。未合并时保留基线分支即可。若已合入，通过单独的回退 PR 撤销本次系列变更。已生成的新项目固定各自版本，按需单独回退全景文件，不覆盖业务文件和台账。
