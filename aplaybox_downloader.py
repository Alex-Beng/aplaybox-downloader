#!/usr/bin/env python3
"""aplaybox-downloader: 模之屋 (aplaybox.com) 模型搜索与下载工具.

功能:
  - search    : 按关键词搜索模型/动作/文章
  - download  : 下载单个作品 (自动点赞+收藏以满足下载规则)
  - info      : 查看作品详情
  - batch     : 按关键词批量下载前 N 个
  - export    : 导出浏览器 cookie 中的 access_token

认证:
  使用模之屋网页登录后的 access_token_cookie (JWT)。
  可通过 --token 传入, 或设置环境变量 APLAYBOX_TOKEN,
  或从 ~/.config/aplaybox/token 文件读取。

免责声明:
  本工具仅用于下载你有权下载的内容。模之屋上的模型多由作者二次创作,
  请遵守各作品页面标注的 "Distribution rules" (授权/禁止商用/禁止二次配布等)
  以及原始版权方 (如 miHoYo) 的相关条款。请勿用于商业用途或违规传播。
"""
import argparse
import gzip
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import zipfile

API_BASE = "https://api.aplaybox.com"
WEB_BASE = "https://www.aplaybox.com"
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

TYPE_MAP = {"model": 1, "model_zip": 1, "motion": 2, "user": 3, "article": 4, "draw": 5}


class AuthError(RuntimeError):
    pass


