"""要用到真实画面的两种贴纸：时间轴胶片条（filmstrip）、录屏浮窗（screen）。画面是 ffmpeg 图层，
外框、播放头、时间码、音波、光标是矢量（ASS，和其他贴纸同一套引擎）。

filmstrip：一排影片缩图横向排开往左卷，固定的播放头上方时间码一路跳，下面一条音波
  {"type": "sticker", "kind": "filmstrip", "t": [21.0, 25.0], "label": "RAW.mov",
   "tc": ["00:04:25", "00:45:12"]}
  · file：取缩图的影片（不写＝这支片的原始素材）；from／to：取哪一段（秒，默认整段）；count：缩图张数（默认 12）
  · tc：时间码从哪跳到哪（不写＝按 from／to 自动算）；height：缩图高（占短边，默认 0.20）；xy：中心
  · head：播放头位置（占画面宽，默认 0.32）

screen：录屏放进带阴影的圆角浮窗，可以按时间推近某一块，加一个假光标移动、点击
  {"type": "sticker", "kind": "screen", "t": [13.0, 18.0], "file": "assets/录屏.mp4", "start": 3.0,
   "zoom": [{"at": 1.2, "to": 2.0, "xy": [0.3, 0.6]}, {"at": 3.2, "to": 1.0}],
   "cursor": [[0.4, 0.8, 0.9], [1.2, 0.32, 0.58]], "clicks": [1.4]}
  · file：影片或图片；start：影片从第几秒开始；width：浮窗宽（占画面宽，默认 0.86）；aspect：高宽比（不写＝看素材）
  · zoom：每段 at（相对秒）推到 to 倍，xy 是推近的中心（窗内 0–1），dur 过渡秒数（默认 0.6）
  · cursor：[[相对秒, 窗内 x, 窗内 y], …]，光标沿着这些点移动；clicks：在这些时刻按一下（缩一下＋涟漪）
  · bar：false 关掉窗口顶上的三个小圆点
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from typing import List, Optional, Tuple

from . import env, richtext
from .sticker import (El, Group, _bo_expr, _clip_p, _lines, _u, color, ease_io, ellipse, on, poly, render, rrect,
                      shape_of, text_w, family, FONT_FALLBACK, INK, VIDEO_EXT)


# ---------------------------------------------------------------- 共用
def _probe_wh(path: str) -> Tuple[int, int]:
    try:
        info = env.probe(path)
        w, h = int(info.get("width") or 0), int(info.get("height") or 0)
        if w and h:
            return w, h
    except Exception:
        pass
    return 1920, 1080


def _dur(path: str) -> float:
    try:
        return float(env.probe(path).get("duration") or 0.0)
    except Exception:
        return 0.0


def _fmt_tc(sec: float, fps: float = 30.0) -> str:
    sec = max(0.0, sec)
    m, s = divmod(int(sec), 60)
    f = int((sec - int(sec)) * fps)
    return "%02d:%02d:%02d" % (m, s, f)


def _tc_sec(tc: str, fps: float = 30.0) -> float:
    p = [int(x) for x in str(tc).split(":")]
    while len(p) < 3:
        p = [0] + p
    return p[0] * 60 + p[1] + p[2] / fps


# ---------------------------------------------------------------- 胶片条
def _strip_geom(ov: dict, W: int, H: int) -> dict:
    U = _u(W, H)
    sc = float(ov.get("scale", 1.0))
    ch = int(U * float(ov.get("height", 0.20)) * sc) & ~1
    cw = int(ch * 0.5625 * float(ov.get("cell_aspect", 1.0))) & ~1   # 竖屏素材的缩图（9:16）
    n = int(ov.get("count", 12))
    gap = max(2, int(U * 0.004)) & ~1
    xy = ov.get("xy") or [0.5, 0.52]
    return {"ch": ch, "cw": cw, "n": n, "gap": gap, "sw": n * cw + (n - 1) * gap,
            "cy": float(xy[1]) * H, "head": float(ov.get("head", 0.32)) * W, "U": U}


def _strip_png(ov: dict, src: str, g: dict, work: str) -> str:
    a = float(ov.get("from", 0.0))
    total = _dur(src)
    b = float(ov.get("to", total or a + 30.0))
    b = max(a + 1.0, b)
    key = hashlib.sha1(json.dumps([src, os.path.getmtime(src), a, b, g["n"], g["cw"], g["ch"], g["gap"]]).encode()
                       ).hexdigest()[:12]
    d = os.path.join(work, "plates")
    os.makedirs(d, exist_ok=True)
    out = os.path.join(d, "strip_%s.png" % key)
    if os.path.isfile(out):
        return out
    n = g["n"]
    vf = ("fps=%.5f,scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,tile=%dx1:padding=%d:color=black@0"
          % (n / (b - a), g["cw"], g["ch"], g["cw"], g["ch"], n, g["gap"]))
    env.run([env.ffmpeg(), "-y", "-v", "error", "-ss", "%.3f" % a, "-t", "%.3f" % (b - a), "-i", src,
             "-vf", vf, "-frames:v", "1", out])
    return out


def _strip_speed(ov: dict, g: dict, W: int) -> float:
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    # 整条从播放头右边一点进场，到结束时卷过大约 60% 的长度
    return float(ov.get("speed", max(W * 0.15, g["sw"] * 0.6 / max(0.5, t1 - t0))))


def _strip_x0(g: dict, W: int) -> float:
    return g["head"] - g["cw"] * 0.4


def filmstrip_layers(ov: dict, th: dict, W: int, H: int, fps: float, base: str, work: str) -> List[dict]:
    src = os.path.normpath(os.path.join(base, ov.get("file") or ""))
    if not os.path.isfile(src):
        raise env.ToolError("胶片条找不到影片：%s" % src)
    g = _strip_geom(ov, W, H)
    png = _strip_png(ov, src, g, work)
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    v = _strip_speed(ov, g, W)
    x0 = _strip_x0(g, W)
    enter = W * 0.9   # 进场：从右边滑进来（0.4 秒，带一点回弹）
    x = "%.1f+%.1f*(1-%s)-%.2f*max(0\\,t-%.3f)" % (x0, enter, _bo_expr(_clip_p("t", t0, 0.40), 1.1), v, t0)
    return [{"png": png, "t0": t0, "t1": t1, "pre": "format=rgba", "x": x, "y": "%d" % int(g["cy"] - g["ch"] / 2),
             "di": 0.04, "do": 0.14}]


def filmstrip_decor(ov: dict, th: dict, W: int, H: int, fps: float, order: int) -> List[str]:
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    g = _strip_geom(ov, W, H)
    U = g["U"]
    fam = family(th.get("sticker_font") or th.get("body_font") or FONT_FALLBACK)
    v = _strip_speed(ov, g, W)
    x0 = _strip_x0(g, W)
    enter = W * 0.9
    out: List[str] = []
    grp = Group(t0, t1, 0.0, 0.0, "none", ov.get("out", "fade"), 100 + order * 100)

    def strip_x(u: float) -> float:   # 和图层同一条曲线
        from .sticker import back_out
        q = max(0.0, min(1.0, u / 0.40))
        return x0 + enter * (1 - back_out(q, 1.1)) - v * max(0.0, u)
    acc = color("pink", th)
    # 片名小标签：贴在胶片条左上角，跟着卷
    label = ov.get("label", "RAW.mov")
    if label:
        lem = U * 0.026
        lw, lh = text_w(label, lem, fam) + lem * 1.2, lem * 1.7
        lp, *_r = shape_of(rrect(0, 0, lw, lh, lem * 0.3))
        top = g["cy"] - g["ch"] / 2 - lh * 0.55

        def lab(u, lw=lw):
            return {"ox": strip_x(u) + lw / 2 + U * 0.012}
        grp.add(El("shape", 0, top, layer=1, path=lp, w=lw, h=lh, fill=_mix_hex(acc, "#000000", 0.35), bord=0.0,
                   shad=0.0, ghostable=False, windows=[(0, t1 - t0)], dyn=lab, anim="none"))
        grp.add(El("text", 0, top, layer=2, body=richtext._esc(label), em=lem, fam=fam, color="#FFFFFF",
                   windows=[(0, t1 - t0)], dyn=lambda u, lw=lw: {"ox": strip_x(u) + lw / 2 + U * 0.012}, anim="none"))
    # 音波：胶片条下方一排细柱，跟着卷
    import random
    rnd = random.Random(int(t0 * 1000) + 7)
    n_bar = int(g["sw"] / (U * 0.012))
    bars = [0.25 + 0.75 * abs(math.sin(i * 0.37) * rnd.random()) for i in range(n_bar)]
    wy = g["cy"] + g["ch"] / 2 + U * 0.012
    wh = g["ch"] * 0.30
    bw_ = U * 0.006

    def wave(u):
        sx = strip_x(u)
        cmds = []
        for i, hgt in enumerate(bars):
            x = sx + i * U * 0.012
            if x < -bw_ or x > W:
                continue
            hh = wh * hgt
            cmds += rrect(x, wy + (wh - hh) / 2, bw_, hh, bw_ / 2)
        if not cmds:
            return None
        p, _w, _h, cx, cy = shape_of(cmds)
        return {"path": p, "ox": cx, "oy": cy}
    grp.add(El("shape", 0, wy, layer=0, path="", fill=_mix_hex(acc, "#FFFFFF", 0.35), fa=0.15, bord=0.0, shad=0.0,
               ghostable=False, windows=[(0, t1 - t0)], dyn=wave, anim="none"))
    # 播放头：竖线＋上方小把手＋时间码
    hx = g["head"]
    top = g["cy"] - g["ch"] / 2 - U * 0.09
    bot = wy + wh + U * 0.01
    lw_ = max(2.0, U * 0.003)
    lp, *_r = shape_of(rrect(0, 0, lw_, bot - top, lw_ / 2))
    grp.add(El("shape", hx, (top + bot) / 2, layer=6, delay=0.15, anim="fade", path=lp, fill="#FFFFFF", bord=0.0,
               shad=0.0, ghostable=False))
    kn = U * 0.026
    kp, *_r = shape_of(rrect(0, 0, kn, kn * 1.25, kn * 0.3))
    grp.add(El("shape", hx, top, layer=7, delay=0.15, anim="pop", path=kp, fill="#FFFFFF", bord=_lines(U)[0] * 0.4,
               bc=INK, shad=0.0, ghostable=False))
    tc = ov.get("tc")
    if tc and len(tc) == 2:
        a_s, b_s = _tc_sec(tc[0]), _tc_sec(tc[1])
    else:
        a_s = float(ov.get("from", 0.0))
        b_s = a_s + (_strip_speed(ov, g, W) * (t1 - t0) / max(1.0, g["sw"])) * (float(ov.get("to", a_s + 60)) - a_s)
    tem = U * 0.040

    def tcode(u):
        q = ease_io(max(0.0, min(1.0, (u - 0.2) / max(0.3, t1 - t0 - 0.4))))
        return {"body": richtext._esc(_fmt_tc(a_s + (b_s - a_s) * q))}
    grp.add(El("text", hx, top - U * 0.05, layer=8, delay=0.15, anim="fade", body="", em=tem, fam=fam, color="#FFFFFF",
               tshad=2.0, windows=[(0.2, t1 - t0)], dyn=tcode))
    out += render(grp, fps, W, H)
    return out


def _mix_hex(a: str, b: str, k: float) -> str:
    x, y = a.lstrip("#"), b.lstrip("#")
    return "#%02X%02X%02X" % tuple(int(int(x[i:i + 2], 16) * (1 - k) + int(y[i:i + 2], 16) * k) for i in (0, 2, 4))


# ---------------------------------------------------------------- 录屏浮窗
def _screen_geom(ov: dict, W: int, H: int, base: str) -> dict:
    U = _u(W, H)
    sc = float(ov.get("scale", 1.0))
    src = os.path.normpath(os.path.join(base, ov.get("file") or ""))
    ww = int(W * float(ov.get("width", 0.86)) * sc) & ~1
    if ov.get("aspect"):
        asp = float(ov["aspect"])
    else:
        iw, ih = _probe_wh(src) if os.path.isfile(src) else (1920, 1080)
        asp = ih / float(iw)
    if ww * asp > H * 0.62 and not ov.get("width"):   # 直立的录屏：高度最多占画面 62%，不然窗口会撑满整个画面
        ww = int(H * 0.62 / asp) & ~1
    wh = int(ww * asp) & ~1
    xy = ov.get("xy") or [0.5, 0.58]   # 偏下一点：上方留给标题字幕
    bar = U * 0.045 if ov.get("bar", True) else 0.0
    return {"src": src, "ww": ww, "wh": wh, "cx": float(xy[0]) * W, "cy": float(xy[1]) * H, "bar": bar, "U": U,
            "pad": max(4, int(U * 0.010))}


def _zoom_keys(ov: dict) -> List[Tuple[float, float, float, float, float]]:
    """[(开始秒, 过渡秒, 倍率, 中心 x, 中心 y)]，第一段之前是 1 倍、置中。"""
    keys = []
    for z in ov.get("zoom") or []:
        xy = z.get("xy") or [0.5, 0.5]
        keys.append((float(z.get("at", 0.0)), float(z.get("dur", 0.6)), max(1.0, float(z.get("to", 1.0))),
                     float(xy[0]), float(xy[1])))
    return sorted(keys)


def _zoom_expr(keys, which: int) -> str:
    """which：2 倍率、3 中心 x、4 中心 y。逐段 smoothstep 接起来（t 从图层开始算）。"""
    base = {2: 1.0, 3: 0.5, 4: 0.5}[which]
    expr = "%.4f" % base
    prev = base
    for k in keys:
        a, d, val = k[0], max(0.05, k[1]), k[which]
        p = "clip((t-%.3f)/%.3f\\,0\\,1)" % (a, d)
        s = "(%s*%s*(3-2*%s))" % (p, p, p)
        expr = "(%s+(%.4f-%.4f)*%s)" % (expr, val, prev, s)
        prev = val
    return expr


def screen_layers(ov: dict, th: dict, W: int, H: int, fps: float, base: str, work: str) -> List[dict]:
    g = _screen_geom(ov, W, H, base)
    if not os.path.isfile(g["src"]):
        raise env.ToolError("录屏浮窗找不到素材：%s" % g["src"])
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    d = max(0.1, t1 - t0)
    if os.path.splitext(g["src"])[1].lower() in VIDEO_EXT:
        inp = ["-stream_loop", "-1", "-ss", "%.3f" % float(ov.get("start", 0.0)), "-t", "%.3f" % d, "-i", g["src"]]
    else:
        inp = ["-loop", "1", "-t", "%.3f" % d, "-i", g["src"]]
    ww, wh = g["ww"], g["wh"]
    keys = _zoom_keys(ov)
    z, zx, zy = _zoom_expr(keys, 2), _zoom_expr(keys, 3), _zoom_expr(keys, 4)
    # 推近：先按倍率放大（scale 每帧算），再从中心 zx, zy 裁回窗口大小（crop 的位置可以每帧变、大小不行）
    zoom = ("scale=w='trunc(%d*%s/2)*2':h='trunc(%d*%s/2)*2':eval=frame,"
            "crop=%d:%d:x='clip(iw*%s-%d/2\\,0\\,iw-%d)':y='clip(ih*%s-%d/2\\,0\\,ih-%d)'"
            % (ww, z, wh, z, ww, wh, zx, ww, ww, zy, wh, wh)) if keys else ""
    # 进场：不放大回弹（直立的大窗口一弹会撑满画面），和窗框一起轻轻往上滑进来＋淡入
    pre = ("setpts=PTS-STARTPTS,scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,%ssetsar=1,format=rgba"
           % (ww, wh, ww, wh, (zoom + ",") if zoom else ""))
    pw_, ph_ = ww, wh
    cy_img = g["cy"] + g["bar"] / 2.0
    rise = "%d*(1-%s)" % (int(H * 0.045), _bo_expr(_clip_p("t", t0, 0.34), 1.6))   # 和贴纸的 rise 同一条曲线
    return [{"input": inp, "t0": t0, "t1": t1, "pre": pre, "x": "%d" % int(g["cx"] - pw_ / 2),
             "y": "%d+%s" % (int(cy_img - ph_ / 2), rise), "di": 0.12, "do": 0.16}]


def _arrow_cursor(size: float):
    """经典箭头光标（白底黑边），尖端在 (0,0)。"""
    k = size / 100.0
    pts = [(0, 0), (0, 78), (20, 60), (34, 92), (48, 86), (34, 55), (60, 55)]
    return [(x * k, y * k) for x, y in pts]


def screen_decor(ov: dict, th: dict, W: int, H: int, fps: float, order: int, base: str = "") -> List[str]:
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    g = _screen_geom(ov, W, H, base)
    U = g["U"]
    bw, sd = _lines(U)
    ww, wh, bar, pad = g["ww"], g["wh"], g["bar"], g["pad"]
    grp = Group(t0, t1, g["cx"], g["cy"], "rise", ov.get("out", "fade"), 100 + order * 100)
    frame_col = ov.get("frame") or "#1C1C1F"
    rr = U * 0.028
    W_, H_ = ww + 2 * pad, wh + bar + 2 * pad
    # 窗框：外圈圆角实心，挖掉画面那一块（画面在图层上，框盖住它的方角）
    cm = rrect(0, 0, W_, H_, rr + pad) + rrect(pad, pad + bar, ww, wh, rr * 0.6, ccw=True)
    p, pw, ph, _a, _b = shape_of(cm)
    grp.add(El("shape", 0, 0, layer=0, path=p, w=pw, h=ph, fill=frame_col, bord=0.0, shad=sd * 1.2,
               shc="#000000", ghostable=False))
    if bar:
        for i, c in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
            dp, *_r = shape_of(ellipse(0, 0, bar * 0.16, bar * 0.16))
            grp.add(El("shape", -W_ / 2 + pad + bar * 0.55 + i * bar * 0.48, -H_ / 2 + pad + bar / 2, layer=1,
                       path=dp, fill=c, bord=0.0, shad=0.0, ghostable=False))
    # 光标
    pts = sorted([(float(a), float(x), float(y)) for a, x, y in (ov.get("cursor") or [])])
    if pts:
        cs = U * 0.060
        ar = _arrow_cursor(cs)
        cp, cpw, cph, ccx, ccy = shape_of(poly(ar))
        clicks = [float(c) for c in ov.get("clicks") or []]

        def pos(u):
            if u <= pts[0][0]:
                return pts[0][1], pts[0][2]
            for (a, x1, y1), (b, x2, y2) in zip(pts, pts[1:]):
                if a <= u <= b:
                    q = ease_io((u - a) / max(0.01, b - a))
                    return x1 + (x2 - x1) * q, y1 + (y2 - y1) * q
            return pts[-1][1], pts[-1][2]

        def press(u):
            for c in clicks:
                if 0 <= u - c < 0.18:
                    return math.sin(math.pi * (u - c) / 0.18)
            return 0.0

        def cur(u):
            fx, fy = pos(u)
            x = -ww / 2 + fx * ww
            y = -H_ / 2 + pad + bar + fy * wh
            k = press(u)
            return {"ox": x + ccx, "oy": y + ccy, "s": 1.0 - 0.15 * k}
        win = [(pts[0][0], max(pts[-1][0], max(clicks or [0])) + 0.3)]
        grp.add(El("shape", 0, 0, layer=20, delay=pts[0][0], anim="fade", path=cp, w=cpw, h=cph, fill="#FFFFFF",
                   bord=max(1.5, bw * 0.5), bc=INK, shad=sd * 0.3, shc="#000000", ghostable=False, keep_ink=True,
                   windows=win, dyn=cur))

        def ripple(u):
            for c in clicks:
                q = (u - c) / 0.38
                if 0 <= q < 1:
                    fx, fy = pos(c)
                    rr_ = U * (0.012 + 0.05 * q)
                    pp, *_r = shape_of(ellipse(0, 0, rr_, rr_) + ellipse(0, 0, rr_ * 0.78, rr_ * 0.78, ccw=True))
                    return {"path": pp, "ox": -ww / 2 + fx * ww, "oy": -H_ / 2 + pad + bar + fy * wh, "a": 1 - q}
            return None
        grp.add(El("shape", 0, 0, layer=19, path="", fill=color("pink", th), bord=0.0, shad=0.0, ghostable=False,
                   windows=[(c, c + 0.4) for c in clicks], points=clicks, dyn=ripple, anim="none"))
    return render(grp, fps, W, H)


# ---------------------------------------------------------------- 入口
def layers(ov, th, W, H, fps, base, work):
    if ov.get("kind") == "filmstrip":
        return filmstrip_layers(ov, th, W, H, fps, base, work)
    return screen_layers(ov, th, W, H, fps, base, work)


def decor(ov, th, W, H, fps, order):
    if ov.get("kind") == "filmstrip":
        return filmstrip_decor(ov, th, W, H, fps, order)
    return screen_decor(ov, th, W, H, fps, order, ov.get("_base", ""))
