"""Bloom and large type over the Blender render.

Usage: python3 compose.py <render.png> <out.png> [geist|doto]   (default geist)

Reddit shows the banner about 424 px wide in the profile card, so all type is
sized to stay legible at roughly 22% scale. No small labels.
"""
import sys
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
src, out = sys.argv[1:3]
head_face = sys.argv[3] if len(sys.argv) > 3 else "geist"
img = Image.open(src).convert("RGB")
W, H = img.size
s = W / 1920

# bloom: blur only what is already bright, at two radii
bright = img.point(lambda v: max(0, v - 70) * 2)
for radius, gain in ((6, 0.9), (28, 0.8)):
    halo = bright.filter(ImageFilter.GaussianBlur(radius * s)).point(lambda v, g=gain: int(v * g))
    img = ImageChops.screen(img, halo)

SS = 2
k = s * SS
layer = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
d = ImageDraw.Draw(layer)

def fit(path, text, width, axes=None):
    """Largest size at which text spans `width` (in 1920-wide units)."""
    size = 400
    while True:
        f = ImageFont.truetype(str(HERE / "fonts" / path), round(size * k))
        if axes:
            f.set_variation_by_axes(axes)
        if d.textlength(text, font=f) <= width * k:
            return f
        size -= 2

RIGHT = 1840            # 80 px safe margin from the card's crop
BLOCK = 1000            # width of the type block
if head_face == "doto":
    head = fit("Doto.ttf", "Builder106", BLOCK, [100, 900])
else:
    head = fit("Geist.ttf", "Builder106", BLOCK, [700])
url = fit("GeistMono.ttf", "github.com/Builder106", BLOCK, [560])

d.text((RIGHT * k, 340 * k), "Builder106", font=head, fill="#F4F7FA", anchor="rs")
d.text((RIGHT * k, 448 * k), "github.com/Builder106", font=url, fill="#F2A65A", anchor="rs")

layer = layer.resize((W, H), Image.LANCZOS)
img = img.convert("RGBA")
img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(7 * s)))  # soft halo
img.alpha_composite(layer)
# 8-bit palette keeps the file well under Reddit's 500 KB banner limit
img.convert("RGB").quantize(256, method=Image.Quantize.MEDIANCUT,
                            dither=Image.Dither.FLOYDSTEINBERG).save(out, optimize=True)
