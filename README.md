# Bravikron H3 Director · 0.10.0 beta

[![Orange robot holding a sign that says Bravikron H3 Director](web/cover.jpg)](https://bravikron.com/h3-director/)

[Watch the demo](https://bravikron.com/h3-director/) · [See it on Civitai](https://civitai.com/models/3096020/bravikron-h3-director)

Demo clip made with AI: MiniMax H3 in Bravikron H3 Director.

Make a short video with sound in ComfyUI from a photo and a description, or from text alone.

![Director with a first photo and a close-up of a man holding a blue mug at 4 seconds](web/director.png)

**Before you download** — The [MiniMax H3 Community License](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) excludes the EU, the UK, South Korea and the US. If you are in one of these regions, [request permission from MiniMax](https://platform.minimax.io/h3-license) before use.

## Your first video in 5 steps

1. Put ComfyUI-Bravikron-H3-Director in ComfyUI/custom_nodes. Restart ComfyUI. Open Bravikron H3 Director from ComfyUI Templates, or double-click the canvas and search for the Bravikron H3 Director node. You can also drag example_workflows/Bravikron H3 Director.json onto the canvas. Click Open Director.
2. Open More → Models. Click Download all missing, review the files and click Confirm download. Wait for Ready to use.
3. Click Photo (optional) and choose a photo.
4. In Action, describe what happens.
5. Click Make.

### Install with Git

For step 1, open a terminal in `ComfyUI/custom_nodes` and run this command once.

```sh
git clone https://github.com/Bravikron/ComfyUI-Bravikron-H3-Director
```

Restart ComfyUI and continue with step 1 from the canvas.

## What you need

Making clips and Quick upscale need no other custom nodes. Only AI detail needs SeedVR2.

We recommend 32 GB RAM. This is the computer we tested. We have not measured the minimum requirements.

| Part | Tested setup |
| --- | --- |
| Graphics card | NVIDIA GeForce RTX 5060 Ti with 16 GB of video memory |
| System memory | 32 GB RAM |
| Disk space | About 39 GB for all H3 files, or 43 GB with SeedVR2. Leave extra space for clips. |
| ComfyUI | 0.48.2 with built-in MiniMax H3 support |

Open ComfyUI on the same computer using `localhost` or `127.0.0.1` to download models. If only one file is missing, click **Download**. If all files are present, skip step 2.

## Which mode should I choose?

These are measured times on the RTX 5060 Ti 16 GB. The clips used different sizes and lengths.

| Mode | When to use it | Photo test | Time |
| --- | --- | --- | --- |
| Fast | Try a short idea. | 9:16 Small, 3 s | 67 s |
| Pika | Try a five-second shot before Quality. | 9:16 Medium, 5 s | 165–168 s |
| Quality | Give the shot more steps. | 9:16 Medium, 5 s | 474 s |

To try a Fast or Pika clip again with the same seed, click **Same in Quality**.

## How to write Action

Describe one shot in the order you want it to happen. Three or four actions are enough for five seconds. The model may draw anything you mention, even something you ask it to leave out.

**A person**

```text
A woman looks up from a book, turns to the window and smiles. The camera stays still.
```

**A moving camera**

```text
A yellow tram rounds a corner and slows to a stop. The camera moves closer as the doors open.
```

**A line of dialogue**

```text
A man opens the door and looks at the camera. [line] He waves us inside.
```

For the last example, enter `Come on in!` in **Dialogue (optional)**. Click **+ [line]** to place the dialogue at the cursor. Without `[line]`, the dialogue goes at the end.

## More ways to make a clip

Click New clip to clear the shot without changing your models, presets, clips or queue, then click Undo within 10 seconds to bring it back.

### Photo or text only

Click **Photo (optional)** to choose an image. The preview shows the center crop for your format. For text only, leave the photo empty or click **Remove photo**.

### Last frame

Start with a photo. Open **Last frame (optional)** and click **Add photo** to guide the ending, or **Same as first** to aim for the starting image again.

### Timed photos

Open **Add a photo at a moment** below the first photo. Click **Add photo** up to three times. Change the time in seconds, click a thumbnail to replace it, or click **Remove**. You can leave the first photo empty. **Use settings** and **Variations** keep timed photos. Presets skip them.

Start with a photo of a man facing the camera. At 4 s, add a close-up of him smiling with a blue mug. In **Action**, describe the movement between the two photos.

> He picks up a blue mug, raises it to his chin, turns his head and smiles while the camera slowly moves in.

### LoRA

A LoRA is an extra model that can guide a style or character. In **More**, click **+ Add LoRA**, choose a file and start with strength 1. If it needs a **Trigger word**, enter it once and Director will add it to the description.

### Presets

In **More**, enter a **Preset name** and click **Save preset**. Choose it from **Saved presets** and click **Load preset** to bring back your settings and LoRAs. Photos and text stay out of the preset.

### Variations

In **More**, choose 1, 2 or 4 under **Variations**. Click **Lock** to keep the seed. A 🔒 appears next to the number. Click **Unlock** to release it. With 2 or 4 clips, all seeds are new unless you lock the seed for the first clip. **Stop** stops the current clip and removes the remaining clips in its group.

### Upscale

Select a clip and click **Upscale** to save a new copy with sound and a 1080-pixel short edge. Pick **Quick** for a simple resize or **AI detail** for SeedVR2, then click **Start upscale**. For AI, start with **Balanced** and **Strength** at 40%.

| AI size | What happens |
| --- | --- |
| Balanced | SeedVR2 works at 864 pixels on the short edge, then Lanczos takes it to 1080. |
| Full | SeedVR2 works at 1080 pixels on the short edge. |

If needed, install [SeedVR2](https://github.com/numz/ComfyUI-SeedVR2_VideoUpscaler#installation) through ComfyUI Manager and restart ComfyUI. Download its models in **Upscale**.

To change the mix, select the AI clip and click **Adjust strength**. If **Reuse saved AI detail** appears, leave it checked to skip another AI pass. Keep the original clip.

### Find your clips

Click a thumbnail to play it. **Use settings** brings back the shot, and **Open folder** shows the MP4 and JSON files in `output/H3/Director`. Keep your original images in `input/H3Director` so Director can load them again.

## Something went wrong

| Problem | What to try |
| --- | --- |
| The node is red. | Check that the folder contains `__init__.py` directly inside it. Fully stop ComfyUI and start it again. Refreshing the page alone will not load the node. |
| A model is missing. | Open **More → Models**. Click **Download** or select the file you already have. For SeedVR2, open **Upscale**. |
| I ran out of GPU memory. | Try **Small** and **3 s**. Close other apps that use the GPU. For upscaling, try **Quick**. |
| My clip takes too long. | Try **Fast**, **Small** and **3 s**. Set **Variations** to 1. |
| The face changes. | Try a clear photo of one face. Keep the shot short and describe small movements. |

## What we tested

The three photo tests are in the mode table. We also tested these tasks on the same card.

| Task | Time |
| --- | --- |
| Pika, text only, 9:16 Medium, 5 s | 152 s |
| Pika, first and last frame, 16:9 Medium, 7 s, with dialogue | 298 s |
| Variations, 2 clips, Pika, text only, 9:16 Medium, 5 s each | 156 s and 139 s |
| Pika, text only, 9:16 Medium, 5 s with one H3 style LoRA at strength 1.1 and a trigger word | 156 s |
| Quick upscale with all other custom nodes disabled | 3 s |
| Quick to 1080p, 124 frames | 6 s |
| AI detail, Balanced, 576 × 1024 to 1080 × 1920, 124 frames in four overlapping parts of 33 | 332 s |
| AI detail, Balanced, 1024 × 576 to 1920 × 1080, 175 frames | 599 s |
| Earlier SeedVR2 version, same size and frame count | 667 s |
| Adjust strength with saved detail | 6 s |

We disabled all other custom nodes for the style LoRA test and the 3 s Quick upscale test. We saw no slowdown with that LoRA.

Both Pika variations appeared in the queue and in Recent clips in order. We saw no visible joins in the Balanced test. We also downloaded a model and saw **Ready to use** without restarting ComfyUI.

### Lower GPU memory simulation

We used one RTX 5060 Ti 16 GB with 32 GB RAM. We repeated the same shot with the same seed. These results apply only to Pika, Medium, 5 s, text only.

| GPU memory available to ComfyUI | Time |
| --- | --- |
| No extra limit | 155 s |
| About 12 GB, simulated | 158 s |
| About 8 GB, simulated | 168 s |

All three runs produced identical pictures. We used `--vram-headroom` to leave more GPU memory free. We did not test physical 8 GB or 12 GB cards. They may be slower.

In **More → Your GPU**, the 8 GB and 12 GB profiles offer the same sizes and lengths as 16 GB. Choosing a profile does not set a memory limit.

**Still untested by us** — Cards with 24 GB or more, XL, Expert and Full AI upscaling.

## Changelog

### 0.10.0

- Add up to three photos at chosen times, with or without a first photo.
- **Last frame** moved from **More** to just below the first photo.

### 0.9.1

- Set an optional **Clip name** under the photo. The file is saved as `name.mp4`, then `name 2.mp4`. Upscaled copies become `name 1080p.mp4`.
- Recent clips show the name.
- Director remembers completed clip sizes and warns less often on 32 GB cards.
- A short hint explains the selected mode.

## Licenses

To report misuse of this tool, write to support@bravikron.com.

- **Node code.** [MIT License](LICENSE). Copyright (c) 2026 Bravikron.
- **Workflow files.** The ready-made workflow is free to use, including for commercial work. Please do not sell the workflow file itself or put it behind a paywall. This applies to our other Bravikron workflows too.
- **Your clips.** Bravikron claims no rights to your clips. MiniMax also claims no rights to your outputs. You are responsible for how you use them under the [MiniMax H3 license](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE), including its regional limits.
- **Models.** The package contains no model weights. Each download has its own terms. Check the license for any extra LoRA you add.

| Download | License listed for the download |
| --- | --- |
| [MiniMax H3 FL2VA](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/diffusion_models/minimax_h3_fl2va_pruned_w6a8.safetensors) | [MiniMax H3 Community](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) |
| [Turbo LoRA for Fast](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors) | [MiniMax H3 Community](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) |
| [Pika H3 Flex LoRA](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/loras/pika_h3_flex_fl2va_v1_bf16.safetensors) | [MiniMax H3 Community](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) |
| [Qwen3-VL 32B text encoder for H3](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors) | [MiniMax H3 Community](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) |
| [MiniMax H3 audio VAE](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/vae/minimax_h3_audio_vae_fp32.safetensors) | [MiniMax H3 Community](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) |
| [MiniMax H3 video VAE](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/vae/minimax_h3_video_vae_int8_convrot.safetensors) | [MiniMax H3 Community](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) |
| [SeedVR2 VAE](https://huggingface.co/numz/SeedVR2_comfyUI/blob/09ced71023636e9bc8cdf9cdecfb2625d1e691e8/ema_vae_fp16.safetensors) | [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) |
| [SeedVR2 3B FP8](https://huggingface.co/numz/SeedVR2_comfyUI/blob/09ced71023636e9bc8cdf9cdecfb2625d1e691e8/seedvr2_ema_3b_fp8_e4m3fn.safetensors) | [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) |

The [Comfy-Org package](https://huggingface.co/Comfy-Org/MiniMax-H3) lists the H3 license for its files. The text encoder comes from a [Qwen conversion](https://huggingface.co/cybermotaz/Qwen3-VL-32B-Instruct-NVFP4) marked Qwen. The [original Qwen3-VL model](https://huggingface.co/Qwen/Qwen3-VL-32B-Instruct) lists Apache 2.0.
