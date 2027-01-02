"""Local Director library and bounded-memory MP4 export."""
import asyncio
import hashlib
from time import perf_counter
import gc
import ipaddress
import json
import logging
import math
import os
from functools import lru_cache
from contextlib import suppress
from itertools import count
from pathlib import Path
import re
import subprocess
import sys
from uuid import UUID, uuid4

from aiohttp import web
import folder_paths
from server import PromptServer
from . import director_join

TEXT = json.loads((Path(__file__).parent / "web/en.json").read_text(encoding="utf-8"))
routes = PromptServer.instance.routes
BASE = "/bravikron/h3-director"
UPSCALE = {}
DIT = ("seedvr2_ema_3b_fp8_e4m3fn.safetensors", "seedvr2_ema_3b-Q4_K_M.gguf",
       "seedvr2_ema_3b-Q8_0.gguf", "seedvr2_ema_3b_fp16.safetensors")
VAE = "ema_vae_fp16.safetensors"


def folder():
    return Path(folder_paths.get_output_directory()) / "H3" / "Director"


# Names Director gives to unnamed clips. SaveVideo appends its own counter.
_CLIP = re.compile(
    r"H3-(?P<job>[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})(?P<suffix>_[0-9]+_|-1080)\.mp4"
)
_LABEL = re.compile(r'[^/\\:*?"<>|\x00-\x1f]{1,60}')
_RESERVED = re.compile(r"(?:con|nul|prn|aux|conin\$|conout\$|(?:com|lpt)[1-9\u00b9\u00b2\u00b3]) *(?:\.|$)", re.I)


def clip_parts(name):
    return _CLIP.fullmatch(name)


def clean_label(value):
    """Return a safe clip name, or nothing. The browser cleans it first."""
    if (not isinstance(value, str) or not _LABEL.fullmatch(value) or ".." in value
            or value != value.strip() or value.endswith(".") or _RESERVED.match(value)):
        return ""
    try:
        return value if len(value.encode()) <= 180 else ""
    except UnicodeEncodeError:
        return ""


def job_id(settings):
    try:
        value = settings["id"]
        return value if str(UUID(value)) == value else ""
    except (AttributeError, KeyError, TypeError, ValueError):
        return ""


def saved_video(directory, job):
    matches = [p for p in directory.glob(f"H3-{job}_*_.mp4")
               if clip_parts(p.name) and p.is_file() and not p.is_symlink()]
    if len(matches) != 1:
        raise RuntimeError(TEXT["noClip"].format(id=job))
    return matches[0]


def _json_safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


def publish(temp, fallback, label, data):
    """Give a finished video its name and settings file. Never overwrite either."""
    root = temp.parent
    names = (label if n == 1 else f"{label} {n}" for n in count(1)) if label else (fallback,)
    for stem in names:
        clip, side = root / f"{stem}.mp4", root / f"{stem}.json"
        taken = {p.name.casefold() for p in root.iterdir() if p != temp}
        if {clip.name.casefold(), side.name.casefold()} & taken:
            if not label:
                raise FileExistsError(clip.name)
            continue
        created = False
        try:
            body = json.dumps(_json_safe({**data, "file": clip.name}), ensure_ascii=False,
                              indent=2, allow_nan=False)
            # The settings file reserves the name: rename() replaces files on Linux.
            with side.open("x", encoding="utf-8") as stream:
                created = True
                stream.write(body)
        except FileExistsError:
            if not label:
                raise
            continue
        except Exception as exc:
            if created:
                with suppress(OSError):
                    side.unlink()
            if label and isinstance(exc, OSError):
                break
            logging.exception("Could not save Director settings to %s", side)
            if temp.suffix == ".mp4":
                return temp
            # Join and upscale remove their temporary files in finally.
            clip.touch(exist_ok=False)
            temp.replace(clip)
            return clip
        try:
            if clip != temp:
                temp.rename(clip)
            return clip
        except OSError:
            with suppress(OSError):
                side.unlink()
            if not label:
                raise
            break
    # The chosen name did not work on this disk. Keep the finished video anyway.
    return publish(temp, fallback, "", data)


def save_named(video, job, label, data, metadata):
    from comfy_api.latest import Types
    root = folder()
    root.mkdir(parents=True, exist_ok=True)
    # Hidden from Recent clips until its settings file exists.
    temp = root / f"H3-{job}_00001_.mp4"
    if temp.exists():
        raise RuntimeError(TEXT["noClip"].format(id=job))
    try:
        video.save_to(str(temp), format=Types.VideoContainer.MP4,
                      codec=Types.VideoCodec.AUTO, metadata=metadata)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return publish(temp, temp.stem, label, data)


def source(name):
    if not isinstance(name, str) or not re.fullmatch(r"[^/\\:\x00]+\.mp4", name, re.I):
        raise ValueError(TEXT["noSource"])
    path = folder() / name
    if not path.is_file() or path.is_symlink() or path.resolve().parent != folder().resolve():
        raise ValueError(TEXT["noSource"])
    return path


