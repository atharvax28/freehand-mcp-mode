"""Turns one saved FreeHand session into a GIF: its real commands and output, at its real timing. See DESIGN.md.

    python bench/record.py <session folder> docs/demo.gif "<closing line>"

Needs Pillow. Session folders are in the FreeHand home, under sessions/.
"""
import json
import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT, BAR, LINE, ROWS, COLUMNS = 960, 600, 44, 24, 21, 92
PAPER, BAR_FILL, BORDER, INK, MUTED, SOFT, ACCENT = "#141414", "#1b1b1b", "#2b2b2b", "#f5f5f5", "#9a9a9a", \
    "#5c5c5c", "#ff5a36"
SPEED, TICK_S, HOLD_MS = 1.25, 0.5, 4000
Row = tuple[str, str]  # text, colour


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    for candidate in (f"C:/Windows/Fonts/{name}.ttf", "DejaVuSansMono.ttf", "Menlo.ttc"):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    raise SystemExit("no monospace font found")


def clip(text: str) -> str:
    return text if len(text) <= COLUMNS else text[: COLUMNS - 3] + "..."


def events(session: Path) -> list[tuple[float, list[Row]]]:
    """(seconds from the start, rows to add) for each thing that happened."""
    lines = (session / "log" / "journal.jsonl").read_text(encoding="utf-8").splitlines()
    entries = [json.loads(line) for line in lines]
    start = entries[0]["ts"] - entries[0].get("latency_s", 0)
    cwd = json.loads((session / "session.json").read_text(encoding="utf-8"))["cwd"]

    def tidy(text: str) -> str:
        return text.replace(cwd, "~/split-bill").replace(cwd.rsplit("/", 1)[0], "~")

    out: list[tuple[float, list[Row]]] = []
    for entry in entries:
        rows: list[Row] = []
        match entry["kind"]:
            case "tool_call":
                command = tidy(json.loads(entry["args"])["command"]).splitlines()
                rows = [("", INK), (clip("$ " + command[0]), INK)]
                if len(command) > 1:
                    rows.append((f"  ... {len(command) - 1} more lines", SOFT))
            case "tool_result":
                saved = session / "log" / "outputs" / Path(entry["output"]).name
                said = [line for line in tidy(saved.read_text(encoding="utf-8")).splitlines()
                        if line.strip() and line != "PY" and not line.startswith("$ ")]
                # A heredoc's own lines are echoed in the saved output; the last lines are what it printed.
                if str(json.loads(entries[entries.index(entry) - 1]["args"])["command"]).count("\n"):
                    said = said[-2:]
                rows = [(clip("  " + line), MUTED) for line in said[:6]]
            case "assistant":
                rows = [("", INK)]
                for paragraph in entry["text"].splitlines():
                    rows += [(line, INK) for line in textwrap.wrap(paragraph.replace("`", "").replace("**", ""), COLUMNS) or [""]]
        if rows:
            out.append((entry["ts"] - start, rows))
    return out


def frame(rows: list[Row], status: Row, clock: float) -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), PAPER)
    draw = ImageDraw.Draw(image)
    body, small, bold = font("consola", 17), font("consola", 14), font("consolab", 17)
    draw.rectangle((0, 0, WIDTH, BAR), fill=BAR_FILL)
    draw.line((0, BAR, WIDTH, BAR), fill=BORDER)
    for index, colour in enumerate((ACCENT, SOFT, SOFT)):
        draw.ellipse((19 + 20 * index, 17, 29 + 20 * index, 27), fill=colour)
    draw.text((WIDTH / 2, 22), "replay of a real FreeHand run", font=small, fill=MUTED, anchor="mm")
    for index, (text, colour) in enumerate(rows[-ROWS:]):
        draw.text((24, BAR + 14 + index * LINE), text, font=bold if colour == ACCENT else body, fill=colour)
    draw.line((0, HEIGHT - 40, WIDTH, HEIGHT - 40), fill=BORDER)
    draw.text((24, HEIGHT - 20), status[0], font=small, fill=status[1], anchor="lm")
    draw.text((WIDTH - 24, HEIGHT - 20), f"{clock:4.0f} s   shown at {SPEED}x", font=small, fill=MUTED, anchor="rm")
    return image


def record(session: Path, target: Path, closing: str) -> None:
    pending = events(session)
    end = pending[-1][0]
    rows: list[Row] = [("# task: users report that bill shares do not add up. Fix split().", MUTED)]
    frames: list[Image.Image] = []
    clock = 0.0
    while clock < end + TICK_S:
        while pending and pending[0][0] <= clock:
            rows += pending.pop(0)[1]
        dots = "." * (int(clock / TICK_S) % 3 + 1)
        frames.append(frame(rows, (f"FreeHand is working{dots}", ACCENT), min(clock, end)))
        clock += TICK_S
    rows += [("", INK), (closing, ACCENT)]
    frames.append(frame(rows, ("done", MUTED), end))
    step = int(TICK_S / SPEED * 1000)
    palette = [image.convert("P", palette=Image.Palette.ADAPTIVE, colors=32) for image in frames]
    palette[0].save(target, save_all=True, append_images=palette[1:], duration=[step] * (len(frames) - 1) + [HOLD_MS],
                    loop=0, optimize=True)
    print(f"{target}: {len(frames)} frames, {(step * (len(frames) - 1) + HOLD_MS) / 1000:.0f} s, "
          f"{target.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    record(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
