from pathlib import Path

import pytest
from PIL import Image, ImageDraw


def make_image(path: Path, size=(200, 150), seed: int = 0, fmt: str | None = None) -> Path:
    """Draw a deterministic picture so different seeds look different."""
    img = Image.new("RGB", size, (seed * 37 % 256, 80, 160))
    draw = ImageDraw.Draw(img)
    w, h = size
    for k in range(6):
        x = (seed * 53 + k * 29) % w
        y = (seed * 17 + k * 41) % h
        draw.ellipse([x, y, x + w // 4, y + h // 4], fill=((k * 70) % 256, (seed * 90) % 256, 30))
    draw.rectangle([0, 0, w // 3, h // 2], fill=(255 - seed * 20 % 256, 255, 0))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format=fmt)
    return path


@pytest.fixture
def make_img():
    return make_image


@pytest.fixture
def cli():
    """Run the medup CLI: cli("image", path, "--json") -> click Result."""
    from click.testing import CliRunner

    from medup.cli import main

    return lambda *args, input=None: CliRunner().invoke(
        main, [str(a) for a in args], input=input
    )