def public_settings(settings):
    """Keep the internal input reference for reuse, even for older recordings."""
    recording = settings.get("recording")
    if not isinstance(recording, dict):
        return settings
    file = recording.get("file", "")
    ext = Path(file).suffix.lower()
    name = "audio" + (ext if ext in {".wav", ".mp3", ".m4a", ".flac"} else "")
    return {**settings, "recording": {"file": file, "name": name, "duration": recording.get("duration")}}


def record(path):
    side = path.with_suffix(".json")
    try:
        if side.is_symlink() or side.stat().st_size > 8_000_000:
            return {}
        data = json.loads(side.read_bytes())
        if (isinstance(data, dict) and data.get("file") == path.name
                and isinstance(data.get("settings"), dict)):
            data["settings"] = public_settings(data["settings"])
            return data
    except (OSError, ValueError, RecursionError):
        pass
    return {}


def seed_nodes():
    from nodes import NODE_CLASS_MAPPINGS
    return [NODE_CLASS_MAPPINGS.get(name) for name in
            ("SeedVR2LoadDiTModel", "SeedVR2LoadVAEModel", "SeedVR2VideoUpscaler")]


def seed_status():
    classes = seed_nodes()
    if not all(classes):
        return {"reason": TEXT["noSeed"]}
    # Use the installed extension's own path resolution, including extra paths.
    try:
        from importlib import import_module
        package = classes[-1].__module__.rsplit(".", 2)[0]
        downloads = import_module(package + ".utils.downloads")
        dit = next((name for name in DIT if Path(downloads.find_model_file(name)).is_file()), None)
        missing = ([] if dit else [DIT[0]]) + ([] if Path(downloads.find_model_file(VAE)).is_file() else [VAE])
        if missing:
            return {"reason": TEXT["seedFiles"].format(files=", ".join(missing))}
        return {"dit": dit, "vae": VAE}
    except (ImportError, AttributeError, OSError):
        return {"reason": TEXT["seedVersion"]}


@lru_cache(maxsize=4096)
def completed_cost(path, revision, side_revision):
    # Cache only the number. A replaced MP4 or JSON changes the cache key.
    data = record(path)
    settings = data.get("settings", {})
    if data.get("upscale") or data.get("joined") or not job_id(settings):
        return 0
    w, h, frames = (settings.get(k) for k in ("width", "height", "length"))
    if not all(type(n) is int and n > 0 for n in (w, h, frames)):
        return 0
    return w * h * (frames + 34 if settings.get('contextFrames') == 22 else frames)


def library(preferred=None):
    files = []
    max_cost = 0
    for path in folder().glob("*.mp4"):
        try:
            if path.is_symlink() or not path.is_file():
                continue
            stamp = path.stat().st_mtime_ns
            side = path.with_suffix(".json")
            if side.is_file() and not side.is_symlink():
                max_cost = max(max_cost, completed_cost(path, stamp, side.stat().st_mtime_ns))
            elif clip_parts(path.name):
                continue
            files.append((stamp, path))
        except OSError:
            continue
    items = []
    cached = cached_source()
    recent = sorted(files, reverse=True)[:30]
    if preferred:
        match = next((entry for entry in files if entry[1].name == preferred), None)
        if match and match not in recent:
            recent = [match, *recent[:29]]
    for stamp, path in recent:
        data = record(path)
        # Native SaveVideo creates the MP4 before the archive node finishes.
        if not data and clip_parts(path.name):
            continue
        try:
            _, detail, detail_size = inputs(path, data, cached)
            reuse = detail is not None
            available = True
        except (OSError, ValueError, KeyError, TypeError):
            detail_size = None
            available = reuse = False
        items.append({"detailSize":detail_size,"reuse":reuse,"available":available,"file": path.name, "time": stamp // 1_000_000, "revision": str(stamp),
                      "settings": data.get("settings"), "upscale": data.get("upscale"),
                      "joined": bool(data.get("joined")),
                      "shortenedFrames": (data["joined"].get("shortenedFrames")
                                          if isinstance(data.get("joined"), dict) else None),
                      "canJoin": bool(director_join.parent(data)) and not data.get("joined")})
    return {"items": items, "seed": seed_status(), "maxCost": max_cost}


@routes.get(BASE + "/clips")
async def clips(request):
    return web.json_response(await asyncio.to_thread(library, request.query.get("preferred")),
                             headers={"Cache-Control": "no-store"})


