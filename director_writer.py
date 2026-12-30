"""One queued call to ComfyUI's Generate Text, with a request-scoped CLIP."""
import re
from pathlib import Path

import folder_paths


def encoder(name):
    key = re.sub(r"[^a-z0-9]", "", Path(name).stem.lower())
    if not name.lower().endswith(".safetensors") or "minimax" in key:
        return None
    if re.search(r"qwen3vl(?:2|4|8)b|qwen35(?:08|2|4|9|27)b|gemma4(?:e2|e4|12|31)b|gemma3(?:4|12)b", key):
        return True
    if re.search(r"qwen3(?:4|8)b|gptoss20b", key):
        return False
    return None


class BravikronH3Writer:
    CATEGORY = "Bravikron"
    FUNCTION = "write"
    OUTPUT_NODE = True
    RETURN_TYPES = ()
    DESCRIPTION = "Write with AI in Director using ComfyUI Generate Text."

    @classmethod
    def INPUT_TYPES(cls):
        models = [f for f in folder_paths.get_filename_list("text_encoders") if encoder(f) is not None]
        return {"required": {"model": (models,), "prompt": ("STRING", {"multiline": True}),
                             "seed": ("INT", {"min": 0, "max": 4294967295, "default": 0})},
                "optional": {"first": ("IMAGE",), "last": ("IMAGE",)}}

    def write(self, model, prompt, seed, first=None, last=None):
        import nodes
        import comfy.model_management as mm
        from comfy_extras.nodes_textgen import TextGenerateV2

        if encoder(model) is None or model not in folder_paths.get_filename_list("text_encoders"):
            raise ValueError("Choose an installed text model.")
        images = {f"image{i}": value[:1] for i, value in enumerate((first, last), 1) if value is not None}
        if images and not encoder(model):
            raise ValueError("This model only supports text.")
        sampling = dict(sampling_mode="on", temperature=0.3, repetition_penalty=1.0, seed=seed)
        # Keep the loader out of the workflow cache. Release only this writer's model,
        # including on an interrupt or a generation error.
        clip, = nodes.CLIPLoader().load_clip(model, "stable_diffusion")
        try:
            result = TextGenerateV2.execute(clip=clip, prompt=prompt, max_length=512,
                                            sampling_mode=sampling, images=images, thinking=False)
            return {"ui": {"director_action": [result.result[0]]}, "result": ()}
        finally:
            mm.unload_model_and_clones(clip.patcher)
            mm.soft_empty_cache()
