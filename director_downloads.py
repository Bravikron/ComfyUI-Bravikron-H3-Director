"""Local-only, confirmed model downloads from the bundled pinned catalog."""
import asyncio
import errno
import hashlib
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import threading
import time
from urllib.parse import urljoin, urlsplit

from aiohttp import web
import folder_paths
from server import PromptServer
from . import director_media

ROOT = Path(__file__).parent
TEXT = json.loads((ROOT / "web/en.json").read_text(encoding="utf-8"))
CATALOG = json.loads((ROOT / "models.json").read_text(encoding="utf-8"))
BASE = "/bravikron/h3-director/downloads"
routes = PromptServer.instance.routes
BLOCK = 1024 * 1024
plans = {}
current = None


class Problem(Exception):
    pass


class Cancelled(Exception):
    pass


def entry(name):
    if not isinstance(name, str) or name not in CATALOG:
        raise Problem("dlInvalid")
    item = CATALOG[name]
    folder = item["folder"]
    prefix = ("numz/SeedVR2_comfyUI" if folder == "seedvr2" else "Comfy-Org/MiniMax-H3")
    if folder == "text_encoders" and name == "qwen3vl_4b_fp8_scaled.safetensors":
        prefix = "Comfy-Org/Qwen3-VL"
    relative = name if folder == "seedvr2" else folder + "/" + name
    pattern = r"https://huggingface\.co/" + prefix + r"/resolve/[0-9a-f]{40}/" + re.escape(relative)
    if (folder not in {"seedvr2","diffusion_models","loras","vae","text_encoders"}
            or not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*\.safetensors", name)
            or not re.fullmatch(pattern, item["url"])
            or not re.fullmatch(r"[a-f0-9]{64}", item["sha256"])
            or not isinstance(item["size"], int) or item["size"] <= 0):
        raise Problem("dlInvalid")
    return item


def roots(key):
    if key == "seedvr2":
        if not all(director_media.seed_nodes()):
            raise Problem("dlExtension")
        from importlib import import_module
        package = director_media.seed_nodes()[-1].__module__.rsplit(".", 2)[0]
        paths = import_module(package + ".utils.constants").get_all_model_paths()
    else:
        paths = folder_paths.get_folder_paths(key)
    if not paths:
        raise Problem("dlPath")
    return list(dict.fromkeys(Path(path).resolve() for path in paths))


def installed(name):
    key = entry(name)["folder"]
    if key == "seedvr2":
        paths = roots(key)
        variants = director_media.DIT if name == director_media.DIT[0] else (name,)
        return any((base / variant).is_file() for base in paths for variant in variants)
    return any(Path(f).name.casefold() == name.casefold() for f in folder_paths.get_filename_list(key))


def ready(name):
    key = entry(name)["folder"]
    if key == "seedvr2":
        from importlib import import_module
        package = director_media.seed_nodes()[-1].__module__.rsplit(".", 2)[0]
        return Path(import_module(package + ".utils.constants").find_model_file(name)).is_file()
    folder_paths.filename_list_cache.pop(key, None)
    folder_paths.cache_helper.cache.pop(key, None)
    return name in folder_paths.get_filename_list(key) and bool(folder_paths.get_full_path(key, name))


def inventory():
    enabled = all(director_media.seed_nodes())
    items = []
    for name in CATALOG:
        item = entry(name)
        key = item["folder"]
        row = dict(name=name, folder=key, size=item["size"], page=item["page"])
        try:
            row["present"] = installed(name)
            row["verified"] = True
        except (Problem, ImportError, AttributeError, OSError, KeyError):
            row.update(present=False, verified=False)
        items.append(row)
    return {"items":items, "extension":enabled}


def partial_path(dest):
    path = dest.with_name(dest.name + ".partial")
    if os.path.lexists(path):
        st = path.lstat()
        if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1
                or getattr(st, "st_file_attributes", 0) & 0x400):
            raise Problem("dlPath")
    return path