def join_chain(name, revision):
    if folder().resolve() != Path(folder_paths.get_output_directory()).resolve() / "H3" / "Director":
        raise director_join.JoinError(TEXT["joinChain"])
    link = {"file": name, "revision": revision}
    seen = set()
    chain = []
    while link:
        if not isinstance(link, dict) or not isinstance(link.get("file"), str):
            raise director_join.JoinError(TEXT["joinChain"])
        name = link["file"]
        missing = TEXT["joinMissing"].format(file=name)
        try:
            path = source(name)
            data = record(path)
            stamp = str(path.stat().st_mtime_ns)
            side = path.with_suffix(".json").stat().st_mtime_ns
        except (OSError, ValueError):
            raise director_join.JoinError(missing) from None
        # The selected clip must still be current. A revised ancestor with the
        # same Director job ID is a new input version, not a stale selection.
        same_job = bool(job_id(data.get("settings"))) and link.get("id") == job_id(data.get("settings"))
        if (not data or data.get("joined") or (link.get("revision", stamp) != stamp and not same_job)
                or ("id" in link and not same_job)):
            raise director_join.JoinError(missing)
        if path in seen:
            raise director_join.JoinError(TEXT["joinChain"])
        seen.add(path)
        chain.append((path, stamp, side))
        link = director_join.parent(data)
    if len(chain) < 2:
        raise director_join.JoinError(TEXT["joinChain"])
    return chain[::-1]


def media_digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def existing_join(key):
    for path in folder().glob("*.mp4"):
        try:
            if path.is_symlink() or not path.is_file():
                continue
            data = record(path)
            info = data.get("joined")
            if (not data.get("upscale") and isinstance(info, dict)
                    and info.get("reuseKey") == key and info.get("sha256") == media_digest(path)):
                return path
        except OSError:
            continue
    return None


def join_clips(name, revision, shorten=False):
    chain = join_chain(name, revision)
    paths = [entry[0] for entry in chain]
    shape = director_join.geometry(paths[0])
    for path in paths[1:]:
        actual = director_join.geometry(path)
        if actual != shape:
            raise director_join.JoinError(TEXT["joinMismatch"].format(file=path.name,
                             expected=director_join.describe(shape), actual=director_join.describe(actual)))
    guided = {p for p in paths[1:] if record(p)["settings"].get("contextFrames") == 22}
    cuts = (director_join.pause_cuts(paths, shape[2], guided) if shorten
            else [director_join.Cut()] * (len(paths)-1))
    # Duplicate removal is deterministic for the same source bytes. Only
    # the actual extra cuts distinguish two requests, never the checkbox.
    key = {"version": 2, "sources": [{"file": p.name, "revision": stamp, "sha256": media_digest(p)}
                                    for p, stamp, _ in chain],
           "cuts": [list(cut) for cut in cuts]}
    if guided:
        key["guided"] = [p.name for p in paths if p in guided]
    existing = existing_join(key)
    if existing:
        if join_chain(name, revision) != chain:
            raise director_join.JoinError(TEXT["joinChain"])
        return existing, True
    job = str(uuid4())
    temp = folder() / f".{job}.part"
    try:
        length, seams = director_join.export(paths, temp, shape, video_track, emit, cuts, shorten, guided)
        if join_chain(name, revision) != chain:
            raise director_join.JoinError(TEXT["joinChain"])
        label = clean_label(paths[-1].stem + " Joined") or TEXT["joined"]
        settings = {"id": job, "clipName": label, "width": shape[0], "height": shape[1],
                    "fps": float(shape[2]), "length": length}
        joined = {"files": [p.name for p in paths], "seams": seams, "reuseKey": key, "sha256": media_digest(temp)}
        if shorten:
            joined["shortenedFrames"] = sum(s["trimLeft"] + s["trimRight"] for s in seams)
        return publish(temp, f"H3-{job}_00001_", label, {"version": 1, "settings": settings, "joined": joined}), False
    finally:
        temp.unlink(missing_ok=True)


_join_lock = asyncio.Lock()


@routes.post(BASE + "/join")
async def join(request):
    if request.content_type != "application/json":
        return web.json_response({"error": TEXT["joinChain"]}, status=400)
    try:
        data = await request.json()
        if not isinstance(data, dict) or not isinstance(data.get("revision"), str):
            raise director_join.JoinError(TEXT["joinChain"])
        if _join_lock.locked():
            return web.json_response({"error": TEXT["joinBusy"]}, status=409)
        async with _join_lock:
            result, reused = await asyncio.to_thread(join_clips, data.get("file"), data["revision"],
                                                     data.get("shortenStillPause") is True)
        return web.json_response({"file": result.name, "reused": reused})
    except director_join.JoinError as exc:
        return web.json_response({"error": str(exc)}, status=409)
    except (ValueError, OSError, IndexError, TypeError, RuntimeError, director_join.av.FFmpegError):
        return web.json_response({"error": TEXT["joinFailed"]}, status=409)


