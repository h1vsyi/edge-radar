"""Optional, hotlinked README illustrations. Never send credentials to image URLs."""
import re
import struct
from urllib.parse import quote, unquote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from http.client import HTTPException

HOST = "raw.githubusercontent.com"
SKIP = re.compile(r"logo|badge|icon|banner|sponsor|qr[_-]?code|avatar|mipmap|launcher|donate|brand/|star.history", re.I)
IMAGE = re.compile(r'!\[[^\]\n]*\]\(<?([^\s)>]+)|<img\b[^>]*?\ssrc=["\']([^"\']+)', re.I)
MAX_SIZE = 2 * 1024 * 1024


def valid_url(url, repo):
    if not isinstance(url, str) or len(url) > 700 or not url.isascii():
        return False
    prefix = f"https://{HOST}/{repo}/"
    if not url.startswith(prefix) or not re.fullmatch(r"[\w./%+~-]+\.(?:png|jpe?g|webp)", url[len(prefix):], re.I):
        return False
    parts = unquote(url[len(prefix):]).split("/")
    return len(parts) >= 2 and not any(p in ("", ".", "..") or "\\" in p for p in parts)


def sources(markdown, repo, branch):
    base = f"https://{HOST}/{repo}/{quote(branch, safe='/')}/"
    text = re.sub(r"<!--.*?-->|\x60{3}.*?\x60{3}", "", markdown, flags=re.S)
    urls = []
    for match in IMAGE.finditer(text):
        src = match[1] or match[2]
        if SKIP.search(src):
            continue
        if src.startswith("https://"):
            url = src.replace(f"https://github.com/{repo}/blob/", f"https://{HOST}/{repo}/", 1)
        else:
            url = base + src.removeprefix("./").lstrip("/")
        url = quote(url, safe=":/%+~-")
        if valid_url(url, repo) and url not in urls:
            urls.append(url)
    return urls[:3]


def dimensions(buf):
    if buf.startswith(b"\x89PNG\r\n\x1a\n") and buf[12:16] == b"IHDR":
        return struct.unpack_from(">II", buf, 16)
    if buf[:4] == b"RIFF" and buf[8:12] == b"WEBP":
        if buf[12:16] == b"VP8X" and len(buf) >= 30 and not buf[20] & 2:
            return tuple(int.from_bytes(buf[i:i+3], "little") + 1 for i in (24, 27))
        if buf[12:16] == b"VP8 ":
            return struct.unpack_from("<HH", buf, 26)
        if buf[12:16] == b"VP8L":
            n, = struct.unpack_from("<I", buf, 21)
            return (n & 16383) + 1, ((n >> 14) & 16383) + 1
    if buf.startswith(b"\xff\xd8"):
        offset = 2
        while offset + 9 <= len(buf) and buf[offset] == 255:
            if buf[offset + 1] in (192, 193, 194):
                height, width = struct.unpack_from(">HH", buf, offset + 5)
                return width, height
            offset += 2 + int.from_bytes(buf[offset+2:offset+4], "big")
    return 0, 0


class DirectOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def suitable(width, height):
    return (type(width) is int and type(height) is int and 360 <= width <= 5000
            and 200 <= height <= 4000 and .42 <= width / height <= 2.65)


def choose(urls, repo):
    for url in urls[:3]:
        if not valid_url(url, repo):
            continue
        try:
            req = Request(url, headers={"User-Agent": "Edge-Radar-Daily"})
            with build_opener(DirectOnly).open(req, timeout=5) as res:
                if res.headers.get_content_type() not in ("image/jpeg", "image/png", "image/webp"):
                    continue
                if int(res.headers.get("Content-Length", "0")) > MAX_SIZE:
                    continue
                buf = res.read(MAX_SIZE + 1)
            width, height = dimensions(buf)
            if len(buf) <= MAX_SIZE and suitable(width, height):
                return dict(url=url, width=width, height=height)
        except (HTTPException, OSError, ValueError, struct.error):
            continue
    return None
