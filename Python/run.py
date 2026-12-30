"""Convert an image to animated ASCII art in the terminal."""
import argparse
import os
import re
import shutil
import sys
import time

from PIL import Image, ImageOps, UnidentifiedImageError

# Dense glyph (most ink) -> blank (least ink)
RAMP = r"""$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\|()1{}[]?-_+~<>i!lI;:,"^`'. """
COLORS = {
    "cyan": (120, 215, 255), "blue": (90, 150, 255), "green": (80, 250, 123),
    "amber": (255, 176, 0), "red": (255, 90, 90), "magenta": (255, 121, 198),
    "white": (240, 240, 240),
}
RESET = "\x1b[0m"


def parse_color(value):
    value = value.strip().lower()
    if value in COLORS:
        return COLORS[value]
    hex_value = value.lstrip("#")
    if re.fullmatch(r"[0-9a-f]{6}", hex_value):
        return tuple(int(hex_value[i:i + 2], 16) for i in (0, 2, 4))
    raise argparse.ArgumentTypeError(
        f"use a hex value like ff8800, or one of: {', '.join(COLORS)}")


def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or greater")
    return number


def non_negative_float(value):
    number = float(value)
    if not 0 <= number < float("inf"):
        raise argparse.ArgumentTypeError("must be 0 or greater")
    return number


def positive_float(value):
    number = non_negative_float(value)
    if number == 0:
        raise argparse.ArgumentTypeError("must be greater than 0")
    return number


def parse_args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", nargs="?", help="image path (prompts if omitted)")
    p.add_argument("-w", "--width", type=positive_int,
                   help="columns (default: terminal width, max 120)")
    p.add_argument("-a", "--aspect", type=positive_float, default=0.5,
                   help="height correction, usually 0.5 to 0.55 (default: 0.5)")
    p.add_argument("-i", "--invert", action="store_true",
                   help="invert the ramp, for light terminal backgrounds")
    p.add_argument("-c", "--color", type=parse_color, default="cyan",
                   help=f"hex (ff8800) or: {', '.join(COLORS)}")
    p.add_argument("--no-color", action="store_true", help="disable color")
    p.add_argument("-m", "--mode", choices=("line", "char"), default="line",
                   help="reveal line by line or character by character")
    p.add_argument("-d", "--delay", type=non_negative_float,
                   help="seconds per step (default: 0.02 line, 0.0005 char)")
    return p.parse_args()


def clean_path(raw):
    """Handle quotes and the '& ' prefix added by PowerShell drag and drop."""
    raw = raw.strip()
    if raw.startswith("& "):
        raw = raw[2:].strip()
    return os.path.expanduser(raw.strip("\"'"))


def enable_ansi():
    if os.name != "nt":
        return
    try:
        from colorama import just_fix_windows_console
        just_fix_windows_console()
    except ImportError:
        os.system("")  # Switches on ANSI processing in Windows 10+ consoles


def image_to_ascii(path, width, aspect, invert):
    with Image.open(path) as source:
        img = ImageOps.exif_transpose(source).convert("RGBA")
    # Transparent areas take the background tone, so they render as blanks
    background = Image.new("RGBA", img.size, "white" if invert else "black")
    gray = Image.alpha_composite(background, img).convert("L")

    height = max(1, round(gray.height / gray.width * width * aspect))
    gray = gray.resize((width, height), Image.Resampling.LANCZOS)

    # Dark background: bright pixel = dense glyph. Light background: opposite.
    ramp = RAMP if invert else RAMP[::-1]
    table = [ramp[v * (len(ramp) - 1) // 255] for v in range(256)]
    pixels = gray.tobytes()
    return ["".join(table[v] for v in pixels[y * width:(y + 1) * width])
            for y in range(height)]


def animate(lines, color, mode, delay):
    out = sys.stdout
    try:
        if color:
            out.write("\x1b[38;2;{};{};{}m".format(*color))
        for line in lines:
            if mode == "char":
                for ch in line:
                    out.write(ch)
                    out.flush()
                    time.sleep(delay)
                out.write("\n")
            else:
                out.write(line + "\n")
                out.flush()
                time.sleep(delay)
    finally:
        if color:
            out.write(RESET)
        out.flush()


def main():
    args = parse_args()
    path = clean_path(args.image or input("Image path: "))
    if not path:
        sys.exit("Error: no image path given.")

    # One spare column prevents automatic wrapping at the right edge
    columns = shutil.get_terminal_size((121, 30)).columns
    width = args.width or max(1, min(columns - 1, 120))
    delay = args.delay
    if delay is None:
        delay = 0.0005 if args.mode == "char" else 0.02

    try:
        lines = image_to_ascii(path, width, args.aspect, args.invert)
    except FileNotFoundError:
        sys.exit(f"Error: file not found: {path}")
    except UnidentifiedImageError:
        sys.exit(f"Error: not a supported image: {path}")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        sys.exit(f"Error: could not read image: {exc}")

    use_color = not args.no_color and sys.stdout.isatty()
    if use_color:
        enable_ansi()
    animate(lines, args.color if use_color else None, args.mode, delay)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped.")