def location(name):
    item = entry(name)
    if installed(name):
        raise Problem("dlExists")
    candidates = roots(item["folder"])
    viable = []
    for base in candidates:
        dest = base / name
        if os.path.lexists(dest):
            raise Problem("dlExists")
        parent = next((p for p in (base, *base.parents) if p.is_dir()), None)
        if not parent or not os.access(parent,os.W_OK):
            continue
        partial = partial_path(dest)
        have = partial.stat().st_size if partial.exists() else 0
        if have > item["size"]:
            raise Problem("dlHash")
        free = shutil.disk_usage(parent).free
        viable.append(dict(name=name, path=str(base), size=item["size"], have=have, free=free,
                           disk=parent.stat().st_dev, host="huggingface.co", page=item["page"],
                           license=item["license"]))
    if not viable:
        raise Problem("dlPath")
    return next((row for row in viable if row["have"]), viable[0])


def prepare(names):
    if (not isinstance(names,list) or not 1 <= len(names) <= len(CATALOG)
            or not all(isinstance(n,str) and n in CATALOG for n in names)
            or len(set(names)) != len(names)):
        raise Problem("dlInvalid")
    rows = [location(name) for name in names]
    required = {}
    for row in rows:
        disk = row["disk"]
        required[disk] = required.get(disk,0) + row["size"] - row["have"]
    enough = all(r["free"] >= required[r["disk"]] for r in rows)
    return rows, enough


def remote(url, offset, size):
    # The only starting URL is read from the pinned manifest. Validate every CDN hop.
    for _ in range(6):
        u = urlsplit(url)
        host = u.hostname or ""
        if (u.scheme != "https" or u.username is not None or u.password is not None
                or u.port not in (None,443) or not (host in {
                    "huggingface.co","cdn-lfs.huggingface.co","cdn-lfs.hf.co",
                    "cas-bridge.xethub.hf.co","cdn-lfs-us-1.hf.co","cdn-lfs-eu-1.hf.co"
                } or host.endswith(".cdn.hf.co"))):
            raise Problem("dlRedirect")
        conn = http.client.HTTPSConnection(host, timeout=15)
        try:
            headers = {"Accept-Encoding":"identity","User-Agent":"Bravikron-H3-Director"}
            if offset:
                headers["Range"] = f"bytes={offset}-"
            conn.request("GET",u.path + ("?" + u.query if u.query else ""),headers=headers)
            res = conn.getresponse()
            if res.status in (301,302,303,307,308):
                target = res.getheader("Location")
                if not target:
                    raise Problem("dlRedirect")
                url = urljoin(url,target)
                conn.close()
                continue
            if res.status in (401,403) or "text/html" in res.getheader("Content-Type",""):
                raise Problem("dlLogin")
            if res.status in (429,500,502,503,504):
                raise ConnectionError()
            if res.status not in (200,206):
                raise Problem("dlUnavailable")
            if offset or res.status == 206:
                expected = f"bytes {offset}-{size-1}/{size}"
                if res.status != 206 or res.getheader("Content-Range") != expected:
                    raise Problem("dlRange")
            length = res.getheader("Content-Length")
            if length is not None and length != str(size-offset):
                raise Problem("dlSize")
            return conn, res
        except BaseException:
            conn.close()
            raise
    raise Problem("dlRedirect")


def publish(part, dest):
    # POSIX rename can overwrite an existing destination. Linking cannot.
    if os.name == "nt":
        part.rename(dest)
    else:
        os.link(part,dest)
        part.unlink()


def reason(exc):
    if isinstance(exc,Problem):
        return str(exc)
    if isinstance(exc,FileExistsError):
        return "dlExists"
    if getattr(exc,"errno",None) in (errno.ENOSPC,getattr(errno,"EDQUOT",-1)):
        return "dlSpace"
    if isinstance(exc,(ConnectionError,TimeoutError,http.client.HTTPException)):
        return "dlNetwork"
    return "dlPath"


