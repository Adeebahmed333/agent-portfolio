"""Render docs/demo.gif from a captured run of the real demo (needs Pillow; dev-only, not in requirements.txt).

    printf 'y\n' | python -m triage demo --n 6 --stdin > docs/demo_transcript.txt
    python docs/render_demo_gif.py docs/demo_transcript.txt docs/demo.gif

The transcript is the program's actual output; `--stdin` makes the demo read the approval answer from the pipe and echo
it, so the typed "y" is in the transcript rather than added here. This script only draws it: it types the command,
reveals lines one by one, and pauses at the approval prompt. It is a replay, not a live screen recording.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

COMMAND = "python -m triage demo --n 6 --stdin"
COLS, ROWS = 100, 31
FONT_PATHS = ["C:/Windows/Fonts/consola.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "DejaVuSansMono.ttf"]
BG, FG, DIM = (22, 24, 29), (212, 215, 222), (130, 136, 150)
CYAN, YELLOW, GREEN, RED, BLUE = (86, 182, 194), (229, 192, 95), (152, 195, 121), (224, 108, 117), (97, 175, 239)


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in FONT_PATHS:
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default()


def colour(line: str) -> tuple[int, int, int]:
    s = line.strip()
    if line.startswith("["):
        return CYAN
    if "APPROVAL NEEDED" in line or s.startswith("approve?"):
        return YELLOW
    if "NOT written" in line or "declined" in s and "approvals asked" not in s:
        return RED
    if "written back" in line or s.startswith("approval-gate violations: 0"):
        return GREEN
    if s.startswith("source:"):
        return BLUE
    if line.startswith("==="):
        return YELLOW
    if re.match(r"\s+(application|job_failure|auth|network|disk|database|other) /", line):
        return FG
    if line.startswith(("stream:", "model:", "store:", "inspect:")):
        return DIM
    return FG


def main(transcript: Path, out: Path) -> None:
    lines = transcript.read_text(encoding="utf-8").splitlines()
    font, bold_h = load_font(15), 19
    cw = font.getlength("M")
    pad, bar = 18, 30
    w, h = int(cw * COLS + 2 * pad), bar + ROWS * bold_h + 2 * pad
    frames: list[Image.Image] = []
    durations: list[int] = []

    def draw(visible: list[tuple[str, tuple[int, int, int]]], cursor: bool = True) -> Image.Image:
        im = Image.new("RGB", (w, h), BG)
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, w, bar], fill=(38, 41, 49))
        for i, c in enumerate([(237, 106, 94), (245, 191, 79), (97, 197, 84)]):
            d.ellipse([14 + i * 20, 9, 26 + i * 20, 21], fill=c)
        d.text((w // 2 - 80, 7), "incident-triage-agent", font=font, fill=DIM)
        shown = visible[-ROWS:]
        for r, (text, col) in enumerate(shown):
            d.text((pad, bar + pad + r * bold_h), text, font=font, fill=col)
        if cursor and shown:
            last = shown[-1][0]
            x = pad + font.getlength(last) + 3
            y = bar + pad + (len(shown) - 1) * bold_h
            d.rectangle([x, y + 2, x + cw * 0.7, y + bold_h - 3], fill=FG)
        return im

    def add(visible, ms, cursor=True):
        frames.append(draw(visible, cursor))
        durations.append(ms)

    shown: list[tuple[str, tuple[int, int, int]]] = []
    prompt = "$ "
    # type the command
    for i in range(0, len(COMMAND) + 1, 3):
        add([(prompt + COMMAND[:i], GREEN)], 45)
    add([(prompt + COMMAND, GREEN)], 500)
    shown.append((prompt + COMMAND, GREEN))

    for line in lines:
        col = colour(line)
        if re.match(r"\s+approve\?", line):
            # the line ends with the typed answer; show the question, wait, then type the answer
            m = re.match(r"(.*: )(\S+)$", line)
            question, answer = (m.group(1), m.group(2)) if m else (line, "")
            add(shown + [(question, YELLOW)], 2200)
            for i in range(1, len(answer) + 1):
                add(shown + [(question + answer[:i], YELLOW)], 400)
            shown.append((line, YELLOW))
            add(shown, 900)
            continue
        shown.append((line, col))
        pause = 1100 if line.strip().startswith("source:") else 140
        if line.startswith("[TKT"):
            pause = 450
        add(shown, pause)
    add(shown, 6000, cursor=False)

    pal = [f.convert("P", palette=Image.ADAPTIVE, colors=32) for f in frames]
    pal[0].save(out, save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True, disposal=1)
    print(f"{out}: {len(frames)} frames, {sum(durations) / 1000:.1f}s, {out.stat().st_size / 1024:.0f} KB, {w}x{h}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
