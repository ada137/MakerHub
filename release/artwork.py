"""Original MakerHub mark for Explorer, taskbar and window icons."""

from pathlib import Path

from PIL import Image, ImageDraw


def draw_icon(path: Path) -> None:
    icon = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(icon)
    draw.rounded_rectangle((4, 4, 251, 251), radius=52, fill="#143044")
    draw.polygon([(43, 76), (78, 56), (128, 104), (178, 56), (213, 76),
                  (213, 179), (177, 200), (177, 108), (128, 155), (79, 108),
                  (79, 200), (43, 179)], fill="#F1F8FA")
    draw.polygon([(128, 169), (150, 182), (150, 207), (128, 220),
                  (106, 207), (106, 182)], fill="#42D6B0")
    icon.save(path, sizes=[(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
