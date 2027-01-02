# Bravikron H3 Director · 0.14.0 beta

## What's new in 0.14.0 beta

- Continue now carries motion and sound across the cut. A sentence can start in one clip and finish in the next.
- Redo tries a shot again from the same start. Thanks to realbosrat for the idea!
- Minimize keeps Director running while you work in ComfyUI.
- Load clip brings back any older shot from its MP4 or JSON file. You can also drop the file into Director.
- Join keeps the new frames and smooths small brightness changes at the cut.

## About Director

**Director is free and always will be.**

Top pick in Zhenzhen's AI Radar, MiniMax H3 report, 30 December 2026 (version 0.12.0).

Use **ComfyUI 0.48.2** (the version we tested) or a newer version with built-in MiniMax H3 support. Allow about **39 GB of free disk space** for the models, or **43 GB with SeedVR2**. Leave extra room for your clips.

[![Small rusty yellow robot running toward six glowing doors, with the title Bravikron H3 Director](web/cover.jpg)](https://bravikron.com/h3-director/)

[Watch the music video](https://youtu.be/r0-75bjBQA0)

Every shot made with Director on one RTX 5060 Ti 16 GB. Music made with ACE-Step 1.5.

[Watch on YouTube](https://youtu.be/pzSDDa9tiBQ) · [Watch the demo](https://bravikron.com/h3-director/) · [See it on Civitai](https://civitai.com/models/3096020/bravikron-h3-director)

Demo clip made with AI: MiniMax H3 in Bravikron H3 Director.

Make a short video with sound in ComfyUI from a photo and a description, or from text alone.

![Director with a first photo and a close-up of a man holding a blue mug at 4 seconds](web/director.png)

**Before you download** — The [MiniMax H3 Community License](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) excludes the EU, the UK, South Korea and the US. If you are in one of these regions, [request permission from MiniMax](https://platform.minimax.io/h3-license) before use.

## Install Director

Install ComfyUI first. Choose one method to install Director.

- **ZIP** — Open [GitHub Releases](https://github.com/Bravikron/ComfyUI-Bravikron-H3-Director/releases). Under **Assets**, download `Bravikron-H3-Director-<version>.zip`. Unzip it into `ComfyUI/custom_nodes`.
- **Git** — Install Git first. Open a terminal in `ComfyUI/custom_nodes` and run `git clone https://github.com/Bravikron/ComfyUI-Bravikron-H3-Director`.

Inside ComfyUI, check that this file exists at `custom_nodes/ComfyUI-Bravikron-H3-Director/__init__.py`. If `ComfyUI-Bravikron-H3-Director` is inside another folder after extraction, move the inner folder directly into `custom_nodes`.

## Your first clip with Pika in 6 steps

1. Restart ComfyUI. In **Templates**, find **Bravikron H3 Director** and open it. If missing, drag `example_workflows/Bravikron H3 Director.json` onto the canvas. Click **Open Director**.
2. Open **More → Models**. Click **Download all missing** for H3. If only one file is missing, click Download. Review the files, read the license, tick the box and click **Confirm download**. Wait for **Ready to use**. Restart ComfyUI if asked.
3. Choose **Pika** for most shots. Pick a size and length.
4. Add a first photo or leave **Photo** empty.
5. Describe the action in **Action**. Or click **Write with AI**, enter an idea, click **Write**, edit the text and click **Use**.
6. Click **Make**.

**Download all missing** in Models covers only H3. Download Qwen3-VL 4B (5.2 GB) separately in **More → Models** for Write with AI. SeedVR2 downloads are separate in **Upscale**.

Click **Minimize** (−) to work in ComfyUI while Director keeps your draft and scroll position. Queued clips, renders, downloads and Write with AI keep running. Click **Director** near the bottom left to reopen the window. The button shows progress, then Ready after the last variation or Error if a clip fails. Stopping a clip or reopening the window clears the message.

### Five useful terms

- A **node** is a box on the ComfyUI canvas that performs a task.
- A **seed** is the number that sets the random starting point for a clip.
- A **LoRA** is a small add-on model that can guide the look of a scene or character.
- **Pika** is Director’s default mode and uses a LoRA to make a clip in six steps.
- **ComfyUI Manager** is a tool for installing and updating custom nodes.

## Update

Stop ComfyUI before updating. Use the same method you used to install Director.

**ZIP** — Download the new release and unzip it. Move the old Director folder out of `ComfyUI/custom_nodes` before putting the new one there. Keep only one copy in `custom_nodes`.

**Git** — Open a terminal in the installed Director folder and run `git pull`.

Your clips stay in `output/H3/Director`. Photos stay in `input/H3Director`, and models stay in your ComfyUI model folders. Presets stay in the same browser profile at the same ComfyUI address. Keep the browser’s site data.

After updating, restart ComfyUI and press Ctrl+F5.

## What you need

Making clips and Quick upscale need no other custom nodes. Only AI detail needs SeedVR2.

We recommend 32 GB RAM. This is the computer we tested. We have not measured the minimum requirements.

| Part | Tested setup |
| --- | --- |
| Graphics card | NVIDIA GeForce RTX 5060 Ti with 16 GB of video memory |
| System memory | 32 GB RAM |
| Disk space | About 39 GB for all H3 files, or 43 GB with SeedVR2. Leave extra space for clips. |
| ComfyUI | 0.48.2 with built-in MiniMax H3 support |

Open ComfyUI on the same computer using `localhost` or `127.0.0.1` to download models. If all H3 files are present, skip step 2.

## Which mode should I choose?

These are measured times on the RTX 5060 Ti 16 GB. The tests used different sizes and lengths, so you cannot compare all three times directly.

| Mode | When to use it | Photo test | Time |
| --- | --- | --- | --- |
| Fast | Try a short idea. | 9:16 Small, 3 s | 67 s |
| Pika | Good for most shots. | 9:16 Medium, 5 s | 165–168 s |
| Quality | Give the shot more steps. | 9:16 Medium, 5 s | 474 s |

To try a Fast or Pika clip again with the same seed, click **Same in Quality**.

## How to write Action

Describe one shot in the order you want it to happen. Three or four actions are enough for five seconds. The model may draw anything you mention, even something you ask it to leave out.

Use strong, specific verbs. Save “slowly” and “gently” for slow movement. For a normal pace, try “real-time, natural speed”.

- **Before** — The robot slowly turns and gently moves the lever.
- **After** — The robot pivots and pulls the lever down at real-time, natural speed.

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

For the last example, enter `Come on in!` in **Dialogue (optional)**. Click **+ [line]** to place the dialogue at the cursor. Without `[line]`, the dialogue goes at the end. Without a recording, leave **Dialogue (optional)** and **Background sound (optional)** empty for a clip with no speech and a quiet, natural background. In our tests, the clips were nearly silent with no random talking.

## More ways to make a clip

Click **Write with AI**. Enter an idea in any language, click **Write**, edit the English description and click **Use**. **Undo** restores your previous Action. **Try again** changes the seed. Director sends the first and last photos to vision models. Text-only models get just the instructions and idea.

Director remembers your model in this browser and selects it again when available. Add extra guidance under **Your own instructions**. To edit the main template, open **Advanced**. **Restore instructions** brings back the latest built-in template and keeps your extra guidance. **Reset** under **Your own instructions** restores the template and clears the extra guidance. Updates preserve your edits and extra guidance.

If your saved model is unavailable or you haven’t chosen one yet, Director selects Qwen3-VL 4B through ComfyUI Generate Text when installed, or the first available model. Download the optional model in **Models**. When using ComfyUI locally you can also choose a local Ollama (127.0.0.1:11434) or LM Studio (127.0.0.1:1234) model. Director requests model unloading after writing. No API key is needed.

**Testing note:** We tested Ollama and LM Studio with simulated API responses only. We have not tested either integration against a running local server.

An Action with all three H3 headings (`integrated_multimodal_description`, `overall_soundscape`, `non_diegetic_music`) goes directly to H3. Dialogue and Background sound fields are ignored in this case.

**Connected text.** Connect a text output to Director’s **prompt** input on the main graph. Open Director and click **Get text** beside **Action** when the ComfyUI queue is empty. Only the connected text chain runs. **Cancel** stops this request. ComfyUI may reuse cached text, so change the seed in the LLM node for a new variation.

The usual **Run** still opens Director with the connected text. Both methods ask before replacing different text in **Action**. Edit it and click **Make** when you are ready to generate video.

**Background sound (optional).** Describe the sounds around the scene, such as rain on a window. For a standard Action without a recording, blank Background sound means “Natural ambient sound”, not silence. Blank Dialogue asks for no speech.

**Continue** uses the last 22 frames and their sound to start a separate clip. Continue takes longer than a regular clip because it also generates the frames shared by both clips. Director trims that opening and the extra frames at the end. A 124-frame clip takes 158 frames to generate. The duration and timed photos refer to the saved clip. Progress shows the number of frames generated.

If the previous clip has dialogue and ends with sound, check the field above Dialogue. Director suggests the last two words when the ending is close in volume to the loudest parts of the clip. Quieter background sound leaves the field empty. Add, edit or clear the words you hear, then type the new line in Dialogue. Director marks a silent opening automatically.

Director uses the starting photo alone if the internal length would exceed 345 frames, you change the start, set an ending, add a recording, use a complete H3 prompt or the source becomes unavailable. Keep the saved start photo for this fallback.

Redo in Recent clips makes one more attempt with the same settings and starting point. Lock keeps the seed. Otherwise Director picks a new one. The original clip stays in the library.

Join keeps all frames from trimmed continuations. It still checks older continuations for repeated frames.

Select a continuation and choose **Join** to save the whole chain through that clip as a new MP4. To make a 1080p copy, select the joined video and choose Upscale → Quick. Keep each original and its JSON file together. All clips must have the same dimensions and frame rate. Older clips need a saved link to their predecessor. Join smooths color and audio transitions, but changes in motion or speech may still be noticeable.

Shorten still pause is off by default. Turn it on next to Join to remove up to one second of still, silent footage per join. Director checks each side separately and aims to keep about 0.4 seconds of pause. The message below the player shows the total removed, excluding repeated first frames.

Click New clip to clear the shot without changing your models, presets, clips or queue, then click Undo within 10 seconds to bring it back.

### Your own audio

Click **+ Audio (optional)** below Dialogue and choose a WAV, MP3, M4A or FLAC file. Listen to the preview and check the time. Director adds silence after a short recording. For a longer one, it shows how much will play. The original file stays unchanged.

For speech, try `He speaks to the camera.` in **Action**. You can leave **Dialogue (optional)** blank or write the words you hear. The lips follow the recording, but the timing and pauses can be imperfect. Your recording replaces **Background sound (optional)**.

Keep the uploaded copy in `input/audio` so **Use settings** can load it again. **Continue** clears the recording. Only use voices and music you have the right to use.

### Photo or text only

Click **Photo (optional)** to choose an image. The preview shows the center crop for your format. For text only, leave the photo empty or click **Remove photo**.

### Last frame

Last frame only appears after you add a first photo. Timed photos alone do not enable it. Removing the first photo also clears the last frame. Open **Last frame (optional)** and click **Add photo** to guide the ending, or **Same as first** to aim for the starting image again.

### Timed photos

Open **Add a photo at a moment** below the first photo. Click **Add photo** up to three times. Change the time in seconds, click a thumbnail to replace it, or click **Remove**. You can leave the first photo empty. **Use settings** and **Variations** keep timed photos. Presets skip them.

Start with a photo of a man facing the camera. At 4 s, add a close-up of him smiling with a blue mug. In **Action**, describe the movement between the two photos.

> He picks up a blue mug, raises it to his chin, turns his head and smiles while the camera slowly moves in.

### LoRA

In **More**, click **+ Add LoRA**, choose a file and start with strength 1. If it needs a **Trigger word**, enter it once and Director will add it to the description.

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

If needed, install [SeedVR2](https://github.com/numz/ComfyUI-SeedVR2_VideoUpscaler#-installation) through ComfyUI Manager and restart ComfyUI. Download its models in **Upscale**.

To change the mix, select the AI clip and click **Adjust strength**. If **Reuse saved AI detail** appears, leave it checked to skip another AI pass. Keep the original clip.

### Find your clips

Drop a Director JSON or MP4 anywhere in the window, or click **Load clip** beside **Recent clips**. This works like **Use settings**, even for older shots outside the last 30 clips. If the MP4 has no saved settings, try its matching JSON file.

Click a thumbnail to play it. **Use settings** brings back the shot, and **Open folder** shows the MP4 and JSON files in `output/H3/Director`. Keep your original images in `input/H3Director` so Director can load them again.

The MP4 may contain your prompt, workflow, settings and file references, so before sharing run `ffmpeg -i clip.mp4 -map 0:v:0 -map "0:a:0?" -map_metadata -1 -c copy share.mp4` and share only `share.mp4`.

## Something went wrong

| Problem | What to try |
| --- | --- |
| The node is red. | Check that the folder contains `__init__.py` directly inside it. Fully stop ComfyUI and start it again. Refreshing the page alone will not load the node. |
| A model is missing. | Open **More → Models**. Click **Download** or select the file you already have. For SeedVR2, open **Upscale**. |
| I ran out of GPU memory. | Try **Small** and **3 s**. Close other apps that use the GPU. For upscaling, try **Quick**. |
| My clip takes too long. | Try **Fast**, **Small** and **3 s**. Set **Variations** to 1. |
| The face changes. | Try a clear photo of one face. Keep the shot short and describe small movements. |

## What we tested

We ran the tests in this table on an RTX 5060 Ti with 16 GB of VRAM. Each 10-second result is from one run.

| Task | Time |
| --- | --- |
| Pika, text only, 9:16 Medium, 5 s | 152 s |
| Pika, one photo, 16:9 Large, 5 s | 385 s |
| Pika, Continue, 16:9 Large, 5 s (158 frames generated) | 11 min 35 s, one run |
| Pika, first and last frame, 16:9 Medium, 7 s, with dialogue | 298 s |
| Pika, Medium (0.59 MP), 10 s (243 frames) | 7 min 46 s |
| Pika, Large (1.03 MP), 10 s (243 frames) | 20 min 27 s |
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

### Times from other people

| GPU | Settings | Time | Reported by |
| --- | --- | --- | --- |
| RTX 5070 Ti | Pika, 448 × 800, 10 s | about 110 s | tinbesiberkarat, Reddit |
| RTX 5090 | Linux, Pika, 14 s with SeedVR2 to 1080p | 7 min 20 s | BriTech728, Civitai |

### RTX 5090 community test

A Director user tested the turbo8 model at 1216 × 672 with 345 frames and both a first and a last photo. We share these results with their permission. They ran each setting once.

| Steps | Time |
| --- | --- |
| 20 | 536 s |
| 8 | 227 s |

### Lower GPU memory simulation

We used one RTX 5060 Ti 16 GB with 32 GB RAM. We repeated the same shot with the same seed. These results apply only to Pika, Medium, 5 s, text only.

| GPU memory available to ComfyUI | Time |
| --- | --- |
| No extra limit | 155 s |
| About 12 GB, simulated | 158 s |
| About 8 GB, simulated | 168 s |

All three runs produced identical pictures. We used `--vram-headroom` to leave more GPU memory free. We did not test physical 8 GB or 12 GB cards. They may be slower.

In **More → Your GPU**, the 8 GB and 12 GB profiles offer the same sizes and lengths as 16 GB. Choosing a profile does not set a memory limit.

Every GPU profile supports 73 to 345 frames. Choose 3, 5, 7 or 10 seconds, or enter a duration up to 14.375 seconds. Director rounds to the nearest supported frame count at 24 fps and shows the actual duration. For example, 10 seconds gives 243 frames (10.125 s). Longer clips may need more memory, especially on 8, 12 and 16 GB cards. If memory runs out, reduce the length or size.

Each size shows its resolution and megapixels. Choose **Custom** and enter width and height in pixels. Use Tab to move from width to height. Director checks both numbers together when you leave the pair, press Enter or click **Make**. An empty or invalid field reverts to its last valid value. If Director adjusts the size, it shows the requested and final values and explains why. Choose a size preset to clear the custom dimensions. On 24 GB or 32 GB+ profiles, More also offers XL and shortcuts for 12 and 14 seconds.

With **Custom**, the selected format stays highlighted if the final aspect ratio is within 3% of it. For example, 1216 × 672 keeps 16:9 highlighted, while a square frame does not.

**Still untested by us** — XL, Expert and Full AI upscaling.

## Changelog

[0.14.0 beta](#whats-new-in-0140-beta)

- **Custom** keeps the selected format highlighted when the final aspect ratio is within 3% of it.
- Director refreshes its labels and guide after updates.

### 0.13.1 beta

- **Write with AI** asks the model to avoid extra actions. If the main character is missing from the first photo, the model is asked to name the edge of the frame they enter from.
- **Write with AI** remembers your model choice. Add guidance under **Your own instructions**. **Reset** clears that guidance and restores the latest built-in instructions.
- **Custom** now sits beside the size presets. You can move between width and height without triggering an adjustment. If it adjusts either value, it shows what changed and why.
- **Join** can now remove up to three repeated frames where a **Continue** clip starts, helping smooth cuts after motion.
- Director now blocks more single-key shortcuts from other custom nodes while you type in text and number fields.
- If you enter more than 345 frames in **More → Expert → Frames**, Director explains that the limit applies to every GPU.
- Long model and preset names fit better in narrow windows. **More** now includes **Discussions** and **Star on GitHub** links.

### 0.13.0

- Write with AI, complete H3 prompts and an optional 8-step shortcut for turbo models.
- New clip clears the viewer. Undo restores the previous clip. Active renders keep their progress.
- Recent clips shows resolution, duration and available render times. Director remembers new execution times in this browser.

### 0.12.1

Choose longer clips on every GPU profile, enter seconds or custom dimensions, and check the actual frame count and duration before rendering.

### 0.12.0

- Join a Continue chain in Recent clips. The original files stay unchanged.

### 0.11.0

- Connect a text output to **prompt** to edit it in **Action** before making a video.
- Use **Continue** to start a new, separate clip from the last frame of a saved one.
- Describe the scene’s sounds in **Background sound (optional)**.
- Add a WAV, MP3, M4A or FLAC recording with **+ Audio (optional)**. Preview it and check how it fits the clip.
- Keep the seed on **Continue** only when the clip has **Lock** on. Skip the replacement question for identical text.
- Follow the new **Update** instructions for ZIP and Git installations.
- Click **XL** again to return to **Large**. Click the selected **10 s**, **12 s** or **14 s** again to return to **7 s**.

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
| [Qwen3-VL 4B](https://huggingface.co/Comfy-Org/Qwen3-VL/blob/2b461f13dbf6bb42e038ef6e06c99f111b86f6d2/text_encoders/qwen3vl_4b_fp8_scaled.safetensors) | [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) |
| [MiniMax H3 FL2VA](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/diffusion_models/minimax_h3_fl2va_pruned_w6a8.safetensors) | [MiniMax H3 Community](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) |
| [Turbo LoRA for Fast](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors) | [MiniMax H3 Community](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) |
| [Pika H3 Flex LoRA](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/loras/pika_h3_flex_fl2va_v1_bf16.safetensors) | [MiniMax H3 Community](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) |
| [Qwen3-VL 32B text encoder for H3](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors) | [MiniMax H3 Community](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) |
| [MiniMax H3 audio VAE](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/vae/minimax_h3_audio_vae_fp32.safetensors) | [MiniMax H3 Community](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) |
| [MiniMax H3 video VAE](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/vae/minimax_h3_video_vae_int8_convrot.safetensors) | [MiniMax H3 Community](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) |
| [SeedVR2 VAE](https://huggingface.co/numz/SeedVR2_comfyUI/blob/09ced71023636e9bc8cdf9cdecfb2625d1e691e8/ema_vae_fp16.safetensors) | [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) |
| [SeedVR2 3B FP8](https://huggingface.co/numz/SeedVR2_comfyUI/blob/09ced71023636e9bc8cdf9cdecfb2625d1e691e8/seedvr2_ema_3b_fp8_e4m3fn.safetensors) | [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) |

The [Comfy-Org package](https://huggingface.co/Comfy-Org/MiniMax-H3) lists the H3 license for its files. The text encoder comes from a [Qwen conversion](https://huggingface.co/cybermotaz/Qwen3-VL-32B-Instruct-NVFP4) marked Qwen. The [original Qwen3-VL model](https://huggingface.co/Qwen/Qwen3-VL-32B-Instruct) lists Apache 2.0.
