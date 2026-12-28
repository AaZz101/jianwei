"""A short-lived, single-save preferences page. No scheduler or shell endpoints."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import secrets
import time
import webbrowser

from shared import home
from . import brand, settings, site
from .editions import read_json, require


def save(root, cfg, previous):
    """Only refresh public homepage fields. Leave issues, schedules and credentials alone."""
    settings.validate(cfg)
    if cfg["provider"]=="compatible" and previous["provider"]!="compatible":
        from .provider import check_provider
        check_provider(root)
    path = settings.location(root)
    front = root/"index.html"
    require(settings.load(root) == previous, "偏好刚有变动，请重新打开设置页。")
    old = path.read_bytes() if path.exists() else None
    original = updated = None
    if (root/"data/catalog.json").exists() and any(
            cfg[k] != previous[k] for k in ("subtitle", "timezone")):
        require(front.resolve() == front, "首页路径不能是链接")
        editions = site.verify(root)
        original = front.read_bytes()
        guide = root/"content/reading-guide.json"
        updated = home.render((root/"shared/home.html").read_text(encoding="utf-8"),
                              editions, cfg, read_json(guide) if guide.exists() else {})
    site.write(path, site.dump(cfg))
    try:
        if updated is not None:
            site.write(front, updated)
            site.verify(root)
    except (ValueError, OSError, KeyboardInterrupt):
        if old is None:
            path.unlink(missing_ok=True)
        else:
            site.write(path, old)
        if original is not None:
            site.write(front, original)
        raise


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def reply(self, code, obj):
        html = isinstance(obj, bytes)
        data = obj if html else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ("text/html" if html else "application/json")+"; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; img-src data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                         "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def authorized(self):
        value = self.headers.get("X-Jianwei-Session", "")
        return (self.headers.get("Host") == self.server.host and value.isascii()
                and secrets.compare_digest(value, self.server.session)
                and not self.server.saved and time.monotonic() < self.server.expires)

    def do_GET(self):
        if self.path == "/" and self.headers.get("Host") == self.server.host:
            return self.reply(200, self.server.page)
        if self.path != "/preferences" or not self.authorized():
            return self.reply(403, {})
        return self.reply(200, dict(settings=self.server.previous,
                                    rules=(self.server.root/"data/editor-preferences.md").is_file()))

    def do_POST(self):
        if (self.path != "/preferences" or not self.authorized()
                or self.headers.get("Origin") != "http://"+self.server.host
                or self.headers.get_content_type() != "application/json"):
            return self.reply(403, {})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            require(0 < length <= 16384, "请检查信息长度。")
            data = json.loads(self.rfile.read(length).decode())
            save(self.server.root, data, self.server.previous)
        except (UnicodeError, json.JSONDecodeError, RecursionError):
            return self.reply(400, {"error":"请检查输入格式。"})
        except ValueError as error:
            return self.reply(400, {"error":str(error)})
        except OSError:
            return self.reply(409, {"error":"无法保存，请核对本机文件或运行 check。"})
        self.server.saved = True
        self.reply(200, {"saved":True})


def server(root, duration=600):
    previous = settings.load(root)
    page = brand.page((root/"shared/preferences.html").read_text(encoding="utf-8")).encode()
    http = HTTPServer(("127.0.0.1", 0), Handler)
    http.root, http.previous, http.page = root, previous, page
    http.timeout = 1
    http.expires = time.monotonic()+duration
    http.saved = False
    http.host = "127.0.0.1:"+str(http.server_port)
    http.session = secrets.token_urlsafe(32)
    return http


def serve(root, *, open_browser=True):
    with server(root) as http:
        url = f"http://{http.host}/#{http.session}"
        print("见微 · 设置页只在本机可用，保存一次或十分钟后关闭。请勿分享本机链接。", flush=True)
        if not open_browser or not webbrowser.open(url):
            print(url, flush=True)
        while not http.saved and time.monotonic() < http.expires:
            http.handle_request()
        print("已保存，下次选题时生效。" if http.saved else "设置页已过期，偏好未更改。")
