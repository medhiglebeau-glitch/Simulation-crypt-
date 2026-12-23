"""Pose une image 3D sur la photo, derrière les montants de porte et les tuyaux."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from commun import *
PHOTO = [Image.open(f"{ICI}/photos/photo{i+1}.jpg").convert("RGB") for i in range(3)]
def devant(i):
    m = Image.new("L", (W, H), 0); d = ImageDraw.Draw(m)
    for p in POLY[i]: d.polygon(p, fill=255)
    for l in TUBES[i]: d.line(l, fill=255, width=11, joint="curve")
    return m.filter(ImageFilter.GaussianBlur(1.2))
DEVANT = {i: devant(i) for i in (0, 1)}
def composer(i, fichier):
    c = Image.open(fichier).convert("RGBA").resize((W, H), Image.LANCZOS); im = BASE[i].copy(); im.paste(c, (0, 0), c.getchannel("A")); im.paste(PHOTO[i], (0, 0), DEVANT[i]); return im
def sans_cale():
    """Photo 2 sans la cale en bois posée au sol : la natte redressée est reprojetée à sa place."""
    t = np.asarray(Image.open(f"{ICI}/textures/natte.png").convert("RGB")).astype(np.float32); R, o = camera(1); inv = np.linalg.inv(homographie(R, o))
    x, y = np.meshgrid(np.arange(0, 420)+.5, np.arange(1560, 1800)+.5); q = np.stack([x, y, np.ones_like(x)], -1)@inv.T; X, Y = q[..., 0]/q[..., 2], q[..., 1]/q[..., 2]
    c = np.clip(((X-X0)/MM).astype(int), 0, t.shape[1]-1); l = np.clip(((Y1-Y)/MM).astype(int), 0, t.shape[0]-1); p = PHOTO[1].copy(); z = p.copy(); z.paste(Image.fromarray(t[l, c].astype(np.uint8)), (0, 1560))
    m = Image.new("L", (W, H), 0); ImageDraw.Draw(m).polygon([(40, 1596), (138, 1606), (296, 1676), (298, 1748), (130, 1752)], fill=255); p.paste(z, (0, 0), m.filter(ImageFilter.GaussianBlur(5))); p.paste(PHOTO[1], (0, 0), DEVANT[1]); return p
BASE = [PHOTO[0], sans_cale()]