def opening_audio(audio):
    """Separate an inaudible tail from a background below dialogue level."""
    import numpy as np
    rate = director_join.RATE
    tail = audio[:, -22 * rate // 24:]

    def strongest(samples):
        # End-align 20 ms RMS windows. Keep stereo channels separate.
        window = rate // 50
        padded = np.pad(samples, ((0, 0), (-samples.shape[1] % window, 0)))
        return np.mean(padded.reshape(-1, window)**2, axis=1).max()

    peak = strongest(tail)
    # A short sound above -50 dBFS or sustained ambience above -65 dBFS
    # rules out silence. Only suggest words within 14 dB of the clip peak.
    quiet = bool(peak < 1e-5 and np.mean(tail**2, axis=1).max() < 10**(-65/10))
    return quiet, bool(not quiet and peak >= strongest(audio) * 10**(-14/10))


def continuation_info(name, revision, job=None):
    """Check the selected Director file before building a LoadVideo graph."""
    path = source(name)
    data = record(path)
    if (folder().resolve() != Path(folder_paths.get_output_directory()).resolve() / "H3" / "Director"
            or str(path.stat().st_mtime_ns) != revision or not data or data.get("joined")
            or (job and data["settings"].get("id") != job)):
        raise ValueError(TEXT["noSource"])
    with director_join.av.open(str(path), format="mp4") as container:
        track = container.streams.video[0]
        if track.average_rate != 24 or not 22 <= track.frames <= 345 or not container.streams.audio:
            raise ValueError(TEXT["noSource"])
        count = track.frames
    audio = director_join.soundtrack(path, 0, count * director_join.RATE // 24)
    quiet, suggest = opening_audio(audio)
    digest = media_digest(path)
    if str(path.stat().st_mtime_ns) != revision:
        raise ValueError(TEXT["noSource"])
    return {"quiet": quiet, "suggestWords": suggest, "digest": digest}


@routes.post(BASE + "/continuation")
async def continuation(request):
    try:
        data = await request.json()
        info = await asyncio.to_thread(continuation_info, data["file"], data["revision"], data.get("id"))
    except (OSError, ValueError, KeyError, TypeError, IndexError, director_join.av.FFmpegError):
        info = None
    return web.json_response(info)


def final_frame(name, revision):
    import av
    from io import BytesIO

    path = source(name)
    if (folder().resolve() != Path(folder_paths.get_output_directory()).resolve() / "H3" / "Director"
            or str(path.stat().st_mtime_ns) != revision or not record(path)):
        raise ValueError(TEXT["noSource"])
    # Decode in presentation order, including delayed frames flushed at EOF.
    last = None
    with av.open(str(path), format="mp4") as container:
        for frame in container.decode(video=0):
            last = frame
    if last is None or str(path.stat().st_mtime_ns) != revision:
        raise ValueError(TEXT["noSource"])
    buf = BytesIO()
    last.to_image().save(buf, format="PNG")
    return buf.getvalue()


@routes.post(BASE + "/last-frame")
async def last_frame(request):
    try:
        data = await request.json()
        png = await asyncio.to_thread(final_frame, data["file"], data["revision"])
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return web.Response(status=400, text=TEXT["frameError"])
    return web.Response(body=png, content_type="image/png", headers={"Cache-Control": "no-store"})


def delete_pair(name, revision):
    root = Path(folder_paths.get_output_directory()).resolve() / "H3" / "Director"
    if folder().resolve() != root or not isinstance(name, str):
        raise ValueError(TEXT["invalidDelete"])
    clip = source(name)
    # Reject aliases, stale selections, incomplete saves and unrelated sidecars.
    if not any(p.name == name for p in root.iterdir()) or str(clip.stat().st_mtime_ns) != revision:
        raise ValueError(TEXT["invalidDelete"])
    side = clip.with_suffix(".json")
    if side.is_symlink() or side.resolve().parent != root:
        raise ValueError(TEXT["invalidDelete"])
    data = record(clip)
    job = job_id(data.get("settings"))
    parts = clip_parts(name)
    # Only a settings file written by Director for this exact clip allows deletion.
    if not job or (parts and parts["suffix"] != "-1080" and parts["job"] != job):
        raise ValueError(TEXT["invalidDelete"])
    clip.unlink()
    side.unlink()


@routes.post(BASE + "/delete")
async def delete_clip(request):
    try:
        local = ipaddress.ip_address(request.remote).is_loopback
    except (TypeError, ValueError):
        local = False
    if not local or request.headers.get("X-Director") != "delete":
        return web.json_response({"error": TEXT["deleteLocal"]}, status=403)
    try:
        data = await request.json()
        if not isinstance(data, dict):
            raise ValueError(TEXT["invalidDelete"])
        await asyncio.to_thread(delete_pair, data.get("file"), data.get("revision"))
    except (OSError, ValueError, RecursionError) as exc:
        return web.json_response({"error": str(exc)}, status=409)
    return web.json_response({"ok": True})


@routes.post(BASE + "/folder")
async def open_folder(request):
    try:
        local = ipaddress.ip_address(request.remote).is_loopback
    except (TypeError, ValueError):
        local = False
    if not local or request.headers.get("X-Director") != "folder":
        return web.json_response({"error": TEXT["localOnly"]}, status=403)
    path = folder()
    path.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        os.startfile(str(path))
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])
    return web.json_response({"ok": True})


