"""Match editorial claims to source text. This does not judge their interpretation."""
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
from http.client import HTTPException, HTTPSConnection
from ipaddress import ip_address, ip_network
from queue import Empty, Queue
import re
import socket
import ssl
from threading import Thread
from time import monotonic
from urllib.parse import urljoin, urlsplit

from .editions import require
from .style import BLOCKS, HIDDEN_STYLE, VOID, prose, MainText

MAX_BYTES = 2 * 1024 * 1024
TIMEOUT = 15
# Some desktop tunnel clients map real names to RFC 2544 addresses. Never
# enable this path from article metadata, a redirect or a server response.
PROXY_HOSTS = frozenset("""
www.usgs.gov www.metmuseum.org www.si.edu www.nhm.ac.uk www.loc.gov
www.noaa.gov www.nist.gov www.epa.gov www.exploratorium.edu
""".split())
FAKE_IP = ip_network("198.18.0.0/15")
PUBLIC_V6 = ip_network("2000::/3")
SPECIAL = tuple(map(ip_network, ("192.0.0.0/24", "192.88.99.0/24",
                                 "2001::/23", "2002::/16", "3fff::/20")))
SOURCE = {"url", "claim", "locator", "excerpt"}
OBSERVATION = {"method", "claim", "result"}
LIMITS = {"claim": (6, 300), "method": (10, 300), "result": (6, 300),
          "locator": (3, 160), "excerpt": (12, 240), "url": (1, 2048)}
BLANK = re.compile(r"待填写|待补|待核|占位|暂缺|此处填写|示例文本|尚未填写|请填入|\b(?:todo|tbd|placeholder|lorem ipsum)\b", re.I)


def _url(value):
    require(isinstance(value, str) and len(value) <= 2048 and value.isascii()
            and value.isprintable() and not re.search(r"[\s\\]", value),
            "来源请用完整、已转义的 HTTPS 地址")
    url = urlsplit(value)
    host = url.hostname or ""
    require(url.scheme == "https" and url.netloc.lower() in (host, host + ":443")
            and len(host) <= 253 and "." in host and host.rsplit(".", 1)[1].isalpha()
            and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", s)
                    for s in host.split("."))
            and not re.search(r"(?:^|\.)(?:local|localhost|internal|home|lan|arpa|invalid|test|example|onion|example\.(?:org|net|com))$", host),
            "来源须为公开 HTTPS 域名，不能使用本机、占位地址、账户或非标准端口")
    return url


def _address(host, allow_fake_ip):
    # Resolve just once per hop, including all results. Connect to the verified
    # numeric address, retaining the DNS name only for SNI, TLS and HTTP Host.
    addresses = socket.getaddrinfo(host + ".", 443, type=socket.SOCK_STREAM)
    require(addresses, "来源域名未解析")
    proxy = False
    for family, _, _, _, addr in addresses:
        ip = ip_address(addr[0])
        if (allow_fake_ip is True and host in PROXY_HOSTS and ip in FAKE_IP
                and family == socket.AF_INET and addr[1] == 443):
            proxy = True
            continue
        require(family in (socket.AF_INET, socket.AF_INET6) and addr[1] == 443
                and ip.is_global and not ip.is_multicast and not ip.is_reserved
                and (ip.version == 4 or (ip in PUBLIC_V6 and addr[3] == 0))
                and not any(ip in network for network in SPECIAL),
                "来源解析到非公网地址，已停止核对")
    return addresses[0][0], addresses[0][4], proxy


def _remaining(end):
    timeout = end - monotonic()
    if timeout <= 0:
        raise TimeoutError()
    return timeout