class AplayboxClient:
    def __init__(self, token=None, user_uid=None):
        self.token = token or os.environ.get("APLAYBOX_TOKEN") or self._read_token_file()
        self.user_uid = user_uid or os.environ.get("APLAYBOX_UID", "")
        if not self.token:
            raise AuthError(
                "未找到 access_token。请用浏览器登录 aplaybox.com 后导出 access_token_cookie, "
                "再通过 --token、环境变量 APLAYBOX_TOKEN 或 ~/.config/aplaybox/token 提供。"
            )

    @staticmethod
    def _read_token_file():
        p = os.path.join(os.path.expanduser("~"), ".config", "aplaybox", "token")
        if os.path.isfile(p):
            return open(p, "r", encoding="utf-8").read().strip()
        return None

    def _headers(self, auth=True, referer=None):
        h = {"User-Agent": DEFAULT_UA, "Referer": referer or (WEB_BASE + "/")}
        if auth:
            h["Authorization"] = "Bearer " + self.token
            h["provider"] = "users"
        return h

    def _post(self, path, payload, auth=True, timeout=30):
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            API_BASE + path,
            data=data,
            headers={**self._headers(auth), "Content-Type": "application/json;charset=utf-8"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                return json.loads(body.decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise AuthError("登录凭证无效或已过期 (401)：请重新导出浏览器 access_token_cookie。")
            raise RuntimeError(f"API HTTP {e.code}: {path}")

    @staticmethod
    def _result(resp):
        if resp.get("status") != "success" or resp.get("code") != 200:
            raise RuntimeError(f"API 返回异常: {resp}")
        return resp["data"]["result"]["data"]

    def search(self, keyword, type_="model", page=1, per_page=20, sort_by=0):
        """搜索。type_: model | motion | user | article | draw"""
        payload = {
            "is_login": 1 if self.user_uid else 0,
            "user_uid": self.user_uid,
            "download_type": -1,
            "type": TYPE_MAP.get(type_, 1),
            "keyword": keyword,
            "sort_by": sort_by,
            "user_title_type_id": 0,
            "current_page": page,
            "per_page": per_page,
            "page_type": 2,
        }
        return self._result(self._post("/api/web/v1/work/search", payload, auth=False))

    def work_info(self, work_uuid, work_type_id=1):
        payload = {
            "work_uuid": work_uuid,
            "work_type_id": work_type_id,
            "user_uid": self.user_uid,
            "is_login": 1 if self.user_uid else 0,
        }
        return self._result(self._post("/api/web/v1/work/getWorkDetails", payload))

    def like(self, work_uuid, work_type_id=1):
        return self._post("/api/web/v1/work/likeWork", {"work_uuid": work_uuid, "work_type_id": work_type_id})

    def collect(self, work_uuid, work_type_id=1):
        return self._post("/api/web/v1/work/collectWork", {"work_uuid": work_uuid, "work_type_id": work_type_id})

    def get_download_urls(self, work_uuid, work_type_id=1, password="", ticket="", randstr=""):
        """返回 (rules_required, files)。files: [{origin_file_name,url,...}]"""
        payload = {
            "work_type_id": work_type_id,
            "work_uuid": work_uuid,
            "is_camera": 0,
            "download_password": password,
            "ticket": ticket,
            "randstr": randstr,
        }
        resp = self._post("/api/web/v1/work/downloadWorkNewV2", payload)
        if resp.get("status") != "success" or resp.get("code") != 200:
            raise RuntimeError(f"API 返回异常: {resp}")
        res = resp["data"]["result"]
        return res.get("work_download_rules_required", []), res.get("data", [])

    def download(self, work_uuid, work_type_id=1, out_dir=".", auto_like_collect=True, password=""):
        """下载并可选自动点赞+收藏以满足规则, 自动解压 zip. 返回下载文件路径列表。"""
        rules, files = self.get_download_urls(work_uuid, work_type_id, password=password)
        if rules and auto_like_collect:
            print(f"[*] 需要交互规则: {rules} -> 自动点赞+收藏...")
            self.like(work_uuid, work_type_id)
            self.collect(work_uuid, work_type_id)
            time.sleep(1)
            rules, files = self.get_download_urls(work_uuid, work_type_id, password=password)
        if rules:
            raise RuntimeError(f"仍需完成交互规则 (无法自动): {rules}")
        if not files:
            raise RuntimeError("未获取到下载链接")

        os.makedirs(out_dir, exist_ok=True)
        saved = []
        for f in files:
            url = f["url"]
            name = f.get("origin_file_name") or f"{work_uuid}.zip"
            # sanitize filename
            safe = re.sub(r'[<>:"/\\|?*]', "_", name).strip() or f"{work_uuid}.zip"
            dst = os.path.join(out_dir, safe)
            print(f"[*] 下载: {safe}")
            self._download_url(url, dst)
            print(f"[+] 已保存: {dst} ({os.path.getsize(dst) / 1024 / 1024:.2f} MB)")
            saved.append(dst)
        return saved

    @staticmethod
    def _download_url(url, dst, timeout=600, retries=3):
        # URL may contain non-ASCII (Chinese) chars -> percent-encode path
        sp = urllib.parse.urlsplit(url)
        path = urllib.parse.quote(sp.path, safe="/%:@")
        url_enc = urllib.parse.urlunsplit((sp.scheme, sp.netloc, path, sp.query, sp.fragment))
        last = None
        for attempt in range(retries):
            try:
                req = urllib.request.Request(url_enc, headers={"User-Agent": DEFAULT_UA, "Referer": WEB_BASE + "/"})
                with urllib.request.urlopen(req, timeout=timeout) as resp, open(dst, "wb") as out:
                    while True:
                        chunk = resp.read(1024 * 256)
                        if not chunk:
                            break
                        out.write(chunk)
                return
            except Exception as e:
                last = e
                time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"下载失败: {last}")


def _decode_zip_name(info):
    """修复 zip 文件名 GBK 乱码: zip 内名字通常是 cp437 解码后需重按 UTF-8/GBK 解。"""
    if info.flag_bits & 0x800:
        return info.filename  # 已是 UTF-8
    raw = info.filename.encode("cp437")
    for enc in ("utf-8", "gbk", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return info.filename


def extract_zip(zip_path, dest_dir=None, fix_encoding=True):
    """解压 zip, 修正中文文件名乱码。返回解压目录。"""
    dest_dir = dest_dir or os.path.splitext(zip_path)[0]
    os.makedirs(dest_dir, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = _decode_zip_name(info) if fix_encoding else info.filename
            target = os.path.join(dest_dir, name)
            if info.is_dir():
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as dst:
                dst.write(src.read())
    print(f"[+] 解压完成: {dest_dir}")
    return dest_dir


def cmd_search(args):
    c = AplayboxClient(args.token, args.uid)
    data = c.search(args.keyword, args.type, args.page, args.per_page)
    items = data.get("data", [])
    print(f"搜索 '{args.keyword}' 共 {len(items)} 条 (page {args.page}):\n")
    for it in items:
        print(
            f"{it.get('work_name')}  [uuid={it.get('work_uuid')}]  "
            f"dl={it.get('downloaded_count')}  author={it.get('nick_name')}"
        )


def cmd_info(args):
    c = AplayboxClient(args.token, args.uid)
    d = c.work_info(args.uuid, args.type_id)
    keys = ["work_name", "nick_name", "downloaded_count", "download_permission",
            "download_type", "work_format_name", "work_download_rules", "introduction"]
    for k in keys:
        print(f"{k}: {d.get(k)}")


def cmd_download(args):
    c = AplayboxClient(args.token, args.uid)
    files = c.download(args.uuid, args.type_id, out_dir=args.out, auto_like_collect=not args.no_like,
                       password=args.password)
    if args.extract:
        for f in files:
            if f.lower().endswith(".zip"):
                extract_zip(f)


def cmd_batch(args):
    c = AplayboxClient(args.token, args.uid)
    data = c.search(args.keyword, "model", 1, args.limit)
    items = data.get("data", [])
    print(f"批量下载 '{args.keyword}' 前 {len(items)} 个到 {args.out}\n")
    ok = 0
    for it in items:
        uuid = it.get("work_uuid")
        print(f"=== {it.get('work_name')} ({uuid}) ===")
        try:
            files = c.download(uuid, 1, out_dir=args.out, auto_like_collect=not args.no_like)
            if args.extract:
                for f in files:
                    if f.lower().endswith(".zip"):
                        extract_zip(f)
            ok += 1
            time.sleep(1)
        except Exception as e:
            print(f"[!] 失败: {e}")
    print(f"\n完成: {ok}/{len(items)}")


def cmd_export(args):
    """从浏览器 cookie JSON 或 curl 文件提取 access_token_cookie。"""
    src = args.file
    txt = open(src, "r", encoding="utf-8", errors="ignore").read()
    m = re.search(r'access_token_cookie[^A-Za-z0-9_-]+([A-Za-z0-9._-]+)', txt)
    if not m:
        m = re.search(r'access_token[^A-Za-z0-9_-]+(eyJ[A-Za-z0-9._-]+)', txt)
    if not m:
        raise SystemExit("未在文件中找到 access_token_cookie")
    tok = m.group(1)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(tok)
        print(f"[+] token 已保存: {args.out}")
    else:
        print(tok)


def main(argv=None):
    p = argparse.ArgumentParser(description="模之屋 (aplaybox) 模型下载器")
    p.add_argument("--token", help="access_token_cookie (JWT)")
    p.add_argument("--uid", default="", help="user_uid (可选)")
    sub = p.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("search", help="搜索模型")
    ps.add_argument("keyword")
    ps.add_argument("--type", default="model", choices=list(TYPE_MAP))
    ps.add_argument("--page", type=int, default=1)
    ps.add_argument("--per-page", type=int, default=20, dest="per_page")
    ps.set_defaults(func=cmd_search)

    pi = sub.add_parser("info", help="作品详情")
    pi.add_argument("uuid")
    pi.add_argument("--type-id", type=int, default=1, dest="type_id")
    pi.set_defaults(func=cmd_info)

    pd = sub.add_parser("download", help="下载单个作品")
    pd.add_argument("uuid")
    pd.add_argument("--out", default=".", help="输出目录")
    pd.add_argument("--type-id", type=int, default=1, dest="type_id")
    pd.add_argument("--no-like", action="store_true", help="不自动点赞收藏")
    pd.add_argument("--password", default="", help="下载密码 (若有)")
    pd.add_argument("--extract", action="store_true", help="下载后解压 zip")
    pd.set_defaults(func=cmd_download)

    pb = sub.add_parser("batch", help="按关键词批量下载")
    pb.add_argument("keyword")
    pb.add_argument("--out", default=".", help="输出目录")
    pb.add_argument("--limit", type=int, default=5)
    pb.add_argument("--no-like", action="store_true")
    pb.add_argument("--extract", action="store_true")
    pb.set_defaults(func=cmd_batch)

    pe = sub.add_parser("export", help="从文件提取 token")
    pe.add_argument("file")
    pe.add_argument("--out", default="")
    pe.set_defaults(func=cmd_export)

    args = p.parse_args(argv)
    try:
        args.func(args)
    except AuthError as e:
        print(f"[认证错误] {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
