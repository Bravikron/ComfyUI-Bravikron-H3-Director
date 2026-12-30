"""Local-only adapters for Director's optional text writer."""
import asyncio
import base64
import io
import re
from pathlib import Path
from uuid import UUID

import aiohttp
from aiohttp import web
import folder_paths
from PIL import Image, ImageOps

from .director_downloads import local, routes
from .director_writer import encoder

BASE = "/bravikron/h3-director/writer"
PORTS = {"Ollama": 11434, "LM Studio": 1234}
active = {}


async def call(client, provider, path, body=None, timeout=4):
    url = f"http://127.0.0.1:{PORTS[provider]}{path}"
    async with client.request("GET" if body is None else "POST", url, json=body,
                              allow_redirects=False, timeout=aiohttp.ClientTimeout(total=timeout)) as response:
        if response.status != 200:
            raise ValueError(f"{provider} returned HTTP {response.status}.")
        return await response.json(content_type=None)


async def discover(client, provider, wanted=None):
    if provider == "LM Studio":
        data = await call(client, provider, "/api/v1/models")
        return [dict(provider=provider, name=m["key"], vision=bool(m.get("capabilities", {}).get("vision")),
                     instances=[i["id"] for i in m.get("loaded_instances", [])])
                for m in data["models"] if m.get("type") == "llm" and (not wanted or m["key"] == wanted)]
    data = await call(client, provider, "/api/tags")
    result = []
    for model in data["models"]:
        name = model["name"]
        if (wanted and name != wanted) or "cloud" in name.lower() or model.get("remote_host"):
            continue
        info = await call(client, provider, "/api/show", {"model": name})
        caps = info.get("capabilities", [])
        if info.get("remote_host") or info.get("remote_model") or "completion" not in caps:
            continue
        result.append(dict(provider=provider, name=name, vision="vision" in caps))
    return result


@routes.get(BASE)
async def models(request):
    items = [dict(provider="ComfyUI", name=name, vision=encoder(name))
             for name in folder_paths.get_filename_list("text_encoders") if encoder(name) is not None]
    if local(request, "writer"):
        async with aiohttp.ClientSession(trust_env=False) as client:
            results = await asyncio.gather(*(asyncio.wait_for(discover(client, p), 4) for p in PORTS),
                                           return_exceptions=True)
            for rows in results:
                if isinstance(rows, list):
                    items.extend(rows)
    return web.json_response(items)


def photo(name):
    if not re.fullmatch(r"H3Director/[a-zA-Z0-9_-]+\.(?:png|webp|jpe?g)", name, re.I):
        raise ValueError("Invalid Director photo.")
    root = Path(folder_paths.get_input_directory())
    path = root / name
    if path.resolve().parent != root.resolve() / "H3Director":
        raise ValueError("Invalid photo folder.")
    with Image.open(path) as image:
        image.thumbnail((1280, 1280))
        data = io.BytesIO()
        ImageOps.exif_transpose(image).convert("RGB").save(data, "JPEG", quality=94)
        return base64.b64encode(data.getvalue()).decode("ascii")


async def generate(client, data):
    provider, name = data["provider"], data["model"]
    if (provider not in PORTS or not isinstance(name, str) or not name
            or not isinstance(data["prompt"], str) or not isinstance(data["images"], list)
            or len(data["images"]) > 2):
        raise ValueError("Invalid writer request.")
    matches = await discover(client, provider, name)
    if not matches:
        raise ValueError("Local model unavailable.")
    if data["images"] and not matches[0]["vision"]:
        raise ValueError("This model only supports text.")
    images = [await asyncio.to_thread(photo, f) for f in data["images"]]
    prompt = data["prompt"]
    options = dict(temperature=0.3, repeat_penalty=1.0, seed=int(data["seed"]))
    if provider == "Ollama":
        message = dict(role="user", content=prompt, images=images)
        body = dict(model=name, messages=[message], stream=False, think=False, keep_alive=0,
                    options=dict(**options, num_predict=512))
        try:
            answer = await call(client, provider, "/api/chat", body, 300)
            return answer["message"]["content"]
        except (asyncio.CancelledError, aiohttp.ClientError, TimeoutError):
            await call(client, provider, "/api/generate", dict(model=name, keep_alive=0, stream=False), 30)
            raise
    content = [dict(type="image_url", image_url={"url": "data:image/jpeg;base64,"+i}) for i in images]
    content.append(dict(type="text", text=prompt))
    instances = matches[0]["instances"]
    if len(instances) > 1:
        raise ValueError("Choose a model with a single loaded instance.")
    body = dict(model=instances[0] if instances else name, messages=[dict(role="user", content=content)],
                stream=False, max_tokens=512, **options)
    try:
        answer = await call(client, provider, "/v1/chat/completions", body, 300)
        return answer["choices"][0]["message"]["content"]
    finally:
        if not instances:
            current = await discover(client, provider, name)
            instances = current[0]["instances"] if current else []
        if len(instances) == 1:
            await call(client, provider, "/api/v1/models/unload", {"instance_id": instances[0]}, 30)


@routes.post(BASE)
async def write(request):
    if not local(request, "writer"):
        raise web.HTTPForbidden()
    data = await request.json()
    key = UUID(data["id"])
    if data.get("cancel"):
        task = active.get(key)
        if task:
            task.cancel()
        return web.json_response({})
    if active:
        return web.json_response({"error": "The local writer is busy."}, status=409)
    async with aiohttp.ClientSession(trust_env=False) as client:
        active[key] = asyncio.create_task(generate(client, data))
        try:
            return web.json_response({"text": await active[key]})
        except asyncio.CancelledError:
            return web.json_response({"error": "Cancelled."})
        except (ValueError, aiohttp.ClientError, TimeoutError, OSError, KeyError, TypeError) as exc:
            return web.json_response({"error": str(exc) or "Local model did not respond."}, status=400)
        finally:
            active.pop(key, None)