def _download(value, allow_fake_ip, end):
    # Direct HTTPS only. No environment proxies, .netrc, cookies, client
    # credentials, inherited authorization headers or ambient SSL key logging.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_default_certs()
    initial = _url(value).hostname
    proxy = False
    for _ in range(4):
        url = _url(value)
        host = url.hostname
        if proxy or (allow_fake_ip and initial in PROXY_HOSTS):
            require(host in PROXY_HOSTS, "来源重定向到了未审核的代理域名")
        family, address, synthetic = _address(host, allow_fake_ip)
        proxy |= synthetic
        conn = HTTPSConnection(host, context=context, timeout=_remaining(end))
        conn.auto_open = False
        try:
            with socket.socket(family, socket.SOCK_STREAM) as raw:
                raw.settimeout(_remaining(end))
                raw.connect(address)
                conn.sock = context.wrap_socket(raw, server_hostname=host)
            path = (url.path or "/") + ("?" + url.query if url.query else "")
            conn.request("GET", path, headers={"Accept-Encoding": "identity",
                                               "User-Agent": "Jianwei/1.0 (editorial verification)"})
            with conn.getresponse() as response:
                if response.status in (301, 302, 303, 307, 308):
                    target = response.getheader("Location")
                    require(target and len(target) <= 2048 and target.isascii()
                            and target.isprintable() and "\\" not in target,
                            "来源重定向地址无效")
                    value = urljoin(value, target)
                    continue
                require(response.status == 200, f"来源返回 HTTP {response.status}")
                mime = response.headers.get_content_type()
                require(mime in ("text/html", "application/xhtml+xml", "text/plain")
                        and response.getheader("Content-Encoding", "identity").lower() == "identity",
                        "来源需直接提供未压缩的 HTML 或纯文本，请改用可核对的原文页")
                length = response.getheader("Content-Length")
                require(length is None or (length.isdecimal() and int(length) <= MAX_BYTES),
                        "来源内容超过 2 MiB 或长度无效")
                data = bytearray()
                while len(data) <= MAX_BYTES:
                    _remaining(end)
                    chunk = response.read1(min(65536, MAX_BYTES + 1 - len(data)))
                    if not chunk:
                        break
                    data.extend(chunk)
                require(0 < len(data) <= MAX_BYTES and (length is None or len(data) == int(length)),
                        "来源内容为空、不完整或超过 2 MiB")
                charset = response.headers.get_content_charset("utf-8")
                require(charset in ("utf-8", "utf8", "us-ascii", "gbk", "gb2312", "gb18030",
                                    "iso-8859-1", "windows-1252"), "来源字符编码不支持")
                return data.decode(charset), mime, dict(
                    finalUrl=value, sha256=sha256(data).hexdigest(), bytes=len(data),
                    checkedAt=datetime.now(timezone.utc).isoformat(), proxyAddress=proxy)
        finally:
            conn.close()
    raise ValueError("来源重定向超过三次")


def _fetch(url, allow_fake_ip):
    # A socket idle timeout alone does not bound DNS lookup or slow responses.
    results = Queue(maxsize=1)
    end = monotonic() + TIMEOUT

    def worker():
        try:
            results.put(_download(url, allow_fake_ip, end))
        except (OSError, HTTPException, ValueError, OverflowError) as error:
            results.put(error)

    Thread(target=worker, daemon=True).start()
    try:
        result = results.get(timeout=TIMEOUT)
    except Empty:
        raise ValueError("来源核对超时") from None
    if isinstance(result, ValueError) and not isinstance(result, UnicodeError):
        raise result
    if isinstance(result, Exception):
        raise ValueError(f"来源连接、证书或正文解码失败（{type(result).__name__}）") from None
    return result


def _clean(text):
    return " ".join(text.split())


class _Text(HTMLParser):
    """Extract text blocks and heading levels, or the draft's source links."""
    def __init__(self, page, draft=False):
        super().__init__()
        self.draft = draft
        self.stack, self.parts, self.blocks = [], [], []
        self.links = set()
        self.sources = 0
        self.level = 0
        self.feed(page)
        self.close()
        self.flush()

    def flush(self):
        line = _clean("".join(self.parts))
        if line:
            self.blocks.append((self.level, line))
        self.parts.clear()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        _, hidden, source = self.stack[-1] if self.stack else ("", False, False)
        hidden = (hidden or tag in ("head", "script", "style", "template", "noscript", "iframe", "svg", "textarea")
                  or "hidden" in a or a.get("aria-hidden") == "true" or HIDDEN_STYLE.search(a.get("style") or ""))
        if not hidden and a.get("id") == "sources":
            self.sources += 1
            source = True
        if not hidden and (not self.draft or source):
            if tag in BLOCKS:
                self.flush()
                self.level = int(tag[1]) if re.fullmatch("h[1-6]", tag) else 0
            if self.draft and tag == "a" and a.get("href"):
                href = a["href"]
                if urlsplit(href).scheme or href.strip().startswith("//") or "\\" in href:
                    _url(href)
                    self.links.add(href)
        if tag not in VOID:
            require(len(self.stack) < 256, "来源嵌套过深")
            self.stack.append((tag, hidden, source))

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                if tag in BLOCKS and not self.stack[i][1]:
                    self.flush()
                    self.level = 0
                del self.stack[i:]
                break

    def handle_data(self, text):
        if self.stack and not self.stack[-1][1] and (not self.draft or self.stack[-1][2]):
            self.parts.append(text)


def _matches(blocks, locator, excerpt):
    locator, excerpt = _clean(locator), _clean(excerpt)
    # A site may ship desktop and mobile copies. A repeated heading must
    # lead to the same evidence in each copy, never just somewhere on the page.
    headings = [(i, level) for i, (level, line) in enumerate(blocks) if level and locator == line]
    if not headings:
        paragraphs = {line for level, line in blocks if not level and locator in line}
        return len(paragraphs) == 1 and excerpt in next(iter(paragraphs))
    for index, heading in headings:
        for i in range(index + 1, len(blocks)):
            level, line = blocks[i]
            if level and level <= heading:
                return False
            if excerpt in line:
                break
        else:
            return False
    return True


