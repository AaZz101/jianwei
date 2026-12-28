"""Loopback-only control window. No file server and no arbitrary commands."""
from http.server import ThreadingHTTPServer
from threading import Thread, Lock
import json
import re
import secrets
import shutil
import subprocess
import sys
import time
import webbrowser
from urllib import request

from . import brand, automatic, preferences, scheduler, settings, site, upgrade
from .editions import read_json, require
from .install import node_ready, codex_path


def mobile(root):
    """Start from reviewed source, never from a personalized publication."""
    edition = site.collection(root)[-1]
    page = brand.article(site.feedback.reading_interactions(edition.page))
    page = page.replace('../../index.html','#mobile-top')
    page = re.sub(r'href="\.\./\d{4}-\d{2}-\d{2}/index\.html"', 'href="#mobile-top"',page)
    if "<body" not in page:
        page = page.replace("<main>",'<main><span id="mobile-top"></span>',1)
    page = re.sub(r'(<body\b[^>]*>)',r'\1<div id="mobile-top" style="padding:12px;text-align:center">离线单篇 · 关联文章请在原刊阅读</div>',page,count=1)
    page = re.sub(r'(<head\b[^>]*>|<html\b[^>]*>)(?=\s*<meta)',r'''\1<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; form-action 'none'; base-uri 'none'">''',page,count=1)
    require("Content-Security-Policy" in page and not re.search(
        r"X-Jianwei|127\.0\.0\.1|(?<![0-9a-f])[0-9a-f]{48}(?![0-9a-f])",page),
        "请检查原稿是否为自包含的公开网页")
    path = root/"workspace/mobile"/("见微-"+edition.item["date"]+".html")
    site.write(path,page)
    return path


def updates(root):
    current = upgrade.package(read_json(root/"package.json"))
    url = "https://api.github.com/repos/AaZz101/jianwei/releases/latest"
    try:
        with request.urlopen(request.Request(url,headers={"User-Agent":"Jianwei"}),timeout=12) as res:
            release = json.loads(res.read(262144))
        tag = release["tag_name"]
        require(isinstance(tag,str) and tag.startswith("v") and not release.get("prerelease"),"版本格式无效")
        newer = upgrade.version(tag[1:]) > upgrade.version(current)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        raise ValueError("暂时查不到正式版，请稍后重试或打开发布页。") from exc
    return f"本机 v{current} · 最新正式版 {tag} · "+("可在发布页下载新版" if newer else "暂无更新")


def build(root):
    if not (root/"content").exists() and not (root/"data/catalog.json").exists():
        require(not (root/"content").is_symlink(),"归档路径不能是链接")
        shutil.copytree(root/"examples/duck",root/"content/2025-01-01")
    site.render(root,root,site.collection(root))
    site.verify(root)


def status(root):
    plan = automatic.plan(root)
    monitor = root/"data/progress.json"
    info = read_json(monitor) if monitor.is_file() and monitor.resolve()==monitor else {}
    cfg = settings.load(root)
    stamp = settings.local_day(root)
    record = site.work_dir(root,stamp)/"执行档案.html"
    return dict(plan=plan,audit=record.is_file() and record.resolve()==record, timezone=cfg["timezone"],provider=cfg["provider"],
                app=scheduler.existing_app(root), active=plan["mode"]=="desktop" and scheduler.active(root),
                native=sys.platform=="darwin" or sys.platform.startswith("linux"),
                progress=" · ".join(str(info[k]) for k in ("date","label","detail") if k in info),
                node=node_ready(),codex=bool(codex_path(root)),browser=(root/"node_modules/playwright/package.json").is_file(),
                built=(root/"index.html").is_file(),version=upgrade.package(read_json(root/"package.json")))


def open_page(path):
    require(path.is_file() and path.resolve()==path,"尚无页面，请先完成相应设置")
    require(webbrowser.open(path.as_uri()),"未能打开默认浏览器，请检查系统设置")


