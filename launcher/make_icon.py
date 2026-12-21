"""Build the original Radar icon; Pillow is needed only by the builder."""
from PIL import Image, ImageDraw

im = Image.new("RGBA", (256, 256))
d = ImageDraw.Draw(im)
d.rounded_rectangle((8, 8, 248, 248), radius=58, fill="#131f30")
d.rounded_rectangle((9, 9, 247, 247), radius=57, outline="#3a566b", width=4)
d.ellipse((45, 45, 211, 211), fill="#173a43", outline="#83dce4", width=6)
d.ellipse((72, 72, 184, 184), outline="#5bb6c0", width=5)
d.ellipse((99, 99, 157, 157), outline="#4a8997", width=5)
d.polygon([(128, 128), (152, 50), (188, 70)], fill="#2e675b")
d.line([(128, 128), (181, 73)], fill="#b9f29a", width=8)
d.ellipse((121, 121, 135, 135), fill="#b9f29a")
d.ellipse((160, 146, 177, 163), fill="#b9f29a")
im.save("radar.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
