# 研发全景 2.0 桌面驾驶舱验收

本地基线 `4291cbf`。桌面版与切换说明见 `8d8fccb`。新增 `cockpit` 选项，原有 `classic` 仍是默认选项。验证在隔离的空仓库、示例仓库与临时工作树完成。

## 执行结果

| 命令 | 结果 |
|---|---|
| `python -I -B -X utf8 scripts/test_bootstrap.py` | 10 项通过，包含 Git 快照、解压目录、缺件拒绝和两版选择 |
| `python -I -B -X utf8 scripts/canvas/test_cockpit.py` | 6 项通过，覆盖空数据、按列核对、工作树、缓存、模板回退和本机页面策略 |
| `python -I -B -X utf8 scripts/canvas/test_server.py` | 4 项通过 |
| `python -I -B -X utf8 scripts/canvas/test_vcs.py` | 4 项通过 |
| `python -I -B -X utf8 scripts/test_canvas_startup.py` | 1 项 Windows 集成测试通过。两个同名项目使用两种模板，独立端口，重复启动复用，逐项撤销和停止 |
| `node scripts/canvas/test_share.cjs` | 只读摘要字段白名单和网段范围通过，未监听 |
| `python -I -B -X utf8 scripts/canvas/verify_browser.py` | 经典版 11 个视图、筛选、文件链接、导出和延迟刷新通过 |
| `python -I -B -X utf8 scripts/verify_starter.py` | PowerShell 按提交初始化、W0、双 UI 路线与本地新分支发现通过 |
| `python -I -B -X utf8 scripts/canvas/verify_cockpit.py` | Edge 无头实测通过。覆盖 W0、三视角、搜索、页面导航、本机图片展示、监听刷新、筛选保留和两次切换 |
| `git diff --exit-code 4291cbf -- scripts/canvas/dashboard.html` | 经典页面原文件相同 |
| `git diff --check 4291cbf HEAD` | 通过 |

## 桌面示例与回退

使用 `./scripts/New-AIProject.ps1 -Name '云仓盘点示例' -Target <全新目录> -Mode Full -Platform desktop,backend -CanvasTemplate cockpit` 建立空项目。仅在独立示例仓库中填入 20 项虚构任务、3 份示意设计稿与 24 条本地示例提交。未连接远端。1280、1440 和 1536 像素宽度下首页无水平溢出。日报周报文本下载、文件地图筛选、搜索任务及缩略图解码通过。

- [桌面首页](home.png) 的当前研发、集成分支和发布分支分别完成 15、12 和 6 项，三视角 33 项台账核对一致。
- [UI 设计中心](design.png) 中的示例图按项目路线索引，截图与示例资料均不会进入初始化后的任务台账。
- 停止监听，把 `.ai/project-config.json` 中的 `canvas.template` 改成 `classic`，运行 `python scripts/canvas_panel.py build` 并重新打开页面。相同步骤切回 `cockpit`。回归脚本验证了两次切换。

## 验证边界

Git、浏览器和本机回环监听为实际运行。自启测试将登录快捷方式重定向到临时目录，未修改真实登录项，未重启或注销。未开启跨设备分享、读取真实 GitHub 元数据、触发远端 CI 或推送。示例任务、提交、原型和证据仅用于展示。项目验收以业务项目的原始证据为准。
