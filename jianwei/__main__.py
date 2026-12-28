"""Project CLI. Run from the project root with python3 -m jianwei."""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from .editions import collection
from .settings import wizard
from .site import accept, brief, review, new, preview, render, today, verify


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(prog="python3 -m jianwei", description="见微 · 本地期刊")
    commands = parser.add_subparsers(dest="command", required=True)
    for command, info in [("tick","按日程检查并执行到期任务"), ("status","查看自动化状态"),
                          ("test-notify","发一条本机测试通知"), ("doctor","只检查本机自动写作环境")]:
        commands.add_parser(command,help=info)
    for command,info in [("produce","应用日更全流程，可能使用写作及试读额度"),
                         ("dispatch","核验当期并登记一次应用交付或待补推"),
                         ("app-resume","仅继续应用当天已保存的试读或验收"),
                         ("audit","查看本机每日执行档案")]:
        sub = commands.add_parser(command,help=info)
        if command=="audit":
            sub.add_argument("date",nargs="?")
    study = commands.add_parser("study",help="登记选材，载入完整示范及参考")
    study.add_argument("skill")
    study.add_argument("--candidate",action="append",required=True)
    study.add_argument("--reason",required=True)
    study.add_argument("--date")
    commands.add_parser("resume", help="仅恢复本机当天自动草稿，不再写作或通知，可能使用剩余独立试读额度")
    commands.add_parser("mobile", help="导出最新一期手机离线阅读页")
    commands.add_parser("updates", help="联网查询 GitHub 正式版，不自动安装")
    commands.add_parser("desktop", help="打开本机图形设置和阅读入口")
    commands.add_parser("brief", help="只读查看选题、读感、篇幅和近期写法")
    commands.add_parser("setup", help="引导式本机设置")
    preferences = commands.add_parser("preferences", help="打开一次性的本机阅读偏好设置页")
    preferences.add_argument("--no-open", action="store_true", help="只显示本机地址，不自动打开浏览器")
    upgrade = commands.add_parser("upgrade", help="核对新版 ZIP 和校验文件，默认只预览")
    upgrade.add_argument("archive", type=Path, help="官方 ZIP 文件的位置")
    upgrade.add_argument("--target", type=Path, help="旧版解压安装目录，默认当前项目")
    upgrade.add_argument("--restore", action="store_true", help="将位置参数视为升级备份目录，预览回退")
    upgrade.add_argument("--apply", action="store_true", help="备份程序文件后应用更新")
    commands.add_parser("date", help="按本机设置显示出刊日期")
    for name, label in (("check", "只读核对源码、验收记录、网页和首页"),
                        ("today", "只读检查配置时区今日入口"),
                        ("build", "从已验收源码构建离线站点"),
                        ("new", "创建新稿目录和期刊信息空表"),
                        ("critic", "按设置独立试读预览稿（开启时消耗模型额度）"),
                        ("review", "核对选题和试读记录"), ("preview", "隔离预览新稿"), ("accept", "检查并归档今天的新稿")):
        cmd = commands.add_parser(name, help=label)
        if name in ("new", "preview", "critic", "review", "accept"):
            cmd.add_argument("date", nargs="?", help="YYYY-MM-DD，默认配置时区今天")
    args = parser.parse_args()
    from . import automatic
    if args.command in ("produce","dispatch","app-resume"):
        from . import daily
        result = daily.dispatch(root) if args.command=="dispatch" else daily.produce(root,resume=args.command=="app-resume")
        print(json.dumps(result,ensure_ascii=False,indent=2))
        if result["status"]=="failed" or result.get("delivery") in ("uncertain","failed"):
            sys.exit(1)
        return
    if args.command=="study":
        from . import audit
        materials = audit.study(root,args.date or today(),args.skill,args.candidate,args.reason)
        for key,value in materials.items():
            print(key,value,sep="\n")
        return
    if args.command=="audit":
        from . import audit, site
        work = site.work_dir(root,args.date or today())
        data = audit.local_json(work/"execution.json")
        for e in data["events"]:
            print(e["at"],e["detail"])
        return print(work/"执行档案.html")
    if args.command == "resume":
        return automatic.resume(root)
    if args.command in ("desktop","mobile","updates"):
        from . import desktop
        if args.command=="desktop":
            return desktop.serve(root)
        return print(desktop.mobile(root) if args.command=="mobile" else desktop.updates(root))
    if args.command == "preferences":
        from .preferences import serve
        return serve(root, open_browser=not args.no_open)
    if args.command == "upgrade":
        from .upgrade import upgrade
        return print(upgrade(root, args.archive, apply=args.apply, target=args.target, rollback=args.restore))
    if args.command == "status":
        return automatic.status(root)
    if args.command == "tick":
        return automatic.tick(root)
    if args.command == "test-notify":
        return automatic.desktop("见微 · 通知测试","已连接本机通知工具，无需生成文章。")
    if args.command == "doctor":
        automatic.preflight(root)
        print("写作环境、浏览器和系统通知工具检查通过，未调用模型。")
        return automatic.status(root)
    if args.command == "setup":
        if not wizard(root):
            sys.exit(1)
        return
    if args.command == "date":
        return print(today())
    if hasattr(args, "date") and not args.date:
        args.date = today()
    if args.command == "brief":
        print(json.dumps(brief(root), ensure_ascii=False, indent=2))
    elif args.command == "critic":
        from .critic import inspect
        result = inspect(root,args.date,invoke_reader=True)
        print(json.dumps(result,ensure_ascii=False,indent=2) if result else "独立审稿已关闭，未调用模型。")
        if result and result["verdict"]=="返工":
            sys.exit(2)
    elif args.command == "review":
        print("本期选题与试读记录核对通过", review(root, args.date))
    elif args.command == "new":
        print(new(root, args.date))
    elif args.command == "preview":
        print(preview(root, args.date) / "index.html")
    elif args.command in ("today", "accept"):
        status = verify(root, today()) if args.command == "today" else accept(root, args.date)
        print(json.dumps(status, indent=2, ensure_ascii=False))
    else:
        if args.command == "build":
            if not (root / "content").exists() and not (root / "data/catalog.json").exists():
                sample = root / "examples/duck"
                if sample.is_dir() and not (root / "content").is_symlink():
                    shutil.copytree(sample, root / "content/2025-01-01")
            render(root, root, collection(root))
        editions = verify(root)
        print(f"通过 · {len(editions)} 期 · 最新 {editions[-1].item['date']} · {root / 'index.html'}")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("已中断")
        sys.exit(130)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"见微检查未通过：{error}", file=sys.stderr)
        sys.exit(1)
