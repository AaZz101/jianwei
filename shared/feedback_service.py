"""Local feedback endpoint for the standalone issues. No file serving."""
import json, re, secrets, tempfile, os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
if __package__:
    from .feedback import root, latest_records, valid_tags, valid_reading, access_key
else:
    from feedback import root, latest_records, valid_tags, valid_reading, access_key

PORT = 49736
lock = Lock()

class Feedback(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def log_message(self, *args):
        pass

    def reply(self, code, obj=None):
        data = json.dumps(obj, ensure_ascii=False).encode() if obj else b''
        self.send_response(code)
        self.send_header('Access-Control-Allow-Origin', 'null')
        self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Jianwei')
        self.send_header('Access-Control-Allow-Private-Network', 'true')
        self.send_header('Access-Control-Max-Age','300')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        return (self.headers.get('Host') == '127.0.0.1:'+str(self.server.server_port)
                and self.headers.get('Origin') == 'null'
                and re.fullmatch(r'/(topic|reading)/([0-9]{3,9})',self.path))

    def do_OPTIONS(self):
        self.reply(204 if self.allowed() else 403)

    def do_POST(self):
        route = self.allowed()
        if not route or self.headers.get_content_type() != 'application/json':
            return self.reply(403)
        kind, issue = route.groups()
        try:
            token = access_key(root, issue)
            if not token or not secrets.compare_digest(token,self.headers.get('X-Jianwei','')):
                return self.reply(403)
            length = int(self.headers.get('Content-Length','0'))
            if not 0 < length <= 1024:
                return self.reply(400)
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload,dict):
                return self.reply(400)
            with lock:
                known = {x['id'] for x in json.loads((root/'data/catalog.json').read_text())}
                if issue not in known:
                    return self.reply(404)
                existing = latest_records(known, root, reading=kind=="reading").get(issue)
                if payload == {'read':True}:
                    return self.reply(200,{'record': existing})
                if kind == 'reading':
                    fields = dict(rating=payload['rating'],reasons=payload['reasons'])
                    if not valid_reading(**fields):
                        return self.reply(400)
                else:
                    fields = dict(tags=payload['tags'])
                    if not valid_tags(**fields):
                        return self.reply(400)
                stamp = datetime.fromisoformat(payload['updatedAt'].replace('Z','+00:00'))
                if stamp.tzinfo is None or stamp>datetime.now(timezone.utc):
                    return self.reply(400)
                if existing and stamp <= datetime.fromisoformat(existing['updatedAt']):
                    return self.reply(200,{'record':existing})
                record = dict(schema=f'jianwei-{kind}-v1',issue=issue,updatedAt=stamp.isoformat(),**fields)
                folder = root/'data/feedback'
                if folder.is_symlink() or folder.resolve()!=folder:
                    return self.reply(403)
                with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',dir=folder,delete=False) as tmp:
                    json.dump(record,tmp,ensure_ascii=False,indent=2)
                    tmp.flush()
                    os.fsync(tmp.fileno())
                os.replace(tmp.name,folder/f'jianwei-{kind}-{issue}.json')
            self.reply(200,{'record':record})
        except (TypeError, ValueError, KeyError, AttributeError, RecursionError):
            self.reply(400)
        except OSError:
            self.reply(503)

if __name__ == '__main__':
    ThreadingHTTPServer(('127.0.0.1',PORT),Feedback).serve_forever()
