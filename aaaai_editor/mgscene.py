"""整屏讲解场景的底：一圈圈同心圆（像水波，内缘暗、外缘亮），颜色跟着风格走。

用在两个地方：
  · 贴纸 kind "scene"：整屏盖住画面，其他贴纸（输入框、进度卡、漏斗……）叠在上面演
      {"type": "sticker", "kind": "scene", "t": [10, 14], "tone": "dark"}     // tone：dark｜light
  · 卡片接管 frame 的底：{"type": "frame", ..., "bg": "rings"}（或 "rings_light"）
一张 PNG 按颜色与尺寸缓存，只算一次。
"""
from __future__ import annotations

import hashlib
import os
from typing import Tuple

from . import env


def _rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _mix(a: str, b: str, k: float) -> str:
    x, y = _rgb(a), _rgb(b)
    return "#%02X%02X%02X" % tuple(int(x[i] * (1 - k) + y[i] * k) for i in range(3))


def tone_color(th: dict, tone: str) -> str:
    """场景底色：dark＝强调色压到很深（像深绿底）；light＝强调色淡到几乎白（像薄荷白）。"""
    from .sticker import color
    acc = color("pink", th)
    if tone == "light":
        return _mix(acc, "#FFFFFF", 0.90)
    # 深底：风格的深色为主、只带一点强调色（金色／琥珀强调色混太多会变成脏脏的橄榄棕）
    deep = color("navy", th)
    _r, _g, _b = _rgb(acc)
    hue_rich = max(_r, _g, _b) - min(_r, _g, _b) > 90 and not (_r > 180 and _g > 120 and _b < 110)
    return _mix(_mix(deep, "#000000", 0.25), acc, 0.30 if hue_rich else 0.10)


def rings_png(W: int, H: int, base: str, light: bool, work: str, cx: float = 0.5, cy: float = 0.55,
              step: float = 0.085) -> str:
    """同心圆底图（PNG）。每一圈从内缘暗到外缘亮（锯齿渐变再柔一点），整体加一点暗角。"""
    key = hashlib.sha1(("%d|%d|%s|%d|%.3f|%.3f|%.3f|v2" % (W, H, base, light, cx, cy, step)).encode()).hexdigest()[:12]
    d = os.path.join(work, "plates")
    os.makedirs(d, exist_ok=True)
    out = os.path.join(d, "rings_%s.png" % key)
    if os.path.isfile(out):
        return out
    r, g, b = _rgb(base)
    U = min(W, H)
    st = U * step
    X0, Y0 = W * cx, H * cy
    far = ((max(X0, W - X0)) ** 2 + (max(Y0, H - Y0)) ** 2) ** 0.5
    amp, lo = (0.07, 0.955) if light else (0.22, 0.86)
    vig = 0.06 if light else 0.22
    dist = "hypot(X-%.1f\\,Y-%.1f)" % (X0, Y0)
    f = "pow(mod(%s\\,%.2f)/%.2f\\,1.5)" % (dist, st, st)       # 每圈里的位置 0→1
    m = "(%.3f+%.3f*%s)*(1-%.3f*min(1\\,%s/%.1f))" % (lo, amp, f, vig, dist, far)
    # 深底很暗时乘法几乎看不出圈：再加一点亮度（每圈外缘亮一些），近黑的风格也看得到水波
    add = 0 if light else max(0, 26 - (r + g + b) // 12)
    pl = "+%d*%s" % (add, f) if add else ""
    expr = ("geq=r='clip(%d*%s%s\\,0\\,255)':g='clip(%d*%s%s\\,0\\,255)':b='clip(%d*%s%s\\,0\\,255)'"
            % (r, m, pl, g, m, pl, b, m, pl))
    env.run([env.ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=%dx%d" % (W, H),
             "-vf", "format=rgb24,%s,gblur=sigma=%.1f" % (expr, max(1.0, U * 0.0025)), "-frames:v", "1", out])
    return out


def scene_layer(ov: dict, th: dict, W: int, H: int, work: str) -> dict:
    """贴纸 kind scene 的图层：整屏同心圆，淡入淡出很短（像硬切进讲解画面）。"""
    tone = ov.get("tone", "dark")
    base = ov.get("color") or tone_color(th, tone)
    xy = ov.get("center") or [0.5, 0.55]
    png = rings_png(W, H, base, tone == "light", work, float(xy[0]), float(xy[1]))
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    # 硬切、不淡入淡出：两段场景接在一起时淡出淡入会在中间闪出一帧原画面
    return {"png": png, "t0": t0, "t1": t1, "pre": "format=rgba", "x": "0", "y": "0", "di": 0.0, "do": 0.0}