def perform(http, payload):
    root, action = http.root, payload["action"]
    if action in ("repair","schedule","resume","relay","updates"):
        require(payload.get("confirmed") is True,"需要先确认操作")
    if action=="preferences":
        Thread(target=preferences.serve,args=(root,),daemon=True).start()
        return "已打开偏好窗口。保存后回到这里。"
    if action=="read":
        build(root)
        open_page(root/"index.html")
        return "已打开本机期刊。"
    if action=="mobile":
        path = mobile(root)
        open_page(path)
        return f"已导出 {path.relative_to(root)}，可以把这个文件传到手机。"
    if action=="updates":
        return updates(root)
    if action=="audit":
        open_page(site.work_dir(root,settings.local_day(root))/"执行档案.html")
        return "已打开当天的私有执行档案。"
    if action=="resume":
        if automatic.plan(root)["mode"]=="app" or scheduler.existing_app(root):
            from . import daily
            result = daily.produce(root,resume=True)
            require(result["status"]=="ready",result["detail"])
            return result["detail"]
        automatic.resume(root)
        return "恢复结束，请查看制作进度。"
    if action=="progress":
        open_page(root/"data/progress.html")
        return "已打开进度页。"
    if action=="repair":
        automatic.browser_ready(root,True)
        return "浏览器启动通过。"
    if action=="doctor":
        automatic.preflight(root)
        return "写作环境、浏览器和通知工具已通过检查。未调用模型。"
    if action=="relay":
        from shared import feedback_service as service
        require(service.root==root, "反馈目录与当前项目不同")
        if not http.relay:
            try:
                http.relay = ThreadingHTTPServer(("127.0.0.1",service.PORT),service.Feedback)
            except OSError:
                raise ValueError("已有程序占用反馈端口，未替换。可在文章内检查同步状态或导出。") from None
            Thread(target=http.relay.serve_forever,daemon=True).start()
        return "本机反馈服务已启动，随本次控制窗口到期而停止。"
    if action=="schedule":
        old = automatic.plan(root)
        require(payload.get("previous")==old, "日程有变化，请刷新再设置")
        mode,start,notify = (payload.get(k) for k in ("mode","start","notify"))
        require(mode in ("manual","desktop","app") and all(automatic.is_time(x) for x in (start,notify))
                and start<notify,"通知时间要晚于制作时间")
        require(mode!="desktop" or sys.platform=="darwin" or sys.platform.startswith("linux"),
                "本平台请使用手动阅读或 Codex 应用")
        plan = dict(old,mode=mode,start=start,notify=notify)
        automatic.prepare_mode(root,plan,settings.load(root)["browser"])
        automatic.configure(root,plan)
        if mode=="app":
            open_page(root/"workspace/Codex自动化.txt")
            return "请将打开的指令粘贴到 Codex 应用并确认。尚未创建任务。"
        return "本机日程已更新。Codex 应用内已有任务需在应用中单独管理。"
    raise ValueError("不支持此操作")


class Handler(preferences.Handler):
    def do_GET(self):
        if self.path=="/":
            return super().do_GET()
        if self.path!="/status" or not self.authorized():
            return self.reply(403,{})
        h = self.server
        try:
            info = status(h.root) if self.headers.get("X-Refresh")=="yes" else {}
            self.reply(200,dict(info=info,busy=h.busy,note=h.note,problem=h.problem))
        except (OSError,ValueError,subprocess.SubprocessError):
            self.reply(409,dict(error="无法读取配置，请检查 data 目录中的设置和进度文件。"))

    def do_POST(self):
        h = self.server
        if (self.path!="/action" or not self.authorized() or self.headers.get("Origin")!="http://"+h.host
                or self.headers.get_content_type()!="application/json"):
            return self.reply(403,{})
        try:
            size = int(self.headers.get("Content-Length",0))
            require(0<size<=4096,"长度无效")
            payload = json.loads(self.rfile.read(size))
            require(isinstance(payload,dict) and payload.get("action") in
                    ("read","preferences","repair","schedule","resume","progress","audit","updates","mobile","doctor","relay"),"未知操作")
        except (ValueError,RecursionError):
            return self.reply(400,{})
        with h.guard:
            if h.busy:
                return self.reply(409,dict(error="请等待上一项完成。"))
            h.busy,h.problem,h.note = True,False,"正在处理…"
        def run():
            try:
                h.note = perform(h,payload)
            except ValueError as exc:
                h.problem,h.note = True,str(exc)[:250]
            except Exception:
                h.problem,h.note = True,"未完成，请检查网络或项目权限，在项目中运行 doctor 查看原因。"
            finally:
                h.busy = False
        Thread(target=run).start()
        self.reply(202,{})


def server(root,duration=3600):
    page = brand.page((root/"shared/desktop.html").read_text(encoding="utf-8")).encode()
    http = ThreadingHTTPServer(("127.0.0.1",0),Handler)
    http.root,http.page,http.timeout = root,page,1
    http.host = "127.0.0.1:"+str(http.server_port)
    http.expires = time.monotonic()+duration
    http.saved = http.busy = http.problem = False
    http.relay,http.guard,http.note = None,Lock(),""
    http.session = secrets.token_urlsafe(32)
    return http


def serve(root):
    with server(root) as http:
        url = f"http://{http.host}/#{http.session}"
        if not webbrowser.open(url):
            print(url,flush=True)
        try:
            while time.monotonic()<http.expires or http.busy:
                http.handle_request()
        finally:
            if http.relay:
                http.relay.shutdown()
                http.relay.server_close()