def _claim(lines, claim):
    # Do not silently drop a negation or condition from the original sentence.
    boundary = r"[。！？.!?]"
    quoted = re.escape(_clean(claim))
    end = "" if re.search(boundary + "$", claim.strip()) else "(?=$|" + boundary + ")"
    sentence = re.compile(r"(?:^|" + boundary + r")\s*" + quoted + end)
    return any(sentence.search(line) for line in lines)


class Citations(MainText):
    """Use the same visible prose scope as claim matching. Collect explicit citation cues."""
    def __init__(self, page):
        super().__init__(narrative=True)
        self.external = set()
        self.feed(page)
        self.close()

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if tag=="a" and self.stack and self.stack[-1][2] and not self.stack[-1][1]:
            href = (dict(attrs).get("href") or "").strip()
            if href.startswith(("https://","http://","//")):
                self.external.add(href)
            if href.startswith(("#sources","#ref","#cite","https://","http://","//")):
                self.parts.append("\x00")


def coverage(page, links, records):
    citations = Citations(page)
    require(citations.external <= links, "主文外部引用也需列入 #sources 并逐条核验")
    if not links:
        return
    claims = [_clean(r["claim"]) for r in records]
    for line in "".join(citations.parts).splitlines():
        block = _clean(line.replace("\x00",""))
        if "\x00" in line and len(re.findall(r"\w",block))>=6:
            require(any(c in block for c in claims), "标有引用的每个正文段落至少需核对一句完整 claim")
        for sentence in re.split(r"(?<=[。！？!?])",block):
            if re.search(r"\d\s*[%％‰]|[一二三四五六七八九十百千万亿两\d]+分之|[一二三四五六七八九十两\d]成(?:左右|以上|以下|。|，|$)",sentence):
                require(any(c in sentence or sentence in c for c in claims),
                        "正文比例或百分数需逐句提交 claim 和对应来源摘录")


def verify_sources(page, rows, *, fetch=True, allow_fake_ip=False):
    """Validate all rows before any requests. Never treat a record as an experiment."""
    require(isinstance(page, str) and isinstance(rows, list) and 1 <= len(rows) <= 12,
            "quality.sources 请提供 1 至 12 条来源或观察记录")
    draft = _Text(page, draft=True)
    require(draft.sources == 1, "请在稿件中保留唯一可见的 #sources")
    fields = SOURCE if draft.links else OBSERVATION
    if fields == OBSERVATION:
        require(sum(len(line) for _, line in draft.blocks) >= 6, "观察稿请在 #sources 说明复核方法")
    lines = [_clean(line) for line in prose(page, narrative=True).splitlines()]
    records = []
    for row in rows:
        require(isinstance(row, dict) and set(row) == fields,
                "请按 #sources 提供 url、claim、locator、excerpt 或无外部出处的 method、claim、result")
        for key, value in row.items():
            low, high = LIMITS[key]
            require(isinstance(value, str) and low <= len(value.strip()) <= high and value.isprintable()
                    and not BLANK.search(value) and len(set(c for c in value if c.isalnum())) >= 3,
                    f"sources.{key} 请填 {low}–{high} 字有效原文或网址")
        require(_claim(lines, row["claim"]), "sources.claim 请引用主文完整原句，保留限定条件")
        for key in fields & {"method", "result"}:
            require(any(_clean(row[key]) in line for line in lines), f"sources.{key} 请引用主文连续原句")
        if fields == SOURCE:
            require(row["url"] in draft.links, "来源网址与 #sources 中的链接不符")
            require(_clean(row["locator"]) != _clean(row["excerpt"]), "请另填小标题或所在段落的定位短语")
            record = dict(row, kind="source", status="unchecked")
        else:
            require(len({_clean(value) for value in row.values()}) == 3,
                    "观察步骤、结果和判断须分别引用不同原句")
            record = dict(row, kind="observation", status="record-only",
                          note="仅核对正文与观察记录，未代替作者执行。")
        require(record not in records, "来源记录重复")
        records.append(record)
    coverage(page,draft.links,records)
    if fields == OBSERVATION:
        return records
    require({r["url"] for r in rows} == draft.links, "请逐一核对 #sources 列出的外部来源")
    if fetch:
        cache = {}
        for record in records:
            url = record["url"]
            if url not in cache:
                text, mime, meta = _fetch(url, allow_fake_ip)
                blocks = ([(0, _clean(line)) for line in text.splitlines()] if mime == "text/plain"
                          else _Text(text).blocks)
                cache[url] = blocks, meta
            blocks, meta = cache[url]
            require(_matches(blocks, record["locator"], record["excerpt"]),
                    "来源中找不到对应摘录，请核对唯一小标题或同段定位短语和原文")
            record.update(meta, status="excerpt-matched")
    return records
