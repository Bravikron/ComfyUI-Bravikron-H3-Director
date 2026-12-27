"""Bravikron H3 Director launcher and post-save settings archive."""
import asyncio
import json
import re
from pathlib import Path
from uuid import UUID

from aiohttp import web
import folder_paths
from server import PromptServer
from . import director_media, director_downloads

WEB_DIRECTORY = "./web"
TEXT = json.loads((Path(__file__).parent / "web/en.json").read_text(encoding="utf-8"))


class BravikronH3Director:
    CATEGORY = "Bravikron"
    FUNCTION = "archive"
    OUTPUT_NODE = True
    RETURN_TYPES = ()
    DESCRIPTION = TEXT["help"]

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {},
            "optional": {"video": ("VIDEO", {"forceInput": True})},
            "hidden": {"prompt": "PROMPT", "extra_pnginfo": "EXTRA_PNGINFO"},
        }

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        # A queued export has only hidden inputs. Never reuse a previous result.
        return float("nan")

    def archive(self, video=None, prompt=None, extra_pnginfo=None):
        task = (extra_pnginfo or {}).get("h3_upscale")
        if video is None and task:
            return director_media.upscale(task)
        # The visible launcher has no connections. Only the submitted graph
        # connects the native SaveVideo output, after the MP4 has been closed.
        if video is None:
            return ()
        settings = (extra_pnginfo or {}).get("h3_director")
        if not settings:
            raise ValueError(TEXT["noSettings"])
        job = str(UUID(settings["id"]))
        folder = Path(folder_paths.get_output_directory()) / "H3" / "Director"
        clips = list(folder.glob(f"H3-{job}_[0-9]*_.mp4"))
        if len(clips) != 1:
            raise RuntimeError(TEXT["noClip"].format(id=job))
        clip = clips[0]
        record = {"version": 1, "file": clip.name, "settings": settings, "prompt": prompt}
        data = json.dumps(record, ensure_ascii=False, indent=2)
        with clip.with_suffix(".json").open("x", encoding="utf-8") as stream:
            stream.write(data)
        return {"ui": {"director_file": [clip.name]}, "result": ()}


NODE_CLASS_MAPPINGS = {"BravikronH3Director": BravikronH3Director}
NODE_DISPLAY_NAME_MAPPINGS = {"BravikronH3Director": TEXT["title"]}



# Inspect only the bounded JSON header. Never deserialize model weights.
def _foreign_layers(filename):
    if not filename.lower().endswith(".safetensors"):
        return False
    if filename not in folder_paths.get_filename_list("loras"):
        return False
    path = folder_paths.get_full_path("loras", filename)
    if not path:
        return False
    try:
        with open(path, "rb") as stream:
            size = int.from_bytes(stream.read(8), "little")
            if not 2 <= size <= 16 * 1024 * 1024:
                return False
            header = json.loads(stream.read(size))
        if not isinstance(header, dict):
            return False
        keys = [key.lower() for key in header if key != "__metadata__"]
        # Ambiguous, mixed and partial adapters should stay silent.
        if any(re.search(r"(?:token_refiner\.blocks|blocks\.\d+\.attn\.(?:qkv_proj|out_proj|gate))\.", k)
               for k in keys):
            return False
        foreign = re.compile(
            r"(?:^|\.)(?:double_blocks\.\d+\.(?:img|txt)_(?:attn|mlp)|"
            r"(?:down_blocks|up_blocks)\.\d+\.attentions|"
            r"transformer_blocks\.\d+\.attn1?\.add_[qkv]_proj|"
            r"context_refiner\.\d+\.attention\.to_[qkv]|"
            r"layers\.\d+\.proj\.ffn_(?:up|down)|"
            r"blocks\.\d+\.cross_attn\.[qkv])(?:\.|$)"
        )
        return any(foreign.search(k) for k in keys)
    except (OSError, ValueError, RecursionError):
        return False


@PromptServer.instance.routes.get("/bravikron/h3-director/lora")
async def inspect_lora(request):
    name = request.query.get("file", "")
    return web.json_response({"foreign": await asyncio.to_thread(_foreign_layers, name)})