class Transfer:
    def __init__(self, rows):
        self.rows = rows
        self.cancel = threading.Event()
        self.pause = threading.Event()
        self.id = secrets.token_hex(16)
        self.status = dict(id=self.id, state="running", completed=[], speed=0, index=1,
                           count=len(rows), name=rows[0]["name"], size=rows[0]["size"], done=0)
        self.partial = None

    def change(self, **kw):
        self.status = {**self.status, **kw}

    def check(self):
        if self.cancel.is_set():
            raise Cancelled()
        if self.pause.is_set():
            self.change(state="paused",speed=0)
            while self.pause.is_set():
                if self.cancel.wait(0.15):
                    raise Cancelled()
            self.change(state="running")

    def copy(self, dest, item):
        part = self.partial
        retries = 0
        while True:
            self.check()
            offset = part.stat().st_size if part.exists() else 0
            self.change(done=offset,speed=0,state="running")
            if offset == item["size"]:
                break
            if offset > item["size"]:
                raise Problem("dlHash")
            if shutil.disk_usage(dest.parent).free < item["size"]-offset:
                raise Problem("dlSpace")
            if os.path.lexists(dest):
                raise Problem("dlExists")
            conn = None
            try:
                try:
                    conn,response = remote(item["url"],offset,item["size"])
                except (OSError,http.client.HTTPException) as exc:
                    raise ConnectionError() from exc
                partial_path(dest)
                with part.open("ab" if offset else ("ab" if part.exists() else "xb")) as out:
                    if out.tell() != offset:
                        raise Problem("dlRange")
                    start = time.monotonic()
                    position = offset
                    while position < item["size"]:
                        if self.cancel.is_set():
                            raise Cancelled()
                        if self.pause.is_set():
                            break
                        try:
                            chunk = response.read(min(BLOCK,item["size"]-position))
                        except (OSError,http.client.HTTPException) as exc:
                            raise ConnectionError() from exc
                        if not chunk:
                            raise ConnectionError()
                        out.write(chunk)
                        position += len(chunk)
                        self.change(done=position,speed=(position-offset)/max(.01,time.monotonic()-start))
                    out.flush()
                    os.fsync(out.fileno())
            except ConnectionError:
                retries += 1
                if retries > 3:
                    raise Problem("dlNetwork")
                self.change(state="retrying",speed=0)
                if self.cancel.wait(2**retries):
                    raise Cancelled()
            finally:
                if conn:
                    conn.close()
        self.change(state="checking",speed=0)
        digest = hashlib.sha256()
        partial_path(dest)
        with part.open("rb") as stream:
            before = os.fstat(stream.fileno())
            while True:
                self.check()
                data = stream.read(4*BLOCK)
                if not data:
                    break
                digest.update(data)
        self.check()
        after = partial_path(dest).lstat()
        if (not os.path.samestat(before, after) or before.st_mtime_ns != after.st_mtime_ns
                or digest.hexdigest() != item["sha256"] or after.st_size != item["size"]):
            raise Problem("dlHash")
        if os.path.lexists(dest):
            raise Problem("dlExists")
        publish(part,dest)
        self.partial = None

    def run(self):
        restart = False
        try:
            for index,row in enumerate(self.rows,1):
                self.check()
                name = row["name"]
                item = entry(name)
                dest = Path(row["path"]) / name
                if dest.parent not in roots(item["folder"]) or installed(name):
                    raise Problem("dlExists")
                dest.parent.mkdir(parents=True,exist_ok=True)
                if dest.parent.resolve() != dest.parent:
                    raise Problem("dlPath")
                self.partial = partial_path(dest)
                self.change(index=index,name=name,size=item["size"],done=0,speed=0)
                self.copy(dest,item)
                try:
                    if not ready(name):
                        restart = True
                except Exception:
                    restart = True
                self.change(completed=self.status["completed"]+[name])
            self.change(state="restart" if restart else "ready",speed=0)
        except Cancelled:
            self.discard()
        except Exception as exc:
            if self.cancel.is_set():
                self.discard()
            else:
                self.change(state="error",error=reason(exc),speed=0)

    def discard(self):
        try:
            if self.partial and self.partial.exists():
                self.partial.unlink()
            self.change(state="cancelled",speed=0)
        except OSError:
            self.change(state="error",error="dlPath",speed=0)

