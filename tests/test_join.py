"""Run with ComfyUI's Python. Set DIRECTOR_VOICE_DIR to output/H3/Director for real clips."""
import asyncio
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import types
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import av
import numpy as np
from aiohttp import web

pkg = types.ModuleType("director_test")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
server = types.SimpleNamespace(PromptServer=types.SimpleNamespace(instance=types.SimpleNamespace(routes=web.RouteTableDef())))
with patch.dict(sys.modules, {"director_test": pkg, "server": server, "folder_paths": types.SimpleNamespace()}):
    from director_test import director_media as media, director_join as join


def images(path):
    with av.open(str(path)) as c:
        return [f.to_ndarray(format="rgb24") for f in c.decode(video=0)]


def color(a, b):
    return float(np.abs(a.mean((0, 1)) - b.mean((0, 1))).mean())


class TestJoin(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        media.folder_paths.get_output_directory = lambda: tmp.name
        self.root = media.folder()
        self.root.mkdir(parents=True)

    def test_publish_strict_json(self):
        record = json.loads(Path(__file__).with_name("legacy_clip.json").read_bytes())
        changed = record["prompt"]["18"]["is_changed"]
        self.assertTrue(np.isnan(changed[0]))
        changed.extend([float("inf"), -float("inf")])
        clip = media.publish(self.make("source"), "source", "Robot", record)
        saved = json.loads(clip.with_suffix(".json").read_bytes(), parse_constant=self.fail)
        self.assertEqual(saved["prompt"]["18"]["is_changed"], [None, None, None])
        self.assertEqual(saved["settings"], record["settings"])
        self.assertTrue(np.isnan(changed[0]))

    def test_publish_keeps_video_on_json_error(self):
        record = json.loads(Path(__file__).with_name("legacy_clip.json").read_bytes())
        record["prompt"]["18"]["inputs"]["unsupported"] = object()
        for suffix in (".mp4", ".part", ".partial"):
            temp = self.make("source").rename(self.root / ("temp" + suffix))
            video = temp.read_bytes()
            with self.assertLogs(level="ERROR"):
                clip = media.publish(temp, "fallback", "Robot", record)
            self.assertEqual(clip.suffix, ".mp4")
            self.assertEqual(clip.read_bytes(), video)
            self.assertFalse(clip.with_suffix(".json").exists())

    def side(self, path, parent=None):
        data = {"file": path.name, "settings": {"id": str(uuid4())}}
        if parent:
            data["settings"]["continuedFrom"] = parent
        path.with_suffix(".json").write_text(json.dumps(data))
        return path

    def make(self, name, parent=None, *, offset=0, x=0, sound=True, fps=24, width=160,
             noise=False, pan=False, frames=None, position=None):
        frames = frames or fps
        path = self.root / (name + ".mp4")
        with av.open(str(path), "w") as out:
            v = media.video_track(out, width, 96, fps, 0)
            if sound:
                a = out.add_stream("aac", rate=48000)
                a.layout = "stereo"
            for i in range(frames):
                if position:
                    x = position(i)
                pic = np.full((96, width, 3), 80 + offset, np.uint8)
                pic[:, x:x+16] = 160 + offset
                if pan:
                    # A moving edge with just 1/8 pixel of travel per frame.
                    left, phase = divmod(i, 8)
                    pic[:, :left] = 80
                    pic[:, left] = 160 - phase*10
                    pic[:, 16:16+left] = 160
                    pic[:, 16+left] = 80 + phase*10
                elif not noise and i == 12:
                    pic[32:64, 56:104] = 245
                media.emit(out, v, pic, i)
            for packet in v.encode(None):
                out.mux(packet)
            if sound:
                track = np.zeros((2, round(frames*48000/fps)), np.float32)
                if noise:
                    track[1] = np.random.default_rng(42).normal(0, 0.0004, track.shape[1])
                else:
                    track[:, 24000] = 0.9
                join.write_audio(out, a, track, 0)
                for packet in a.encode(None):
                    out.mux(packet)
        return self.side(path, parent)

    def run_join(self, clip, shorten=False):
        return media.join_clips(clip.name, str(clip.stat().st_mtime_ns), shorten)[0]

    def test_context_cost(self):
        path = self.make("cost")
        data = media.record(path)
        data["settings"].update(length=124, width=160, height=96, contextFrames=22)
        path.with_suffix(".json").write_text(json.dumps(data))
        self.assertEqual(media.completed_cost(path, 1, 1), 158*160*96)

    def test_dialogue_and_ambience(self):
        audio = np.zeros((2, 48000*3), np.float32)
        audio[0, :24000] = 0.25
        self.assertEqual(media.opening_audio(audio), (True, False))
        for db, suggest in ((-13.9, True), (-14.1, False), (-45, False)):
            audio[1, -44000:] = 0.25 * 10**(db/20)
            self.assertEqual(media.opening_audio(audio), (False, suggest))
        audio[1, -44000:] = 0
        audio[1, -44960:-44000] = 0.25
        self.assertEqual(media.opening_audio(audio), (True, False))
        audio[1, -960:] = 0.25
        self.assertEqual(media.opening_audio(audio), (False, True))

    @unittest.skipUnless(os.getenv("DIRECTOR_CONTINUE_DIR"), "local fisherman clips")
    def test_fisherman_with_surf(self):
        folder = Path(os.environ["DIRECTOR_CONTINUE_DIR"])
        def audio(path):
            with av.open(str(path)) as clip:
                frames = clip.streams.video[0].frames
            return join.soundtrack(path, 0, frames * join.RATE // 24)

        talking = audio(folder.parents[2]/"input"/"Continue_source"/"source.mp4")
        self.assertEqual(media.opening_audio(talking), (False, True))
        for seed in range(3, 7):
            clip = audio(folder/f"V_Pika_{seed:05d}_.mp4")
            self.assertEqual(media.opening_audio(clip), (True, False))
        clip = audio(folder/"V_Pika_00003_.mp4")
        t = np.arange(clip.shape[1])/join.RATE
        noise = np.random.default_rng(42).standard_normal(len(t))
        surf = np.convolve(noise, np.hanning(33), "same")*(0.45+0.35*np.sin(2*np.pi*t/3.6))
        surf /= surf.std()
        for db in (-24, -30, -40, -55, -60):
            self.assertEqual(media.opening_audio(clip + surf * 10**(db/20)), (False, False), db)

    def test_continuation_info(self):
        for name, options, quiet in [("voice", {}, False), ("quiet", {"noise": True}, True),
                                     ("early", {"frames": 48}, True)]:
            path = self.make(name, **options)
            stamp = str(path.stat().st_mtime_ns)
            info = media.continuation_info(path.name, stamp)
            self.assertEqual(info, {"quiet": quiet, "suggestWords": not quiet, "digest": media.media_digest(path)})
            for args in [(path.name, "old"), (path.name, stamp, "other"), ("../bad.mp4", stamp)]:
                with self.assertRaises(ValueError):
                    media.continuation_info(*args)

    def test_guided_mixed_chain(self):
        first = self.make("first")
        old = self.make("old", first.name)
        new = self.make("new", old.name)
        original = self.run_join(new)
        data = media.record(new)
        data["settings"]["contextFrames"] = 22
        new.with_suffix(".json").write_text(json.dumps(data))
        for shorten in (False, True):
            result = self.run_join(new, shorten)
            self.assertNotEqual(original, result)
            seams = media.record(result)["joined"]["seams"]
            self.assertEqual([s["droppedFrames"] for s in seams], [1, 0])
            if not shorten:
                self.assertEqual(len(images(result)), 71)

    def test_small_guided_shift(self):
        a = np.full((100, 100, 3), 100, np.uint8)
        b = a.copy()
        b[:40] -= 1
        self.assertTrue(np.allclose(join.correction(a, b, True), 0.4))
        self.assertTrue(np.allclose(join.correction(a, b), 0))

    def test_continue_repeats(self):
        moving = self.make("moving", position=lambda i: 2*i)
        still = self.make("still", x=46)
        for parent, copies, expected in ((moving, 2, 2), (moving, 1, 1), (moving, 0, 0),
                                         (moving, 4, 3), (still, 4, 1)):
            with self.subTest(parent=parent.name, copies=copies):
                child = self.make(f"{parent.stem}-{copies}", parent.name, offset=3 if parent == moving else 0,
                                  position=lambda i: 46 + 2*max(0, i+1-copies))
                result = self.run_join(child)
                seam = media.record(result)["joined"]["seams"][0]
                self.assertEqual(seam["droppedFrames"], expected)
                self.assertEqual(seam["dropped"], bool(expected))
                if expected and parent == moving:
                    self.assertLess(max(seam["offsetRGB"]), -1)
                if parent == moving:
                    self.assertEqual(self.run_join(child, shorten=True), result)
                output = images(result)
                self.assertEqual(len(output), 48-expected)
                self.assertEqual(np.argmax(output[24][0,:,0] > 120), 48 if copies <= expected else 46)
                audio = join.soundtrack(result, 0, len(output)*2000)[0]
                flash = 24 + np.argmax([f[48, 80, 0] for f in output[24:]])
                self.assertEqual(flash, 36-expected)
                self.assertLessEqual(abs(48000 + np.argmax(abs(audio[48000:])) - flash*2000), 1)

    def test_slow_continue_motion(self):
        y, x = np.mgrid[-80:80, -128:128]

        def compressed(kind, step):
            # Encode independently so inter-frame prediction cannot freeze a small move.
            if kind == "zoom":
                u, v = x / (1 + step), y / (1 + step)
            else:
                u, v = x - step, y
            pattern = (128 + 38*np.sin(u*.19) + 32*np.cos(v*.22)
                       + 3*np.sin(u*1.1 + v*1.3))
            rgb = np.repeat(np.rint(pattern).astype(np.uint8)[:, :, None], 3, axis=2)
            path = self.root / "motion.mp4"
            with av.open(str(path), "w") as out:
                track = media.video_track(out, 256, 160, 24, 14)
                media.emit(out, track, rgb, 0)
                for packet in track.encode(None):
                    out.mux(packet)
            return images(path)[0]

        def video_frame(rgb):
            return av.VideoFrame.from_ndarray(rgb, format="rgb24")

        rng = np.random.default_rng(42)
        for kind, steps in (("pan", (.23, .32, .54)), ("zoom", (.0025, .0035, .0063))):
            for target, step in zip((1.1, 1.5, 2.5), steps):
                before, last = (compressed(kind, t) for t in (-step, 0))
                delta = last.astype(np.float32) - before
                delta -= np.median(delta, axis=(0, 1))
                motion = np.sqrt(join.block_energy(delta).mean())
                self.assertAlmostEqual(float(motion), target, delta=.09)
                end = [video_frame(before), video_frame(last)]
                moving = [video_frame(compressed(kind, i*step)) for i in range(1, 4)]
                # Small independent rounding errors on the repeated frames.
                copies = [video_frame(last + rng.integers(0, 3, last.shape, dtype=np.uint8))
                          for _ in range(2)]
                for count in range(3):
                    with self.subTest(kind=kind, motion=target, copies=count):
                        opening = copies[:count] + moving
                        dropped, _ = join.repeats(end, opening, len(opening))
                        self.assertEqual(dropped, count)

    def test_long_continue_chain(self):
        a = self.make("longA", frames=345)
        b = self.make("longB", a.name, frames=243, sound=False)
        c = self.make("longC", b.name, frames=294)
        result = self.run_join(c)
        frames = images(result)
        self.assertEqual(len(frames), 345+243+294-2)
        flashes = [i for i,f in enumerate(frames) if f[48,80,0] > 200]
        self.assertEqual(flashes, [12,356,598])
        audio = join.soundtrack(result, 0, len(frames)*2000)[0]
        for i in (flashes[0],flashes[-1]):
            pos = i*2000
            self.assertEqual(np.argmax(abs(audio[pos-2000:pos+2000])), 2000)
        self.assertLess(np.max(abs(audio[346*2000:585*2000])), 0.001)
        with av.open(str(result)) as container:
            video, sound = container.streams.video[0], container.streams.audio[0]
            self.assertLessEqual(abs(video.duration*video.time_base - sound.duration*sound.time_base), 1/join.RATE)

    def test_pause_no_cut(self):
        for case, options in (("background", {"noise":True}), ("pan", {"pan":True, "sound":False})):
            with self.subTest(case=case):
                a = self.make(case+"A", **options)
                b = self.make(case+"B", a.name, **options)
                normal = self.run_join(b)
                out = self.run_join(b, True)
                self.assertEqual(out, normal)
                self.assertNotIn("shortenedFrames", media.record(out)["joined"])
                print(case, "0 frames shortened")

    def test_pause_three(self):
        a = self.make("first")
        b = self.make("middle", a.name)
        c = self.make("last", b.name)
        result = self.run_join(c, True)
        data = media.record(result)["joined"]
        cuts = [(s["trimLeft"], s["trimRight"]) for s in data["seams"]]
        print("three clips, cuts", cuts)
        # AAC pre-echo starts in frame 11, before the pulse in frame 12.
        self.assertEqual(cuts, [(6,5), (6,5)])
        self.assertEqual(data["shortenedFrames"], 22)
        frames = images(result)
        flashes = [i for i,f in enumerate(frames) if f[48,80,0] > 200]
        self.assertEqual(flashes, [12,24,36])
        self.assertEqual(len(frames), 48)
        wave = join.soundtrack(result, 0, len(frames)*2000)[0]
        for i in flashes:
            pos = i*2000
            self.assertEqual(np.argmax(abs(wave[pos-2000:pos+2000])), 2000)
        for seam in data["seams"]:
            pos = seam["sample"]
            self.assertLess(np.abs(wave[pos-480:pos+480]).max(), 0.001)
        with av.open(str(result)) as c:
            v,a = c.streams.video[0],c.streams.audio[0]
            self.assertEqual(v.duration*v.time_base, a.duration*a.time_base)

    def test_pause_right_only(self):
        a = self.make("noisy", noise=True)
        b = self.make("quiet", a.name, offset=16)
        out = self.run_join(b, True)
        seam = media.record(out)["joined"]["seams"][0]
        self.assertEqual((seam["trimLeft"],seam["trimRight"]), (0,1))
        wave = join.soundtrack(out, 0, 47*2000)[0]
        self.assertEqual(np.argmax(abs(wave)), 35*2000)

    def measure(self, result, inputs, starts, silent=()):
        with av.open(str(result)) as c:
            v, a = c.streams.video[0], c.streams.audio[0]
            self.assertEqual(v.start_time * v.time_base, a.start_time * a.time_base)
            self.assertLessEqual(abs(v.duration * v.time_base - a.duration * a.time_base), 1 / join.RATE)
        frames = images(result)
        audio = join.soundtrack(result, 0, len(frames)*2000)[0]
        self.assertEqual(len(frames), starts[-1]+24)
        for i, frame in enumerate(starts):
            if i:
                before = color(images(inputs[i-1])[-1], images(inputs[i])[0])
                after = color(frames[frame-1], frames[frame])
                print(f"{result.name} seam {i}, frame {frame}, mean RGB gap {before:.3f} -> {after:.3f}")
                self.assertLess(after, 3)
            block = audio[frame*2000:(frame+23)*2000]
            if i in silent:
                self.assertLess(np.abs(block).max(), 0.001)
                continue
            flash = np.argmax([f[48, 80, 0] for f in frames[frame:frame+23]])
            self.assertGreater(np.abs(block).max(), 0.1)
            lag = int(np.argmax(np.abs(block))) - int(flash)*2000
            print(f"clip {i+1}, A/V lag {lag} samples ({lag/48:.3f} ms)")
            self.assertLessEqual(abs(lag), 1)

    def test_chain(self):
        a = self.make("Z")
        b = self.make("B", a.name)
        c = self.make("A", {"file": b.name, "revision": str(b.stat().st_mtime_ns)}, offset=24, x=32)
        old = {p: p.read_bytes() for p in self.root.iterdir()}
        self.measure(self.run_join(b), [a,b], [0,23])
        out = self.run_join(c)
        self.measure(out, [a,b,c], [0,23,47])
        data = media.record(out)["joined"]
        self.assertEqual(data["files"], [a.name,b.name,c.name])
        self.assertEqual([s["dropped"] for s in data["seams"]], [True,False])
        self.assertEqual(self.run_join(c), out)
        for path, content in old.items():
            self.assertEqual(path.read_bytes(), content)

    def test_reuse_versions_and_deletion(self):
        a = self.make("first")
        b = self.make("next", {"file":a.name, "revision":str(a.stat().st_mtime_ns),
                               "id":media.record(a)["settings"]["id"]})
        original = self.run_join(b)
        short = self.run_join(b, True)
        self.assertNotEqual(original, short)
        with patch.object(join, "export", side_effect=AssertionError("unexpected export")):
            self.assertEqual(self.run_join(b), original)
            self.assertEqual(self.run_join(b, True), short)
        original.unlink()
        replacement = self.run_join(b)
        self.assertTrue(replacement.exists())
        old = media.record(replacement)
        del old["joined"]["reuseKey"]
        replacement.with_suffix(".json").write_text(json.dumps(old))
        current = self.run_join(b)
        self.assertNotEqual(current, replacement)
        stamp = a.stat().st_mtime_ns
        os.utime(a, ns=(stamp,stamp+1000000000))
        revised = self.run_join(b)
        self.assertNotEqual(revised, current)
        stamp = a.stat().st_mtime_ns
        shutil.copyfile(self.make("changed",x=48),a)
        os.utime(a, ns=(stamp,stamp))
        self.assertNotEqual(self.run_join(b), revised)

    def test_reopen_old_result(self):
        a = self.make("start",noise=True)
        b = self.make("end",a.name,noise=True)
        out = self.run_join(b,True)
        self.assertEqual(media.record(out)["joined"]["shortenedFrames"],0)
        for i in range(31):
            (self.root/f"new{i}.mp4").touch()
        os.utime(out,(1_700_000_000,1_700_000_000))
        with patch.object(media,"seed_status",return_value={}):
            self.assertNotIn(out.name,[item["file"] for item in media.library()["items"]])
            self.assertEqual(media.library(out.name)["items"][0]["file"],out.name)
        self.assertEqual(self.run_join(b),out)
        out.write_bytes(b"replaced")
        self.assertNotEqual(self.run_join(b),out)

    def test_silence(self):
        a = self.make("a", sound=False)
        b = self.make("b", a.name, sound=False, offset=12)
        c = self.make("c", b.name, offset=12)
        self.measure(self.run_join(b), [a,b], [0,24], {0,1})
        self.measure(self.run_join(c), [a,b,c], [0,24,47], {0,1})

    def test_middle_silent(self):
        a = self.make("start")
        b = self.make("pause", a.name, sound=False, x=24)
        c = self.make("end", b.name, x=24, offset=16)
        self.measure(self.run_join(c), [a,b,c], [0,24,48], {1})

    def test_audio_edges(self):
        for skip in (0, 2000):
            left = np.ones((2,join.FADE),np.float32)
            right = -np.ones((2,4000),np.float32)
            join.transition(left, right, skip)
            signal = np.concatenate((left,right[:,skip:]),axis=1)
            self.assertLess(np.abs(np.diff(signal)).max(),0.01)

    def test_lossy_anchor(self):
        rng = np.random.default_rng(42)
        base = rng.integers(30, 220, size=(48, 80, 1), dtype=np.uint8)
        image = np.repeat(np.repeat(base, 4, axis=0), 4, axis=1)
        image = np.repeat(image, 3, axis=2)
        decoded = []
        for crf, offset in ((16, 0), (22, 3)):
            path = self.root / f"anchor-{crf}.mp4"
            with av.open(str(path), "w") as out:
                v = media.video_track(out, 320, 192, 24, crf)
                media.emit(out, v, image-offset, 0)
                for packet in v.encode(None):
                    out.mux(packet)
            decoded.append(images(path)[0])
        a, b = decoded
        self.assertGreater(np.abs(a.astype(np.int16)-b).max(), 6)
        self.assertTrue(join.duplicate(a, b))
        self.assertFalse(join.duplicate(a, np.roll(b, 1, axis=1)))

    @unittest.skipUnless((Path(os.getenv("DIRECTOR_VOICE_DIR", "."))/"Neon Robot 2.mp4").is_file(),
                         "local motion fixture")
    def test_robot_motion(self):
        for name in ("Neon Robot.mp4", "Neon Robot 2.mp4"):
            frames = images(Path(os.environ["DIRECTOR_VOICE_DIR"])/name)
            for start in (0, len(frames)//2, len(frames)-7):
                for step in (1, 3, 6):
                    with self.subTest(name=name, start=start, step=step):
                        self.assertFalse(join.duplicate(frames[start], frames[start+step]))

    def test_api(self):
        a = self.make("root")
        b = self.make("legacy")
        side = b.with_suffix(".json")
        data = media.record(b)
        data["continueFrom"] = a.name
        side.write_text(json.dumps(data))
        request = types.SimpleNamespace(content_type="application/json", json=AsyncMock(
            return_value={"file": b.name, "revision": str(b.stat().st_mtime_ns)}))
        with patch.object(media, "seed_status", return_value={}):
            items = {i["file"]:i for i in media.library()["items"]}
        self.assertTrue(items[b.name]["canJoin"])
        self.assertFalse(items[a.name]["canJoin"])
        response = asyncio.run(media.join(request))
        self.assertEqual(response.status, 200)
        out = self.root/json.loads(response.body)["file"]
        self.assertFalse(json.loads(response.body)["reused"])
        self.assertEqual(json.loads(asyncio.run(media.join(request)).body),{"file":out.name,"reused":True})
        self.measure(out, [a,b], [0,23])
        self.assertNotIn("shortenedFrames", media.record(out)["joined"])
        request.json.return_value["shortenStillPause"] = True
        response = asyncio.run(media.join(request))
        self.assertEqual(response.status, 200)
        with patch.object(media, "seed_status", return_value={}):
            items = {i["file"]:i for i in media.library()["items"]}
        self.assertEqual(items[json.loads(response.body)["file"]]["shortenedFrames"], 11)
        a.unlink()
        before = set(self.root.iterdir())
        response = asyncio.run(media.join(request))
        self.assertEqual(response.status, 409)
        self.assertIn(a.name, json.loads(response.body)["error"])
        self.assertEqual(set(self.root.iterdir()), before)

    def test_errors(self):
        a = self.make("a")
        for key, change in (("size", {"width":192}), ("rate", {"fps":25})):
            b = self.make(key, a.name, **change)
            old = set(self.root.iterdir())
            with self.assertRaisesRegex(ValueError, "Expected"):
                self.run_join(b)
            self.assertEqual(set(self.root.iterdir()), old)
        for link in ("missing.mp4", "../bad.mp4", "cycle.mp4", {"file":a.name, "revision":"stale"}):
            b = self.make("cycle", link)
            with self.assertRaisesRegex(ValueError, "Cannot join"):
                self.run_join(b)
        self.assertFalse(list(self.root.glob("*.part")))

    def voice_pair(self, names):
        clips = []
        for name in names:
            path = self.root/name
            shutil.copyfile(Path(os.environ["DIRECTOR_VOICE_DIR"])/name, path)
            clips.append(self.side(path, clips[-1].name if clips else None))
        result = self.run_join(clips[-1])
        seam = media.record(result)["joined"]["seams"][0]
        return clips, result, seam

    @unittest.skipUnless(os.getenv("DIRECTOR_VOICE_DIR"), "local recording fixture")
    def test_voice(self):
        clips, result, seam = self.voice_pair(("Voice_011_1.mp4", "Voice_011_2.mp4"))
        self.assertFalse(seam["dropped"])
        self.check_voice(clips, result, seam)

    @unittest.skipUnless(os.getenv("DIRECTOR_VOICE_DIR"), "local Continue fixture")
    def test_voice_pause(self):
        clips, normal, _ = self.voice_pair(("Voice_011_2.mp4", "Voice_011_2 2.mp4"))
        result = self.run_join(clips[-1], True)
        data = media.record(result)["joined"]
        seam = data["seams"][0]
        print("Voice trimmed", seam)
        # 33 eligible frames at the end of A, 10 retained after speech.
        self.assertEqual((seam["trimLeft"],seam["trimRight"]), (23,0))
        self.assertTrue(seam["dropped"])
        self.assertEqual(seam["sample"], 202000)
        self.assertEqual(len(images(normal)), 247)
        with av.open(str(result)) as c:
            v,a = c.streams.video[0],c.streams.audio[0]
            self.assertEqual(v.frames, 224)
            self.assertEqual(v.duration*v.time_base, a.duration*a.time_base)
        self.check_voice(clips, result, seam, silent_second=True)
        wave = join.soundtrack(result,0,224*2000)
        pos = seam["sample"]
        self.assertLess(np.abs(wave[:,pos-480:pos+480]).max(),0.001)

    @unittest.skipUnless(os.getenv("DIRECTOR_VOICE_DIR"), "local Continue fixture")
    def test_voice_continue_and_quick(self):
        clips, result, seam = self.voice_pair(("Voice_011_2.mp4", "Voice_011_2 2.mp4"))
        self.assertTrue(seam["dropped"])
        self.assertEqual((seam["frame"], seam["sample"]), (124, 248000))
        last = images(clips[0])[-1].astype(np.int16)
        first, second = images(clips[1])[:2]
        expected = np.median(last - first, axis=(0, 1))
        self.assertEqual(seam["offsetRGB"], expected.tolist())
        self.assertFalse(np.array_equal(expected, np.median(last - second, axis=(0, 1))))
        print("Continue offset", seam["offsetRGB"])
        self.check_voice(clips, result, seam, silent_second=True)
        # Only the ComfyUI interruption hook is stubbed. Run the full Quick export.
        mm = types.SimpleNamespace(throw_exception_if_processing_interrupted=lambda: None)
        with patch.dict(sys.modules, {"comfy": types.SimpleNamespace(model_management=mm),
                                      "comfy.model_management": mm}):
            response = media.upscale({"id":str(uuid4()), "file":result.name, "method":"quick",
                                      "revision":str(result.stat().st_mtime_ns)})
        hd = self.root/response["ui"]["director_file"][0]
        self.assertEqual(media.record(hd)["joined"], media.record(result)["joined"])
        for file in (result, hd):
            with av.open(str(file)) as c:
                v, a = c.streams.video[0], c.streams.audio[0]
                self.assertEqual(v.frames, 247)
                self.assertEqual(v.average_rate, 24)
                self.assertEqual(v.duration*v.time_base, a.duration*a.time_base)
                if file == hd:
                    self.assertEqual(v.height, 1080)
                print(file.name, v.width, v.height, v.frames, float(a.duration*a.time_base))

    def check_voice(self, clips, result, seam, silent_second=False):
        pos = seam["frame"]
        frames = images(result)
        gap = color(frames[pos-1], frames[pos])
        initial = color(images(clips[0])[-1], images(clips[1])[int(seam["dropped"])])
        print(f"voice seam frame {pos}, mean RGB gap {initial:.3f} -> {gap:.3f}")
        self.assertLessEqual(gap, initial + 1)
        wave = join.soundtrack(result, 0, len(frames)*2000)[0]
        for i, path in enumerate(clips):
            ref = join.soundtrack(path, 0, 124*2000)[0]
            if i and silent_second:
                self.assertLess(np.abs(ref).max(), 0.001)
                self.assertLess(np.abs(wave[pos*2000+1024:]).max(), 0.001)
                continue
            origin = 0 if not i else (pos-int(seam["dropped"]))*2000
            # Locate the highest-energy 100 ms of speech in the encoded result.
            start = 9600 + np.argmax(np.sum(ref[9600:225600].reshape(-1,4800)**2, axis=1))*4800
            sample = ref[start:start+4800]
            self.assertGreater(np.abs(sample).max(), 0.001)
            search = wave[origin+start-4800:origin+start+9600]
            lag = int(np.argmax(np.correlate(search, sample, "valid"))) - 4800
            print(f"voice {i+1}, added lag {lag} samples ({lag/48:.3f} ms)")
            self.assertLessEqual(abs(lag), 2)


if __name__ == "__main__":
    unittest.main()
