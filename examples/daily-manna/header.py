"""Build images/header.png: artwork with the title set over it.

The artwork comes from images/header-art.jpg (made with Nano Banana, the
Gemini image model). Text is set here, not by the image model, so it is
always spelled right. With no artwork, a plain dark background is used.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.image as mpimg
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).parent
ART = ROOT / "images" / "header-art.jpg"
OUT = ROOT / "images" / "header.png"
W, H = 16, 4.6  # inches; about 3.5:1


def background(ax) -> None:
    if ART.exists():
        img = mpimg.imread(ART)
        h, w = img.shape[:2]
        keep = int(w * H / W)  # crop height to the banner ratio
        top = max(0, (h - keep) // 2)
        ax.imshow(img[top : top + keep], extent=(0, 1, 0, 1), aspect="auto")
    else:
        x = np.linspace(0, 1, 800)
        grad = np.tile(x, (200, 1))
        ax.imshow(grad, extent=(0, 1, 0, 1), aspect="auto", cmap="copper", vmin=-0.6, vmax=1.6)
    # dark fade on the left so the title reads on any artwork
    fade = np.tile(np.clip(1.15 - np.linspace(0, 1, 800) * 1.6, 0, 0.85), (200, 1))
    rgba = np.zeros((200, 800, 4))
    rgba[..., 3] = fade
    ax.imshow(rgba, extent=(0, 1, 0, 1), aspect="auto")


def main() -> None:
    fig = plt.figure(figsize=(W, H), dpi=150)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_axis_off()
    background(ax)
    ax.text(
        0.045,
        0.70,
        "DAILY MANNA",
        color="#f3c98b",
        fontsize=20,
        fontweight="bold",
        family="DejaVu Sans",
        alpha=0.95,
    )
    ax.text(
        0.045,
        0.43,
        "A digital twin of a\nsourdough micro-bakery",
        color="white",
        fontsize=40,
        fontweight="bold",
        linespacing=1.1,
        va="center",
    )
    ax.text(
        0.045,
        0.16,
        "Real orders  ·  real recipes  ·  real costs  ·  built with twinflow",
        color="#e8e2d8",
        fontsize=15,
    )
    fig.savefig(OUT, dpi=150)
    print(OUT)


if __name__ == "__main__":
    main()
