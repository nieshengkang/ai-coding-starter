"""Create a W0 project from a trusted Starter commit or a clean release archive."""
from __future__ import annotations

import argparse
import csv
from datetime import date
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile


BASE = frozenset("""
.ai/OWNERSHIP.md .ai/roles/backend.md .ai/roles/frontend.md .ai/roles/qa.md
.ai/templates/ccr-template.md .ai/templates/reviewer-prompt.md
.ai/templates/task-start-prompt.md .ai/templates/task-template.md
.github/CODEOWNERS .github/PULL_REQUEST_TEMPLATE.md .github/workflows/ci.yml
.github/ISSUE_TEMPLATE/contract-change-request.yml
.github/ISSUE_TEMPLATE/engineering-task.yml .github/ISSUE_TEMPLATE/qa-task.yml
.gitignore AGENTS.md FIRST-PROMPT.md HUMAN-CTO-GUIDE.md WORK_EXECUTION_PROTOCOL.md WORK_STATE.md
docs/README.md docs/00-ssot/01-SSOT-TEMPLATE.md docs/01-prd/README.md
docs/02-architecture/01-TECH-BASELINE-TEMPLATE.md docs/03-database/README.md
docs/04-api/README.md docs/07-testing/README.md docs/08-engineering/README.md
docs/09-deployment/README.md planning/AI_TEAM_OPERATING_MODEL.md
planning/BLOCKED_QUEUE.md planning/DAILY_STATUS_PROMPT.md planning/ISSUE_CATALOG.csv
planning/OPEN_DECISIONS.md planning/ccr/.gitkeep planning/history/.gitkeep
planning/issues/.gitkeep planning/progress/README.md
scripts/List-Worktrees.ps1 scripts/New-TaskWorktree.ps1 scripts/Remove-TaskWorktree.ps1
""".split())
SUPPORT = frozenset("""
.ai/roles/designer.md .ai/templates/ui-task-template.md
docs/05-ui-design/README.md docs/06-prototype/README.md
docs/08-engineering/PROJECT-BOOTSTRAP.md
""".split())
CANVAS = {"scripts/canvas_panel.py"} | {
    "scripts/canvas/" + name
    for name in ("VERSION", "dashboard.html", "data.py", "server.py", "vcs.py", "share.cjs")
}
COCKPIT = frozenset({
    "scripts/canvas/cockpit.html", "scripts/canvas/cockpit.py",
    "scripts/Manage-CanvasSync.ps1", "scripts/启动研发全景控制台.bat",
})
PLATFORMS = ("mobile", "desktop", "admin-web", "web", "backend")
ENV = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
ENV.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_NO_LAZY_FETCH="1",
           GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="")


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(
        ["git", "--no-optional-locks", "--no-replace-objects", *args], cwd=root, env=ENV, timeout=45
    )


