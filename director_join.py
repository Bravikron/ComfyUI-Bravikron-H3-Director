"""Join Director MP4s on a single video clock, using ComfyUI's PyAV."""
from fractions import Fraction
from math import ceil, cos, pi
from typing import NamedTuple

import av
import numpy as np

RATE = 48000
FADE = RATE // 100  # 10 ms


class JoinError(ValueError):
    """A message safe to display in the library."""


def parent(data):
    for obj in (data.get("settings", {}), data):
        for key in ("continuedFrom", "continueFrom", "continued_from", "continue_from",
                    "parentClip", "parentFile", "parent"):
            link = obj.get(key)
            if link:
                return {"file": link} if isinstance(link, str) else link
    return None


def geometry(path):
    with av.open(str(path), format="mp4") as src:
        v = src.streams.video[0]
        if not v.average_rate or not v.frames or v.average_rate <= 0:
            raise ValueError("Invalid frame rate or empty video")
        return v.width, v.height, Fraction(v.average_rate)


def describe(shape):
    w, h, fps = shape
    return f"{w} × {h}, {fps} fps"


def duplicate(a, b, shift=None):
    """Compare decoded frames at a known Continue boundary."""
    delta = a.astype(np.float32) - b
    if shift is None:
        shift = np.median(delta, axis=(0, 1))
    # Avoid treating a change of exposure as a repeated frame.
    if np.abs(shift).max() > 8:
        return False
    delta -= shift
    h, w, channels = delta.shape
    # Keep partial edge blocks for dimensions that aren't multiples of eight.
    if h % 8 or w % 8:
        delta = np.pad(delta, ((0, -h % 8), (0, -w % 8), (0, 0)), mode="edge")
    blocks = delta.reshape(delta.shape[0] // 8, 8, delta.shape[1] // 8, 8, channels).mean((1, 3))
    energy = np.mean(blocks ** 2, axis=2)
    # The Voice Continue seam measures 1.87 RMS. Reject localized motion
    # and coherent changes that survive averaging, even at low global RMS.
    if energy.mean() > 2.15 ** 2 or energy.max() > 18 ** 2:
        return False
    if energy.mean() > 0.45 ** 2 * np.mean(delta ** 2):
        return False
    return True


def correction(a, b):
    # Robust paired channel offsets. Motion increases dispersion, reducing confidence.
    stride = max(1, min(a.shape[:2]) // 256)
    delta = (a[::stride, ::stride].astype(np.float32) - b[::stride, ::stride]).reshape(-1, 3)
    shift = np.median(delta, axis=0)
    spread = np.median(np.abs(delta - shift), axis=0)
    return np.divide(shift * np.abs(shift), np.abs(shift) + spread,
                     out=np.zeros_like(shift), where=shift != 0)


def soundtrack(path, start, size):
    # A missing track, a late start and a short recording all leave silence.
    samples = np.zeros((2, size), dtype=np.float32)
    with av.open(str(path), format="mp4") as src:
        if not src.streams.audio:
            return samples
        track = src.streams.audio[0]
        convert = av.AudioResampler(format="fltp", layout="stereo", rate=RATE)
        pos = 0

        def copy(frame):
            nonlocal pos
            if frame.pts is not None:
                pos = round((frame.pts * frame.time_base - start) * RATE)
            lo, hi = max(0, pos), min(size, pos + frame.samples)
            if hi > lo:
                samples[:, lo:hi] = frame.to_ndarray()[:, lo-pos:hi-pos]
            pos += frame.samples

        for frame in src.decode(track):
            for chunk in convert.resample(frame):
                copy(chunk)
        for chunk in convert.resample(None):
            copy(chunk)
    return samples


def transition(tail, audio, skip):
    # A dropped picture provides actual pre-roll for a crossfade. Otherwise
    # taper both sides in place so the transition never shortens the timeline.
    n = min(FADE, tail.shape[1], skip or audio.shape[1])
    if not n:
        return
    ramp = (1 - np.cos(np.linspace(0, pi, n))) / 2
    tail[:, -n:] *= 1 - ramp
    if skip:
        tail[:, -n:] += audio[:, skip-n:skip] * ramp
    else:
        audio[:, :n] *= ramp


def write_audio(out, stream, samples, pos):
    for i in range(0, samples.shape[1], 1024):
        chunk = np.ascontiguousarray(samples[:, i:i+1024])
        frame = av.AudioFrame.from_ndarray(chunk, format="fltp", layout="stereo")
        frame.sample_rate = RATE
        frame.time_base = Fraction(1, RATE)
        frame.pts = pos + i
        for packet in stream.encode(frame):
            out.mux(packet)


class Cut(NamedTuple):
    left: int = 0
    right: int = 0


def block_means(frame):
    """Keep local luma and chroma changes, including pans and small moving objects."""
    planes = []
    for plane in frame.reformat(format="yuv420p").planes:
        pixels = np.frombuffer(plane, np.uint8).reshape(-1, plane.line_size)[:plane.height, :plane.width]
        if plane.height % 4 or plane.width % 4:
            pixels = np.pad(pixels, ((0, -plane.height % 4), (0, -plane.width % 4)), mode="edge")
        planes.append(pixels.reshape(pixels.shape[0]//4, 4, -1, 4).mean((1, 3), dtype=np.float32))
    # Keep the fine luma grid too. A small feature can move inside an 8x8
    # block without changing that block's average at all.
    y, u, v = planes
    if y.shape[0] % 2 or y.shape[1] % 2:
        y = np.pad(y, ((0, y.shape[0] % 2), (0, y.shape[1] % 2)), mode="edge")
    coarse = y.reshape(u.shape[0], 2, u.shape[1], 2).mean((1, 3))
    return np.stack((coarse, u, v)), y


def still_run(edge, audio, fps):
    """Count only contiguous, near-silent still frames, starting at the seam."""
    if not edge:
        return 0
    previous = anchor = edge[0]
    count = 0
    energy = np.zeros(2)
    for i, current in enumerate(edge):
        # Compare with the boundary too. Small consecutive changes can add up to a pan.
        for reference in (anchor, previous):
            delta = current[0] - reference[0]
            if np.abs(delta).max() > 4 or np.mean(delta**2, axis=(1, 2)).max() > 0.55**2:
                return count
            if np.abs(current[1] - reference[1]).max() > 8:
                return count
        start, end = round(i*RATE/fps), round((i+1)*RATE/fps)
        section = audio[:, start:end]
        if not section.size or not np.isfinite(section).all() or np.abs(section).max() > 10**(-60/20):
            break
        # Both channels must be quiet. Allow a brief codec tail but reject a
        # sustained noise floor, even when individual 20 ms windows are quiet.
        window = min(RATE//50, section.shape[1])
        for offset in range(0, section.shape[1], window):
            begin = min(offset, section.shape[1]-window)
            chunk = section[:, begin:begin+window]
            limit = -72 if i == 0 else -84
            if np.mean(chunk**2, axis=1).max() > 10**(limit/10):
                return count
        previous = current
        energy += np.sum(section**2, axis=1)
        if energy.max() <= end * 10**(-84/10):
            count = i+1
    return count


def pause_edges(path, fps):
    """Analyze the original boundaries before the first frame is written."""
    with av.open(str(path), format="mp4") as src:
        track = src.streams.video[0]
        total = track.frames
        limit = ceil(2*fps)
        head, tail = [], []
        for i, frame in enumerate(src.decode(track)):
            if not i:
                start = (frame.pts or 0) * track.time_base
                first = frame.to_ndarray(format="rgb24")
            if i < limit or i >= total-limit:
                signature = block_means(frame)
                if i < limit:
                    head.append(signature)
                if i >= total-limit:
                    tail.append(signature)
        if not head or i+1 != total:
            raise ValueError("Invalid frame count")
        last = frame.to_ndarray(format="rgb24")
    audio = soundtrack(path, start, round(total*RATE/fps))
    return (first, last, total, still_run(head, audio, fps),
            still_run(tail[::-1], audio[:, ::-1], fps))


def pause_cuts(paths, fps):
    target = ceil(fps * Fraction(2, 5))
    guard = ceil(fps / 5)
    _, last, total, _, left = pause_edges(paths[0], fps)
    cuts = []
    for path in paths[1:]:
        first, next_last, frames, head, tail = pause_edges(path, fps)
        dropped = int(frames > 1 and duplicate(last, first))
        right = max(0, head - dropped)
        # Protect speech on either side, reserve a shared pause and never
        # spend the same still frames twice in a short middle clip.
        budget = min(int(fps), max(0, left + right - target))
        a = min(budget, max(0, min(left, total) - guard))
        b = min(budget-a, max(0, right - guard))
        cuts.append(Cut(a, b))
        total = frames - dropped - b
        left = min(total, tail)
        last = next_last
    return cuts


def export(paths, dest, shape, video_track, emit, cuts, shorten):
    width, height, fps = shape
    index = 0
    last = tail = None
    seams = []

    def clock(frame):
        return round(frame * RATE / fps)

    with av.open(str(dest), "w", format="mp4") as out:
        video = video_track(out, width, height, fps, 16)
        sound = out.add_stream("aac", rate=RATE)
        sound.layout = "stereo"
        sound.bit_rate = 192000
        for number, path in enumerate(paths):
            cut = cuts[number-1] if number else Cut()
            trim_end = cuts[number].left if number < len(cuts) else 0
            with av.open(str(path), format="mp4") as src:
                track = src.streams.video[0]
                frames = src.decode(track)
                first = next(frames, None)
                if first is None:
                    raise ValueError("Empty video")
                start = (first.pts or 0) * track.time_base
                rgb = first.to_ndarray(format="rgb24")
                shift = None
                dropped = False
                if last is not None and track.frames > 1:
                    # Measure against the anchor before advancing to the first retained frame.
                    shift = np.median(last.astype(np.int16) - rgb, axis=(0, 1)).astype(np.float32)
                    dropped = duplicate(last, rgb, shift)
                begin = index
                trim_start = int(dropped) + cut.right
                for _ in range(trim_start):
                    first = next(frames, None)
                    if first is None:
                        raise ValueError("Truncated video")
                if trim_start:
                    rgb = first.to_ndarray(format="rgb24")
                length = track.frames - trim_start - trim_end
                skip = clock(trim_start)
                audio = soundtrack(path, start, clock(begin + length) - clock(begin) + skip)
                if last is not None:
                    if not dropped:
                        shift = correction(last, rgb)
                    seams.append({"frame": begin, "sample": clock(begin), "dropped": dropped,
                                  "offsetRGB": shift.tolist()})
                    if shorten:
                        seams[-1].update(trimLeft=cut.left, trimRight=cut.right)
                    transition(tail, audio, skip)
                    write_audio(out, sound, tail, clock(begin) - tail.shape[1])
                audio = audio[:, skip:]
                keep = min(FADE, audio.shape[1])
                tail = audio[:, -keep:].copy()
                for i in range(length):
                    if i:
                        frame = next(frames, None)
                        if frame is None:
                            raise ValueError("Truncated video")
                        rgb = frame.to_ndarray(format="rgb24")
                    else:
                        frame = first
                    if rgb.shape[:2] != (height, width) or (frame.pts is not None and
                            abs((frame.pts * track.time_base - start) * fps - i - trim_start) > fps * track.time_base):
                        raise ValueError("Variable video timing or dimensions")
                    if shift is not None:
                        # One estimate per seam, with zero slope at both ends.
                        weight = (1 + cos(pi * i / max(1, length - 1))) / 2
                        rgb = np.clip(np.rint(rgb + weight * shift), 0, 255).astype(np.uint8)
                    emit(out, video, rgb, index)
                    last = rgb
                    lo = clock(index) - clock(begin)
                    index += 1
                    hi = min(clock(index) - clock(begin), audio.shape[1] - keep)
                    write_audio(out, sound, audio[:, lo:hi], clock(begin) + lo)
                # The Continue photo came from the untrimmed endpoint. Keep
                # duplicate detection and its color measurement on that pair.
                for _ in range(trim_end):
                    frame = next(frames, None)
                    if frame is None:
                        raise ValueError("Truncated video")
                if trim_end:
                    last = frame.to_ndarray(format="rgb24")
                if next(frames, None) is not None:
                    raise ValueError("Unexpected frame count")
        write_audio(out, sound, tail, clock(index) - tail.shape[1])
        for stream in (video, sound):
            for packet in stream.encode(None):
                out.mux(packet)
    return index, seams