LIVE = {"running","checking","paused","retrying","cancelling"}


def local(request, marker="downloads"):
    try:
        if not ipaddress.ip_address(request.remote).is_loopback:
            return False
        host = urlsplit("//"+request.host).hostname
        if host != "localhost" and not ipaddress.ip_address(host).is_loopback:
            return False
        origin = request.headers.get("Origin")
        if origin and urlsplit(origin).netloc.lower() != request.host.lower():
            return False
        return (request.headers.get("X-Director") == marker
                and not request.headers.get("Forwarded") and not request.headers.get("X-Forwarded-For"))
    except (TypeError,ValueError):
        return False


def reply(data, status=200):
    return web.json_response(data,status=status,headers={"Cache-Control":"no-store"})


@routes.get(BASE)
async def catalog(request):
    if not local(request):
        return reply({"error":"dlLocal"},403)
    result = await asyncio.to_thread(inventory)
    result["transfer"] = current.status if current else None
    return reply(result)


@routes.get(BASE + "/status")
async def status(request):
    if not local(request):
        return reply({"error":"dlLocal"},403)
    return reply(current.status if current else {})


@routes.post(BASE)
async def command(request):
    global current
    if not local(request):
        return reply({"error":"dlLocal"},403)
    if request.content_type != "application/json" or not 0 < (request.content_length or 0) <= 8192:
        return reply({"error":"dlInvalid"},400)
    try:
        body = await request.json()
        if not isinstance(body,dict):
            raise Problem("dlInvalid")
        op = body.get("action")
        if op == "plan" and set(body) == {"action","names"}:
            rows, enough = await asyncio.to_thread(prepare,body["names"])
            now = time.monotonic()
            for key, (expiry,_) in list(plans.items()):
                if expiry < now or len(plans) >= 16:
                    plans.pop(key,None)
            token = secrets.token_urlsafe(24)
            plans[token] = (now+300, rows)
            return reply(dict(rows=rows,token=token,enough=enough))
        if op == "start" and set(body)=={"action","token"}:
            expiry, rows = plans.pop(body["token"],(0,None))
            if not rows or expiry < time.monotonic():
                raise Problem("dlExpired")
            fresh, enough = await asyncio.to_thread(prepare,[r["name"] for r in rows])
            if not enough:
                raise Problem("dlSpace")
            if [r["path"] for r in fresh] != [r["path"] for r in rows]:
                raise Problem("dlExpired")
            if current and current.status["state"] in LIVE:
                raise Problem("dlBusy")
            current = Transfer(fresh)
            threading.Thread(target=current.run,daemon=True,name="Director downloads").start()
            return reply(current.status)
        if not current or set(body)!={"action","id"} or body["id"] != current.id:
            raise Problem("dlInvalid")
        state = current.status["state"]
        if op=="pause" and state in ("running","retrying"):
            current.pause.set()
        elif op=="resume" and state=="paused":
            current.pause.clear()
        elif op=="cancel" and state in LIVE:
            current.cancel.set()
        elif op=="cancel" and state=="error":
            current.discard()
        else:
            raise Problem("dlInvalid")
        return reply(current.status)
    except (TypeError, ValueError, KeyError):
        return reply({"error":"dlInvalid"},400)
    except Exception as exc:
        return reply({"error":reason(exc)},409)