def load_template(root: Path, no_canvas: bool, canvas_template: str = "classic") -> tuple[dict[str, bytes], str]:
    """Use a fixed manifest. Never copy working-tree files on top of a Git snapshot."""
    allowed = BASE | SUPPORT | CANVAS
    if canvas_template == "cockpit":
        if no_canvas:
            raise ValueError("--canvas-template cockpit 不能与 --no-canvas 同时使用")
        allowed |= COCKPIT
    elif canvas_template != "classic":
        raise ValueError(f"未知全景模板 {canvas_template}")
    files = {}
    if (root / ".git").exists():
        revision = git(root, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
        paths = set(git(root, "ls-tree", "-r", "-z", "--name-only", revision)
                    .decode("utf-8", "replace").split("\0"))
        selected = sorted(paths & allowed)
        if not selected:
            raise ValueError("模板提交缺少治理文件")
        archive = git(root, "archive", "--format=tar", revision, "--", *selected)
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
            for item in bundle:
                if item.name in allowed:
                    if not item.isfile():
                        raise ValueError(f"模板拒绝链接或特殊文件 {item.name}")
                    files[item.name] = bundle.extractfile(item).read()
    else:
        revision = "archive"
        for name in allowed:
            path = root / name
            if path.resolve() != path or path.is_symlink():
                raise ValueError(f"模板拒绝链接 {name}")
            if path.is_file():
                files[name] = path.read_bytes()
    missing = BASE - files.keys()
    if missing:
        raise ValueError(f"模板缺少必要文件 {', '.join(sorted(missing))}")
    state = files["WORK_STATE.md"]
    if (b"{{PROJECT_NAME}}" not in state or b"{{PROJECT_NAME}}" not in files["AGENTS.md"]
            or b"W0_BOOTSTRAP_VALIDATION" not in state or b"AWAITING_BOOTSTRAP_VALIDATION" not in state):
        raise ValueError("请使用原始 Starter 模板，禁止把已初始化的项目当作模板")
    if len(files["planning/ISSUE_CATALOG.csv"].strip().splitlines()) != 1:
        raise ValueError("模板已有任务记录，请使用空白 Starter")
    for name in ("planning/BLOCKED_QUEUE.md", "planning/OPEN_DECISIONS.md"):
        rows = [line for line in files[name].decode("utf-8-sig").splitlines() if line.lstrip().startswith("|")]
        if any(row.split("|")[1].strip() not in ("", "（暂无）") for row in rows[2:]):
            raise ValueError(f"模板已有治理记录 {name}，请使用空白 Starter")
    if not CANVAS.issubset(files):
        if not no_canvas:
            raise ValueError("模板缺少完整研发全景，请换用新版模板或显式使用 --no-canvas")
        for name in CANVAS:
            files.pop(name, None)
    if canvas_template == "cockpit":
        missing = sorted(name for name in COCKPIT if not files.get(name, b"").strip())
        if missing:
            raise ValueError(f"模板缺少 cockpit 文件 {', '.join(missing)}，请换用完整模板或选择 classic")
    return files, revision


def configuration(args, revision):
    design = {}
    for platform in args.platform:
        if platform == "mobile":
            steps = ["01", "03", "05", "06"]
            if args.brand_ip:
                steps.extend(["02", "04"])
            if args.motion:
                steps.append("07")
            design[platform] = {"skill": "app-ui-flow", "steps": sorted(steps)}
        elif platform in ("desktop", "admin-web"):
            design[platform] = {"skill": "b2b-desktop-ui-flow", "steps": [f"D{i:02}" for i in range(1, 9)]}
        elif platform == "web":
            design[platform] = {"skill": "", "steps": []}
    return {
        "name": args.name, "mode": args.mode, "platforms": args.platform,
        "templateRevision": revision, "design": design,
        "architecture": {key: getattr(args, key) for key in ("backend", "frontend", "storage")},
        "development": {"integrationBranch": "develop", "releaseBranch": "main"},
        "canvas": {
            "enabled": not args.no_canvas, "template": args.canvas_template,
            "localIntervalSeconds": 5, "remoteIntervalSeconds": 120,
            "fetchRemote": False, "githubMetadata": False, "lanSharing": False,
        },
    }


def materialize(folder: Path, files: dict[str, bytes], config: dict, args):
    def write(path: str, text: str):
        file = folder / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8", newline="\n")

    subs = {
        "PROJECT_NAME": args.name, "YYYY-MM-DD": date.today().isoformat(),
        "一句话说明": args.goal, "BACKEND_STACK": args.backend,
        "FRONTEND_STACK": args.frontend, "STORAGE_STACK": args.storage,
        "语言 / 框架 / 运行时版本": args.backend, "框架 / 构建工具 / 语言": args.frontend,
        "数据库 / 缓存 / 队列 / 对象存储": args.storage,
    }
    drafts = {
        "docs/00-ssot/01-SSOT-TEMPLATE.md": "docs/00-ssot/01-SSOT-DRAFT.md",
        "docs/02-architecture/01-TECH-BASELINE-TEMPLATE.md": "docs/02-architecture/01-TECH-BASELINE-DRAFT.md",
    }
    for name, data in files.items():
        if name not in {"AGENTS.md", "FIRST-PROMPT.md", "WORK_STATE.md", ".ai/OWNERSHIP.md",
                        ".github/CODEOWNERS", *drafts}:
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            if name in COCKPIT and name.endswith((".ps1", ".bat")):
                # Git archives can store LF. Keep the original encoding and BOM.
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            (folder / name).write_bytes(data)
            continue
        body = data.decode("utf-8-sig").replace("\r\n", "\n")
        if name == "WORK_STATE.md":
            body = re.sub(r"(?m)^- \*\*MODE\*\*:.*$", f"- **MODE**: `{args.mode}`", body)
            body = re.sub(r"(?m)^- \*\*VERIFIED_BASELINE\*\*:.*$",
                          "- **VERIFIED_BASELINE**: 尚无基线提交，未执行 CI", body)
        if name in drafts:
            body = body.replace("模板", "草案（待核对）", 1)
        if name in {".ai/OWNERSHIP.md", ".github/CODEOWNERS"}:
            body = re.sub(r"@[A-Za-z0-9_/-]+", args.owner or "待指定", body)
            if name == ".github/CODEOWNERS" and not args.owner:
                body = "# 待指定审核人，同步更新 .ai/OWNERSHIP.md\n" + "".join(
                    f"# {line}\n" for line in body.splitlines() if line and not line.startswith("#")
                )
        body = re.sub(r"\{\{([^{}，]+)(?:，[^{}]+)?\}\}",
                      lambda match: subs.get(match[1]) or match[0], body)
        write(drafts.get(name, name), body)

    write(".ai/project-config.json", json.dumps(config, indent=2, ensure_ascii=False) + "\n")
    with (folder / "planning/UI_ROUTES.csv").open("w", encoding="utf-8", newline="") as stream:
        routes = csv.writer(stream, lineterminator="\n")
        routes.writerow("id,platform,flow,feature,task,stage,entry,code,evidence".split(","))
        for platform, flow in config["design"].items():
            routes.writerow([f"UI-{platform}", platform, flow["skill"], "", "", "待规划", "", "", ""])
            write(f"design-system/{platform}/.gitkeep", "")
    if len(config["design"]) > 1:
        write("design-system/shared/.gitkeep", "")
    write("docs/01-prd/01-PRD-DRAFT.md",
          f"# {args.name} · 需求草案\n\n目标为 {args.goal or '待确认'}。\n\n"
          f"涉及平台 {', '.join(args.platform)}。\n\n"
          "待核对目标角色、首条业务闭环、异常恢复、权限、验收条件与本期范围。\n")
    canvas_help = ""
    if not args.no_canvas:
        canvas_help = ("\n打开 [研发全景](docs/diagram/研发全景.html) 查看快照，"
                       "运行 `python scripts/canvas_panel.py` 开启本机监听。\n")
        if args.canvas_template == "cockpit":
            canvas_help += ("Windows 可双击 `scripts/启动研发全景控制台.bat`。"
                            "如需切换模板，将 `.ai/project-config.json` 的 `canvas.template` "
                            "设为 `classic`（经典版）或 `cockpit`（控制台），"
                            "运行 `python scripts/canvas_panel.py build` 重新生成快照。\n")
    write("README.md", f"# {args.name}\n\n{args.mode} · {', '.join(args.platform)}\n\n"
          "先读 [AGENTS](AGENTS.md) 与 [当前状态](WORK_STATE.md)，再按 [首次提示词](FIRST-PROMPT.md) 完成 W0 校验。\n\n"
          "1. 核对 [业务草案](docs/00-ssot/01-SSOT-DRAFT.md)、[需求草案](docs/01-prd/01-PRD-DRAFT.md)"
          "与 [技术草案](docs/02-architecture/01-TECH-BASELINE-DRAFT.md)。\n"
          "2. 明确审核人、所有权与实际 CI，确认 V1 边界和必测场景。\n"
          "3. 初始分支 main 暂无提交。经授权建立首个基线提交后再创建 develop。\n"
          + canvas_help)


def create(args):
    template = args.template.expanduser().resolve(strict=True)
    requested = args.target.expanduser()
    if os.path.lexists(requested):
        raise ValueError("目标已存在，请选择全新目录")
    target = requested.resolve()
    if target.is_relative_to(template) or any(os.path.lexists(p / ".git") for p in target.parents):
        raise ValueError("目标不能位于模板或已有 Git 项目内")
    files, revision = load_template(template, args.no_canvas, args.canvas_template)
    config = configuration(args, revision)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".bootstrap-", dir=target.parent) as tmp:
        folder = Path(tmp) / target.name
        folder.mkdir()
        materialize(folder, files, config, args)
        git(folder, "init", "--quiet", "--template=", "-b", "main")
        if not args.no_canvas:
            subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "scripts/canvas_panel.py", "build"],
                           cwd=folder, env=ENV, check=True, timeout=120)
            for suffix in ("html", "md"):
                output = folder / f"docs/diagram/研发全景.{suffix}"
                if not output.is_file() or not output.stat().st_size:
                    raise ValueError(f"全景生成结果缺失 {output.name}")
        if os.path.lexists(target):
            raise ValueError("初始化期间目标已存在，已停止")
        folder.rename(target)
    print(f"已创建 {target} · {args.mode} · W0 待校验 · 模板 {revision[:12]}")
    print("请核对 SSOT、PRD、技术基线、审核人、CI 和 UI 计划。未提交、未推送、未启动业务开发。")