@routes.get(BASE + "/progress")
async def progress(request):
    job = request.query.get("id")
    if job in UPSCALE:
        return web.json_response(UPSCALE[job])
    from comfy_execution import progress as state
    registry = getattr(state, "progress_registries", {}).get(job)
    item = registry.nodes.get("13") if registry else None
    if item and item["max"] > 1:
        return web.json_response({"value": item["value"], "max": item["max"]})
    return web.json_response({})


class DetailEngine:
    """One SeedVR2 cache scope per queue job. No shared logging or model overrides."""

    def __init__(self, config, job, report):
        from importlib import import_module
        import comfy.model_management as mm
        self.mm = mm
        self.report = report
        self.config = config
        self.key = "director-" + job
        mm.unload_all_models()
        gc.collect()
        mm.soft_empty_cache()
        package = seed_nodes()[-1].__module__.rsplit(".", 2)[0]
        self.api = import_module(seed_nodes()[-1].__module__)
        self.cache = import_module(package + ".core.model_cache").get_global_cache()
        downloads = import_module(package + ".utils.downloads")
        self.debug = self.api.Debug(enabled=False)
        self.device = mm.get_torch_device()
        free = mm.get_free_memory(self.device) / 2**30
        tile = 1024 if free >= 20 else 768 if free >= 10 else 512
        self.options = [(33, tile)] if free >= 10 else []
        if free >= 10:
            self.options.append((17, tile))
        if tile > 512:
            self.options.append((17, 512))
        self.options.append((5, 512))
        self.config.update(seed=42, attempts=[], initial_free_gib=round(free, 2))
        for name in (config["dit"], config["vae"]):
            mm.throw_exception_if_processing_interrupted()
            path = downloads.find_model_file(name)
            entry = downloads.MODEL_REGISTRY.get(name)
            if (not entry or not Path(path).is_file() or
                    not (downloads.is_file_validated_cached(path) or downloads.validate_file(path, entry.sha256))):
                raise ValueError(TEXT["seedInvalid"].format(file=name))

    def close(self):
        for remove in (self.cache.remove_dit, self.cache.remove_vae):
            remove({"node_id": self.key}, self.debug)
        gc.collect()
        self.mm.soft_empty_cache()

    @property
    def chunk(self):
        return max(17, self.options[0][0])

    def __call__(self, frames, times):
        while self.options:
            batch, tile = self.options[0]
            frames = frames[:self.chunk]
            # Limit uniform padding on the last part to the next 4n+1 boundary.
            batch = min(batch, max(5, 1 + 4*((len(frames)+2)//4)))
            started = perf_counter()
            self.config.update(batch_size=batch, tile_size=tile)
            try:
                return self.run(frames, batch, tile, times)
            except RuntimeError as exc:
                if len(self.options) == 1 or not (self.mm.is_oom(exc) or "out of memory" in str(exc).lower()):
                    raise
                self.config["attempts"].append({"batch": batch, "tile": tile, "result": "oom",
                                                "seconds": round(perf_counter()-started, 3)})
                self.options.pop(0)
            if batch <= 17 and self.options[0] == (17, tile):
                self.options.pop(0)
            # Release the failed traceback and job-local model cache before retrying.
            times.clear()
            self.report("retryMemory", 0)
            self.close()
            self.mm.throw_exception_if_processing_interrupted()

    def run(self, frames, batch, tile, times):
        import numpy as np
        import torch
        api, debug = self.api, self.debug
        check = self.mm.throw_exception_if_processing_interrupted
        check()
        cpu = torch.device("cpu")
        ctx = api.setup_generation_context(dit_device=self.device, vae_device=self.device,
            dit_offload_device=cpu, vae_offload_device=cpu, tensor_offload_device=cpu, debug=debug)
        mark = perf_counter()

        def elapsed(key):
            nonlocal mark
            if self.device.type == "cuda":
                torch.cuda.synchronize(self.device)
            now = perf_counter()
            times[key] = round(now-mark, 3)
            mark = now

        runner = None
        try:
            self.report("prepareAI", 0)
            runner, ctx["cache_context"] = api.prepare_runner(
                dit_model=self.config["dit"], vae_model=self.config["vae"],
                model_dir=api.get_base_cache_dir(), debug=debug, ctx=ctx,
                dit_cache=True, vae_cache=True, dit_id=self.key, vae_id=self.key,
                block_swap_config={"blocks_to_swap":16, "swap_io_components":True, "offload_device":cpu},
                encode_tiled=True, decode_tiled=True, encode_tile_size=(tile,tile),
                decode_tile_size=(tile,tile), encode_tile_overlap=(64,64), decode_tile_overlap=(64,64))
            ctx["text_embeds"] = api.load_text_embeddings(api.script_directory, ctx["dit_device"], ctx["compute_dtype"], debug)
            images = torch.from_numpy(np.stack(frames)).float().div_(255)
            options = dict(batch_size=batch, uniform_batch_size=True, seed=42, temporal_overlap=1 if batch == 5 else 0,
                           resolution=self.config["ai_short_edge"], max_resolution=0)
            images, _ = api.compute_generation_info(ctx=ctx, images=images, debug=debug, **options)

            def stage(name, start, end):
                check()
                self.report(name, start)
                def progress(step, total, *_):
                    check()
                    self.report(name, start + (end-start)*step/max(total,1))
                return progress

            elapsed("prepare")
            ctx = api.encode_all_batches(runner, ctx, images, debug, color_correction="lab",
                                         progress_callback=stage("encodeAI",0.01,0.22), **options)
            elapsed("encode")
            del images
            ctx = api.upscale_all_batches(runner, ctx, debug, cache_model=True,
                                          progress_callback=stage("detailAI",0.22,0.47))
            elapsed("dit")
            ctx = api.decode_all_batches(runner, ctx, debug, cache_model=True,
                                         progress_callback=stage("decodeAI",0.47,0.9))
            elapsed("decode")
            ctx = api.postprocess_all_batches(ctx, debug, color_correction="lab", batch_size=batch,
                temporal_overlap=options["temporal_overlap"], progress_callback=stage("colorAI",0.9,0.95))
            result = ctx["final_video"]
            if len(result) < len(frames):
                raise RuntimeError(TEXT["frameMismatch"])
            converted = [frame[:,:,:3].clamp(0,1).mul(255).round().byte().cpu().numpy()
                    for frame in result[:len(frames)]]
            elapsed("postprocess")
            return converted
        finally:
            if runner is not None:
                api.complete_cleanup(runner=runner, debug=debug, dit_cache=True, vae_cache=True)
            if ctx:
                api.cleanup_text_embeddings(ctx, debug)


OVERLAP = 3
CACHE_LIMIT = 192 * 1024 * 1024


def fingerprint(src):
    st = src.stat()
    return f"{src.name}/{st.st_size}/{st.st_mtime_ns}"


def detail_cache():
    return folder() / ".director-detail.cache"


def cached_source():
    """Index the last silent pass and saved full-strength exports by original."""
    import av
    saved = {}
    cache = detail_cache()
    if cache.is_file() and not cache.is_symlink():
        try:
            with av.open(str(cache)) as video:
                size = "balanced" if video.metadata.get("title") == "balanced" else "full"
                saved[video.metadata.get("comment"), size] = cache
        except (OSError, ValueError):
            pass
    for path in folder().glob("*1080*.mp4"):
        if path.is_symlink() or not path.is_file():
            continue
        up = record(path).get("upscale")
        if (isinstance(up, dict) and (up.get("dit") or up.get("reused"))
                and up.get("strength", 100) == 100 and isinstance(up.get("original"), str)):
            size = "balanced" if up.get("ai_size") == "balanced" else "full"
            saved.setdefault((up["original"], size), path)
    return saved


def inputs(path, info, cached):
    previous = info.get("upscale") or {}
    original = source(previous["source"]) if previous else path
    identity = fingerprint(original)
    if previous.get("original") and previous["original"] != identity:
        raise ValueError(TEXT["noSource"])
    ai = previous.get("method") == "ai" or previous.get("dit")
    size = previous.get("ai_size", "full" if ai else "balanced")
    if ai and previous.get("strength", 100) == 100:
        return original, path, size
    if previous.get("detailFile"):
        try:
            saved = source(previous["detailFile"])
            if fingerprint(saved) == previous.get("detailVersion"):
                return original, saved, size
        except (OSError, ValueError):
            pass
    for candidate in ([size] if ai else ["balanced", "full"]):
        detail = cached.get((identity, candidate))
        if detail:
            return original, detail, candidate
    return original, None, None


def video_track(container, width, height, rate, crf):
    stream = container.add_stream("libx264", rate=rate)
    stream.width, stream.height, stream.pix_fmt = width, height, "yuv420p"
    stream.options = {"crf": str(crf), "preset": "veryfast"}
    return stream


def emit(container, stream, rgb, index):
    import av
    frame = av.VideoFrame.from_ndarray(rgb, format="rgb24")
    frame.pts = index
    for packet in stream.encode(frame):
        container.mux(packet)


def blend_edges(detail, previous):
    import cv2
    from math import cos, pi
    n = len(previous)
    for i, old in enumerate(previous):
        alpha = (1 - cos(pi * (i+1) / (n+1))) / 2
        detail[i] = cv2.addWeighted(old, 1-alpha, detail[i], alpha, 0)


def lanczos(rgb, size, quick):
    try:
        import cv2
    except ImportError:
        from PIL import Image, ImageFilter
        import numpy as np
        image = Image.fromarray(rgb).resize(size, Image.Resampling.LANCZOS)
        if quick:
            image = image.filter(ImageFilter.UnsharpMask(radius=1, percent=12, threshold=2))
        return np.asarray(image)
    result = cv2.resize(rgb, size, interpolation=cv2.INTER_LANCZOS4)
    if quick:
        result = cv2.addWeighted(result, 1.12, cv2.GaussianBlur(result, (5,5), 0.9), -0.12, 0)
    return result


def transcode(src, dest, detail, cache_temp, config, job):
    import av
    import comfy.model_management as mm
    from contextlib import ExitStack
    from itertools import islice
    from math import ceil
    from time import monotonic
    check = mm.throw_exception_if_processing_interrupted
    quick = config["method"] == "quick"
    strength = config["strength"] / 100
    infer = not quick and strength > 0 and detail is None
    with ExitStack() as stack:
        def opened(path, mode):
            return stack.enter_context(av.open(str(path), mode, format="mp4"))
        reader = opened(src,"r")
        video = reader.streams.video[0]
        rate = video.average_rate or 24
        total = video.frames or round(float(video.duration * video.time_base * rate))
        short = min(video.width, video.height)
        if short >= 1080:
            raise ValueError(TEXT["alreadyLarge"])
        width, height = size = tuple(round(n * 540 / short) * 2 for n in (video.width, video.height))
        config.update(width=width, height=height, frames=total, fps=float(rate), part_timings=[],
                      overlap=OVERLAP if infer else 0)
        writer = opened(dest,"w")
        out = video_track(writer,width,height,rate,16)
        audio = reader.streams.audio[0] if reader.streams.audio else None
        copied = writer.add_stream_from_template(audio) if audio is not None else None
        streams = [video,audio] if audio is not None else [video]
        reuse = None
        if detail is not None and not quick and strength > 0:
            stored = opened(detail,"r")
            stream = stored.streams.video[0]
            if (stream.width,stream.height) != size or (stream.frames and stream.frames != total):
                raise ValueError(TEXT["frameMismatch"])
            reuse = stored.decode(video=0)
        cache = None
        if infer and strength < 1:
            cache = opened(cache_temp,"w")
            cache.metadata["title"] = config["ai_size"]
            cache.metadata["comment"] = fingerprint(src)
            track = video_track(cache,width,height,rate,14)

        def originals():
            for packet in reader.demux(streams):
                check()
                if packet.stream.type == "audio":
                    if packet.dts is not None:
                        packet.stream = copied
                        writer.mux(packet)
                else:
                    for frame in packet.decode():
                        yield frame.to_ndarray(format="rgb24")

        original = originals()
        overlap = config["overlap"]
        chunk = 17
        parts = max(1, ceil(total/33))

        def remaining_parts(n):
            # One fewer shared frame at the last join can avoid an entire pass.
            return 1 if n <= chunk else max(2, ceil((n-overlap-int(bool(overlap))) / (chunk-overlap)))
        count = completed = 0
        batch, tail = [], []
        seconds = 0
        started = monotonic()
        part = 1

        def report(stage, fraction):
            check()
            old = UPSCALE.get(job, {})
            value = max(old.get("value",0), round(1000*(part-1+fraction)/parts))
            remaining = None
            if completed and completed < parts:
                remaining = max(0, seconds / completed * (parts-completed) - (monotonic()-started))
            UPSCALE[job] = dict(value=min(value,999), max=1000, stage=stage, part=part, parts=parts,
                                remaining=remaining)

        report("prepareAI" if infer else "reading",0)
        if infer:
            engine = DetailEngine(config, job, report)
            stack.callback(engine.close)
            chunk = engine.chunk
        parts = remaining_parts(total)
        while count < total:
            part = completed + 1
            timing = {}
            started = monotonic()
            read_start = perf_counter()
            report("reading",0)
            batch.extend(islice(original, max(0,chunk-len(batch))))
            if not batch:
                raise RuntimeError(TEXT["frameMismatch"])
            read_time = perf_counter()
            if infer:
                import cv2
                data = engine(batch[:chunk], timing)
                # After an OOM retain every unread frame from the larger read-ahead.
                chunk = engine.chunk
                parts = completed + remaining_parts(total-count)
            length = min(len(batch), chunk)
            last = part == parts
            shared = 0 if last else overlap
            if infer and not last and total-count == 2*chunk-overlap+1:
                shared -= 1
            take = length-shared
            if take <= 0:
                raise RuntimeError(TEXT["frameMismatch"])
            resize_start = perf_counter()
            if infer:
                for j, rgb in enumerate(data):
                    if rgb.shape[:2] != (height,width):
                        data[j] = cv2.resize(rgb,size,interpolation=cv2.INTER_LANCZOS4)
                blend_edges(data,tail)
                tail = data[take:]
                timing["lanczos_and_blend"] = round(perf_counter()-resize_start, 3)
            mix_start = perf_counter()
            for i, rgb in enumerate(batch[:take]):
                check()
                fraction = i/take
                if infer:
                    report("mixing",0.95+0.05*fraction)
                    enhanced = data[i]
                    if cache is not None:
                        emit(cache,track,enhanced,count)
                elif reuse is not None:
                    report("remixing",fraction)
                    item = next(reuse,None)
                    if item is None:
                        raise ValueError(TEXT["frameMismatch"])
                    enhanced = item.to_ndarray(format="rgb24")
                else:
                    report("quickStage",fraction)
                if quick or not strength:
                    mixed = lanczos(rgb,size,quick)
                elif strength == 1:
                    mixed = enhanced
                else:
                    import cv2
                    mixed = cv2.addWeighted(lanczos(rgb,size,False),1-strength,enhanced,strength,0)
                emit(writer,out,mixed,count)
                count += 1
            if infer:
                del data
            batch = batch[take:]
            duration = monotonic()-started
            timing["mix_and_write"] = round(perf_counter()-mix_start, 3)
            timing["read"] = round(read_time-read_start, 3)
            timing["total"] = round(duration, 3)
            config["part_timings"].append(dict(part=part, frames=length, shared_next=shared,
                batch=config.get("batch_size"), tile=config.get("tile_size"), seconds=timing))
            seconds += duration
            completed = part
        config["chunk_frames"] = chunk
        config["phase_seconds"] = {
            key: round(sum(row["seconds"][key] for row in config["part_timings"]), 3)
            for key in timing
        }
        # Drain interleaved audio and detect unexpected trailing frames.
        if next(original,None) is not None or not count or count != total:
            raise RuntimeError(TEXT["frameMismatch"])
        report("writing",1)
        for packet in out.encode():
            writer.mux(packet)
        if cache is not None:
            for packet in track.encode():
                cache.mux(packet)
        check()


def upscale(task):
    import comfy.model_management as mm
    job = str(UUID(task["id"]))
    selected = source(task["file"])
    if task.get("revision") and task["revision"] != str(selected.stat().st_mtime_ns):
        raise ValueError(TEXT["noSource"])
    src, detail, cached_size = inputs(selected, record(selected), cached_source())
    method = task.get("method","ai")
    if method not in ("quick","ai"):
        raise ValueError(TEXT["invalid"])
    strength = min(100,max(0,int(task.get("strength",40)))) if method == "ai" else 0
    config = dict(method=method, strength=strength, source=src.name, original=fingerprint(src))
    if method == "ai":
        size = task.get("ai_size", "balanced")
        if size not in ("balanced", "full"):
            raise ValueError(TEXT["invalid"])
        if strength and task.get("reuse") and cached_size:
            if "ai_size" in task and size != cached_size:
                raise ValueError(TEXT["detailExpired"])
            size = cached_size
        config.update(ai_size=size, ai_short_edge=864 if size == "balanced" else 1080)
    if strength:
        if not task.get("reuse"):
            detail = None
        elif detail is None:
            raise ValueError(TEXT["detailExpired"])
        if detail:
            config.update(reused=True)
            if detail != detail_cache():
                config.update(detailFile=detail.name, detailVersion=fingerprint(detail))
        else:
            models = seed_status()
            if "reason" in models:
                raise ValueError(models["reason"])
            config.update(models)
    dest = folder() / f"H3-{uuid4()}-1080.mp4"
    temp = dest.with_suffix(".partial")
    cache_temp = dest.with_suffix(".detail-partial")
    info = record(src)
    label = clean_label((info.get("settings") or {}).get("clipName"))
    if label:
        # Keep the number of "name 2.mp4", then mark the copy.
        label = (src.stem if re.fullmatch(re.escape(label) + r"(?: \d+)?", src.stem) else label) + " 1080p"
    try:
        started = perf_counter()
        transcode(src,temp,detail,cache_temp,config,job)
        config["total_seconds"] = round(perf_counter()-started, 3)
        mm.throw_exception_if_processing_interrupted()
        if cache_temp.is_file() and cache_temp.stat().st_size <= CACHE_LIMIT:
            cache_temp.replace(detail_cache())
        mm.throw_exception_if_processing_interrupted()
        data = {"version":1,"settings":info.get("settings"),"prompt":info.get("prompt"),"upscale":config}
        if info.get("joined"):
            data["joined"] = info["joined"]
        dest = publish(temp, dest.stem, label, data)
        return {"ui":{"director_file":[dest.name]},"result":()}
    finally:
        UPSCALE.pop(job,None)
        for path in (temp,cache_temp):
            path.unlink(missing_ok=True)
