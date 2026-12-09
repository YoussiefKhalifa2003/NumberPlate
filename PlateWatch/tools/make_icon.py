"""Draw assets/PlateWatch.ico (sand tile, white plate, emerald dot) for the .exe. Build-time only."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "PlateWatch.ico"
SAND = (201, 164, 92, 255)
INK = (14, 26, 23, 255)
EMERALD = (15, 76, 67, 255)
WHITE = (255, 255, 255, 255)


def draw(size: int = 1024) -> Image.Image:
    s = size / 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([2 * s, 2 * s, 62 * s, 62 * s], radius=16 * s, fill=SAND)
    d.rounded_rectangle([11 * s, 20 * s, 53 * s, 44 * s], radius=5 * s, fill=WHITE, outline=INK, width=round(2.5 * s))
    d.line([22 * s, 20 * s, 22 * s, 44 * s], fill=INK, width=round(2.5 * s))
    d.ellipse([13.9 * s, 29.4 * s, 19.1 * s, 34.6 * s], fill=EMERALD)
    try:
        font = ImageFont.truetype("segoeuib.ttf", round(19 * s))
    except OSError:
        font = ImageFont.load_default()
    d.text((37.5 * s, 32 * s), "P", fill=INK, font=font, anchor="mm")
    return img


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    big = draw()
    big.save(OUT, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