def field(value):
    value = value.strip()
    if not value or any(c in value for c in ("\r", "\n", "\0", "`", "{{", "}}")):
        raise argparse.ArgumentTypeError("请输入不含换行、反引号和模板标记的有效文本")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--name", type=field, required=True)
    parser.add_argument("--mode", type=str.upper, choices=("LITE", "FULL"), required=True)
    parser.add_argument("--platform", action="extend", nargs="+", choices=PLATFORMS, required=True)
    for opt in ("goal", "backend", "frontend", "storage", "owner"):
        parser.add_argument("--" + opt, type=field)
    parser.add_argument("--brand-ip", action="store_true", help="Include mobile 02 and 04")
    parser.add_argument("--motion", action="store_true", help="Include mobile 07")
    parser.add_argument("--canvas-template", choices=("classic", "cockpit"), default="classic",
                        help="Choose the classic dashboard (default) or desktop cockpit")
    parser.add_argument("--no-canvas", action="store_true", help="Skip the first local build and disable canvas")
    args = parser.parse_args()
    args.platform = list(dict.fromkeys(args.platform))
    if (args.brand_ip or args.motion) and "mobile" not in args.platform:
        parser.error("--brand-ip and --motion require --platform mobile")
    if args.owner:
        if not re.fullmatch(r"@?[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", args.owner):
            parser.error("--owner requires a GitHub user name")
        args.owner = "@" + args.owner.removeprefix("@")
    try:
        create(args)
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
