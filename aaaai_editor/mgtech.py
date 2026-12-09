"""讲工具／科技常用的动画卡片（sticker 的 kind，矢量，颜色跟着风格走）：

prompt    AI 输入框：逐字打出指令、按送出；可接「正在进行…」＋停止键、光标按下停止
  {"type": "sticker", "kind": "prompt", "t": [4, 9], "text": "用我的风格剪这支片", "working": "正在剪你的片",
   "stop_at": 3.6, "chip": "要 Pro 或以上"}
  · send_at：送出时刻（不写＝打完字后 0.3 秒）；stopped：按停止后显示的字（默认「已停止」）
progress  进度卡：转圈＋「生成中」＋进度条＋百分比一路跳；可在 slash_at 被斜斜劈开
  {"type": "sticker", "kind": "progress", "t": [10, 13], "from": 4, "to": 23, "label": "生成中", "slash_at": 2.2}
tracks    轨道条：画面／字幕／特效／音乐几条彩色轨道斜着滑进来，播放头往右走，speed_at 出现 >>>> 加速箭头
  {"type": "sticker", "kind": "tracks", "t": [30, 33], "items": ["画面", "字幕", "特效", "音乐"], "speed_at": 1.4}
repo      仓库卡：名称＋说明＋Private／Public 标签＋授权；public_at 锁头打开、变 Public、下面长出分支线
  {"type": "sticker", "kind": "repo", "t": [34, 37], "name": "my-cut", "desc": "看得懂的 AI 剪辑界面",
   "license": "MIT License", "public_at": 1.0}
droplist  结尾清单：大标题下一条竖线，胶囊一颗颗沿线掉下来
  {"type": "sticker", "kind": "droplist", "t": [40, 43], "kicker": "留言", "title": "MYCUT",
   "items": [{"text": "安装教程", "icon": "pencil"}, {"text": "GitHub 的 link", "icon": "link"}, "都发给你"],
   "footer": "Mac 要 M1 或以上"}
code      代码墙：满屏代码往上卷，前面一个终端小窗逐行打出
  {"type": "sticker", "kind": "code", "t": [0, 3], "lines": ["..."], "term": ["$ ffmpeg ...", "error: ..."]}
scribble  乱线变直线：一团乱线画出来，untangle_at 被拉成一条直线
  {"type": "sticker", "kind": "scribble", "t": [8, 11], "untangle_at": 1.2}
wireframe 线框组装：线条一笔笔画出编辑器的框架，时间轴的彩色条弹进来；给 file 会在 shot_at 换成真截图
  {"type": "sticker", "kind": "wireframe", "t": [11, 14], "file": "assets/截图.png", "shot_at": 2.2}
"""
from __future__ import annotations

import math
import random
from typing import List, Optional, Sequence, Tuple

from . import richtext
from .sticker import (El, Group, INK, _cl, _icon, _lines, _mix, _pill, arc_band, color, ease_io, ease_out, ellipse,
                      on, poly, render, rrect, shape_of, stroke, text_w)

MONO = "Menlo"


def _spark(size: float):
    """八角小星（AI 助手图标那种），中心在 (0,0)。"""
    cm = []
    for k in range(8):
        a = math.pi * k / 4
        ln = size * (0.5 if k % 2 == 0 else 0.40)
        cm += stroke((0, 0), (math.cos(a) * ln, math.sin(a) * ln), size * 0.16)
    return cm


def _arrow_up(size: float):
    return (stroke((0, size * 0.32), (0, -size * 0.30), size * 0.14)
            + stroke((-size * 0.26, -size * 0.04), (0, -size * 0.32), size * 0.14)
            + stroke((size * 0.26, -size * 0.04), (0, -size * 0.32), size * 0.14))


def _cursor_pts(size: float):
    k = size / 100.0
    return [(x * k, y * k) for x, y in [(0, 0), (0, 78), (20, 60), (34, 92), (48, 86), (34, 55), (60, 55)]]


# ---------------------------------------------------------------- AI 输入框
def prompt_times(ov: dict) -> Tuple[float, float, float, Optional[float]]:
    """(开始打字, 每字间隔, 送出时刻, 按停止时刻)。"""
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    txt = str(ov.get("text") or "")
    step = float(ov.get("type_speed") or min(0.08, 0.45 * (t1 - t0) / max(1, len(txt))))
    send = float(ov["send_at"]) if ov.get("send_at") is not None else 0.30 + step * len(txt) + 0.30
    stop = float(ov["stop_at"]) if ov.get("stop_at") is not None else None
    return 0.30, step, send, stop


def _prompt(ov, th, W, H, U, fam, cx, cy, layer, sc) -> Group:
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    g = Group(t0, t1, cx, cy, ov.get("anim", "rise"), ov.get("out", "fade"), layer)
    em = U * 0.042 * sc
    w, h = U * float(ov.get("width", 0.82)) * sc, em * 2.5
    bw, sd = _lines(U)
    p, pw, ph, _a, _b = shape_of(rrect(0, 0, w, h, h * 0.32))
    g.add(El("shape", 0, 0, layer=0, path=p, w=pw, h=ph, fill="#FFFFFF", bord=bw * 0.7, shad=sd * 0.8))
    acc = color("pink", th)
    ip, *_r = shape_of(_spark(em * 1.15))
    ix = -w / 2 + h * 0.48
    g.add(El("shape", ix, 0, layer=1, path=ip, fill=acc, bord=0.0, shad=0.0, ghostable=False))
    start, step, send, stop = prompt_times(ov)
    txt = str(ov.get("text") or "")
    bs = h * 0.62
    bx = w / 2 - h * 0.19 - bs / 2
    tx0 = ix + em * 0.95
    maxw = bx - bs / 2 - em * 0.4 - tx0
    while len(txt) > 1 and text_w(txt, em * 0.86, fam) > maxw:
        txt = txt[:-1]
    tem = em * 0.86
    tw = text_w(txt + "|", tem, fam)

    def body(u):
        if u >= send:
            return None
        n_ = max(0, min(len(txt), int(math.floor((u - start) / step)) + 1)) if u >= start else 0
        on_ = int(u * 3) % 2 == 0 or n_ < len(txt)
        return {"body": "{\\alpha{A}}%s{\\c&H8A8A8E&\\alpha%s}|{\\alpha&HFF&}%s" % (
            richtext._esc(txt[:n_]), "{A}" if on_ else "&HFF&", richtext._esc(txt[n_:]))}
    g.add(El("text", tx0 + tw / 2, 0, layer=2, body="", em=tem, fam=fam, color=INK, bold=False, until=send,
             windows=[(start, send)], points=[start + step * k for k in range(len(txt) + 1)], dyn=body))
    working = ov.get("working")
    if working:
        wt = str(working)
        ww_ = text_w(wt, tem, fam)

        g.add(El("text", tx0 + ww_ / 2, 0, layer=2, delay=send, anim="fade", body=richtext._esc(wt), em=tem, fam=fam,
                 color="#3A3A3E", bold=False, until=stop))
        if stop is not None:
            st_ = str(ov.get("stopped", "已停止"))
            g.add(El("text", tx0 + text_w(st_, tem, fam) / 2, 0, layer=2, delay=stop, anim="fade",
                     body=richtext._esc(st_), em=tem, fam=fam, color="#8A8A8E", bold=False))
    # 送出键：打字时灰、打完亮成强调色；送出后变停止键（深色方块）
    sp, *_r = shape_of(rrect(0, 0, bs, bs, bs * 0.30))
    ap, *_r = shape_of(_arrow_up(bs * 0.62))
    typed_done = start + step * len(txt)
    g.add(El("shape", bx, 0, layer=3, path=sp, fill="#E4E4E7", bord=0.0, shad=0.0, ghostable=False, until=typed_done))
    g.add(El("shape", bx, 0, layer=4, path=ap, fill="#A1A1AA", bord=0.0, shad=0.0, ghostable=False, until=typed_done))
    g.add(El("shape", bx, 0, layer=3, delay=typed_done, anim="pop", path=sp, fill=acc, bord=0.0, shad=0.0,
             ghostable=False, until=send if working else None))
    g.add(El("shape", bx, 0, layer=4, delay=typed_done, anim="pop", path=ap, fill=on(acc, th), bord=0.0, shad=0.0,
             ghostable=False, until=send if working else None))
    if working:
        def press(u):
            if stop is not None and 0 <= u - stop < 0.2:
                return {"s": 1.0 - 0.12 * math.sin(math.pi * (u - stop) / 0.2)}
            return {}
        win = [(stop, stop + 0.22)] if stop is not None else []
        g.add(El("shape", bx, 0, layer=3, delay=send, anim="pop", path=sp, fill="#18181B", bord=0.0, shad=0.0,
                 ghostable=False, windows=win, dyn=press))
        qp, *_r = shape_of(rrect(0, 0, bs * 0.34, bs * 0.34, bs * 0.06))
        g.add(El("shape", bx, 0, layer=4, delay=send, anim="pop", path=qp, fill="#FFFFFF", bord=0.0, shad=0.0,
                 ghostable=False, windows=win, dyn=press))
        if stop is not None:   # 按了停止：停止键收掉，回到灰色送出键
            for el in g.els[-2:]:
                el.until = stop + 0.22
            g.add(El("shape", bx, 0, layer=3, delay=stop + 0.22, anim="pop", path=sp, fill="#E4E4E7", bord=0.0,
                     shad=0.0, ghostable=False))
            g.add(El("shape", bx, 0, layer=4, delay=stop + 0.22, anim="pop", path=ap, fill="#A1A1AA", bord=0.0,
                     shad=0.0, ghostable=False))
        if stop is not None:   # 光标从右下滑过来按停止
            cs = U * 0.055
            cp, cpw, cph, ccx, ccy = shape_of(poly(_cursor_pts(cs)))
            sx, sy = bx + U * 0.20, h * 2.2

            def cur(u):
                q = ease_io(_cl((u - (stop - 0.55)) / 0.45))
                k = math.sin(math.pi * _cl((u - stop) / 0.2)) if u >= stop else 0.0
                x = sx + (bx + bs * 0.1 - sx) * q
                y = sy + (bs * 0.1 - sy) * q
                return {"ox": x + ccx, "oy": y + ccy, "s": 1.0 - 0.15 * k}
            g.add(El("shape", sx, sy, layer=20, delay=max(send, stop - 0.6), anim="fade", path=cp, w=cpw, h=cph,
                     fill="#FFFFFF", bord=max(1.5, bw * 0.5), bc=INK, shad=0.0, ghostable=False, keep_ink=True,
                     windows=[(stop - 0.6, stop + 0.3)], dyn=cur))
    chip = ov.get("chip")
    if chip:
        cem = em * 0.62
        cw_ = text_w(str(chip), cem, fam) + cem * 1.3
        _pill(g, str(chip), cem, fam, _mix(acc, "#FFFFFF", 0.0), th, -w / 2 + cw_ / 2 + U * 0.01,
              -h / 2 - cem * 1.25, 0.0, 30, delay=0.12, anim="pop", padx=0.55, pady=0.30, U=U)
    return g


# ---------------------------------------------------------------- 进度卡
def _progress(ov, th, W, H, U, fam, cx, cy, layer, sc) -> Group:
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    g = Group(t0, t1, cx, cy, ov.get("anim", "pop"), ov.get("out", "fade"), layer)
    w, h = U * 0.44 * sc, U * 0.50 * sc
    bw, sd = _lines(U)
    acc = color("pink", th)
    fill = color(ov.get("fill") or "white", th)
    txt = on(fill, th)
    slash = float(ov["slash_at"]) if ov.get("slash_at") is not None else None
    p, pw, ph, _a, _b = shape_of(rrect(0, 0, w, h, U * 0.04))
    g.add(El("shape", 0, 0, layer=0, path=p, w=pw, h=ph, fill=fill, bord=bw * 0.7, shad=sd, until=slash))
    # 转圈：一段 270° 的弧一直转，底下一圈淡色
    r = w * 0.17
    yc = -h * 0.20
    tp, *_r = shape_of(arc_band(0, 0, r * 0.80, r, 0, 359.99))
    g.add(El("shape", 0, yc, layer=1, path=tp, fill=_mix(acc, fill, 0.82), bord=0.0, shad=0.0, ghostable=False,
             until=slash))

    def spin(u):
        a0 = (u * 420.0) % 360.0
        pp, _w, _h, ccx, ccy = shape_of(arc_band(0, 0, r * 0.80, r, a0, a0 + 100.0, 24))
        return {"path": pp, "ox": ccx, "oy": yc + ccy}
    g.add(El("shape", 0, yc, layer=2, path="", fill=acc, bord=0.0, shad=0.0, ghostable=False, until=slash,
             windows=[(0, (slash or (t1 - t0)))], dyn=spin))
    em = U * 0.036 * sc
    g.add(El("text", 0, h * 0.05, layer=3, body=richtext._esc(str(ov.get("label", "生成中"))), em=em, fam=fam,
             color=txt, until=slash))
    bwid, bh = w * 0.70, U * 0.012
    by = h * 0.17
    tr, *_r = shape_of(rrect(0, 0, bwid, bh, bh / 2))
    g.add(El("shape", 0, by, layer=3, path=tr, fill=_mix(acc, fill, 0.85), bord=0.0, shad=0.0, ghostable=False,
             until=slash))
    v0, v1 = float(ov.get("from", 0)), float(ov.get("to", 23))
    run_ = max(0.3, (slash or (t1 - t0)) - 0.25)

    def val(u):
        return v0 + (v1 - v0) * _cl((u - 0.15) / run_)

    def bar(u):
        q = val(u) / 100.0
        ww = max(bh, bwid * q)
        pp, *_r = shape_of(rrect(0, 0, ww, bh, bh / 2))
        return {"path": pp, "ox": -bwid / 2 + ww / 2, "oy": by}
    g.add(El("shape", 0, by, layer=4, path="", fill=acc, bord=0.0, shad=0.0, ghostable=False, until=slash,
             windows=[(0.15, 0.15 + run_ + 0.05)], dyn=bar))
    nem = U * 0.068 * sc

    def num(u):
        return {"body": richtext._esc("%d%%" % int(round(val(u))))}
    g.add(El("text", 0, h * 0.33, layer=4, body="", em=nem, fam=fam, color=txt, until=slash,
             windows=[(0.15, 0.15 + run_ + 0.05)], dyn=num))
    if slash is not None:   # 一刀斜劈：卡片分成两半往两边散开、淡掉，刀口一道白光
        ya, yb = h * 0.15, -h * 0.10   # 刀口：左边低、右边高
        top = [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, yb), (-w / 2, ya)]
        bot = [(-w / 2, ya), (w / 2, yb), (w / 2, h / 2), (-w / 2, h / 2)]
        slope = (yb - ya) / w
        x1, x2 = -w * 0.62, w * 0.62
        y1, y2 = ya + (x1 + w / 2) * slope, ya + (x2 + w / 2) * slope
        for half, sgn in ((top, -1), (bot, 1)):
            hp, hw, hh, hcx, hcy = shape_of(poly(half))

            def mv(u, hcx=hcx, hcy=hcy, sgn=sgn):
                q = ease_out(_cl((u - slash) / 0.55))
                return {"ox": hcx + sgn * w * 0.05 * q, "oy": hcy + sgn * h * 0.10 * q, "rot": sgn * 6 * q,
                        "a": 1.0 - 0.9 * _cl((u - slash - 0.15) / 0.45)}
            g.add(El("shape", hcx, hcy, layer=5, delay=slash, anim="none", path=hp, w=hw, h=hh, fill=fill,
                     bord=bw * 0.7, shad=sd, windows=[(slash, slash + 0.65)], dyn=mv))
        fl, *_r = shape_of(stroke((x1, y1), (x2, y2), U * 0.010))

        def flash(u):
            q = (u - slash) / 0.28
            return None if q >= 1 else {"a": 1 - q}
        g.add(El("shape", 0, (y1 + y2) / 2, layer=9, delay=slash, anim="none", path=fl, fill="#FFFFFF", bord=0.0,
                 shad=0.0, ghostable=False, windows=[(slash, slash + 0.3)], dyn=flash))
    return g


# ---------------------------------------------------------------- 轨道条
TRACK_COLS = ("#2BA37A", "#D9534F", "#7B5CD6", "#3B82F6", "#E0A93B", "#14B8A6")


def _tracks(ov, th, W, H, U, fam, cx, cy, layer, sc) -> Group:
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    g = Group(t0, t1, cx, cy, "none", ov.get("out", "fade"), layer)
    items = [x if isinstance(x, dict) else {"label": str(x)} for x in (ov.get("items") or ["画面", "字幕", "特效", "音乐"])]
    n = len(items)
    em = U * 0.040 * sc
    lh = em * 2.1
    left = -W * 0.36
    acc = color("pink", th)
    cols = [acc] + [c for c in TRACK_COLS if c.upper() != acc.upper()]
    span = W * 0.80
    for i, it in enumerate(items):
        y = (i - (n - 1) / 2.0) * lh
        x = left + i * U * 0.07
        at = 0.10 + 0.14 * i
        col = color(it["fill"], th) if it.get("fill") else cols[i % len(cols)]
        lane, *_r = shape_of(rrect(0, 0, span - (x - left), lh * 0.70, lh * 0.18))
        lw_ = span - (x - left)

        def grow(u, at=at, x=x, lw_=lw_, y=y):   # 轨道从标签往右长出来（不旋转、不飞）
            q = ease_out(_cl((u - at) / 0.35))
            if q <= 0.01:
                return None
            pp, *_r = shape_of(rrect(0, 0, max(lh * 0.4, lw_ * q), lh * 0.70, lh * 0.18))
            return {"path": pp, "ox": x + max(lh * 0.4, lw_ * q) / 2}
        g.add(El("shape", x + lw_ / 2, y, layer=0, path="", fill="#FFFFFF", fa=0.88, bord=0.0, shad=0.0,
                 ghostable=False, windows=[(at, at + 0.4)], dyn=grow))
        tw = text_w(it["label"], em, fam)
        pw_, ph_ = tw + em * 1.2, lh * 0.70
        pp, *_r = shape_of(rrect(0, 0, pw_, ph_, ph_ * 0.22))
        g.add(El("shape", x + pw_ / 2, y, ax=x, ay=y, layer=2, delay=at, anim="pop", path=pp, fill=col, bord=0.0,
                 shad=0.0, ghostable=False))
        g.add(El("text", x + pw_ / 2, y, ax=x, ay=y, layer=3, delay=at, anim="pop", body=richtext._esc(it["label"]),
                 em=em, fam=fam, color=on(col, th)))
    # 播放头：从左边一路往右
    top, bot = -(n / 2.0) * lh - em * 0.6, (n / 2.0) * lh
    hx0, hx1 = left + U * 0.20, left + span * 0.85
    lw = max(2.0, U * 0.0035)
    lp, *_r = shape_of(rrect(0, 0, lw, bot - top, lw / 2))
    kp, *_r = shape_of(rrect(0, 0, em * 0.7, em * 0.9, em * 0.2))
    d = max(0.5, t1 - t0 - 0.3)

    def head(u, off=0.0):
        q = _cl((u - 0.3) / d)
        return {"ox": hx0 + (hx1 - hx0) * q}
    for el in (El("shape", hx0, (top + bot) / 2, layer=6, delay=0.3, anim="fade", path=lp, fill="#FFFFFF", bord=0.0,
                  shad=0.0, ghostable=False, windows=[(0.3, t1 - t0)], dyn=head),
               El("shape", hx0, top, layer=7, delay=0.3, anim="pop", path=kp, fill="#FFFFFF", bord=_lines(U)[0] * 0.4,
                  bc=INK, shad=0.0, ghostable=False, windows=[(0.3, t1 - t0)], dyn=head)):
        g.add(el)
    if ov.get("speed_at") is not None:   # >>>> 加速箭头：一个接一个亮起
        sa = float(ov["speed_at"])
        cw = em * 0.9
        for k in range(4):
            cp_, *_r = shape_of(stroke((-cw * 0.4, -cw * 0.6), (cw * 0.3, 0), cw * 0.32)
                                + stroke((cw * 0.3, 0), (-cw * 0.4, cw * 0.6), cw * 0.32))

            def chev(u, k=k):
                return {"ox": hx0 + (hx1 - hx0) * _cl((u - 0.3) / d) + em * 1.2 + k * cw * 1.05,
                        "a": 0.45 + 0.55 * (0.5 + 0.5 * math.sin(2 * math.pi * (u * 2.4 - k * 0.2)))}
            g.add(El("shape", hx0, 0, layer=8, delay=sa + 0.07 * k, anim="pop", path=cp_, fill=acc, bord=0.0,
                     shad=0.0, ghostable=False, windows=[(sa, t1 - t0)], dyn=chev))
    return g


# ---------------------------------------------------------------- 仓库卡
def _lock(g: Group, x: float, y: float, size: float, col: str, open_at: Optional[float], layer: int, delay: float):
    bw_ = size
    bp, *_r = shape_of(rrect(0, 0, bw_, bw_ * 0.82, bw_ * 0.18))
    g.add(El("shape", x, y + size * 0.25, layer=layer, delay=delay, anim="pop", path=bp, fill=col, bord=0.0, shad=0.0,
             ghostable=False))
    kp, *_r = shape_of(ellipse(0, 0, size * 0.10, size * 0.10) + rrect(-size * 0.04, 0, size * 0.08, size * 0.20,
                                                                         size * 0.03))
    g.add(El("shape", x, y + size * 0.22, layer=layer + 1, delay=delay, anim="pop", path=kp, fill="#FFFFFF", bord=0.0,
             shad=0.0, ghostable=False))
    r0, r1 = size * 0.24, size * 0.36

    def shackle(u):
        q = ease_out(_cl((u - open_at) / 0.35)) if open_at is not None and u >= open_at else 0.0
        cm = arc_band(0, 0, r0, r1, -90, 90, 24)
        cm += rrect(-r1, 0, r1 - r0, size * 0.22, 0) + rrect(r0, 0, r1 - r0, size * 0.22 * (1 - q), 0)
        pp, _w, _h, ccx, ccy = shape_of(cm)
        return {"path": pp, "ox": x + ccx + q * size * 0.0, "oy": y - size * 0.12 + ccy - q * size * 0.18,
                "rot": -24 * q}
    wins = [(open_at, open_at + 0.4)] if open_at is not None else []
    g.add(El("shape", x, y, layer=layer - 1, delay=delay, anim="pop", path="", fill=col, bord=0.0, shad=0.0,
             ghostable=False, windows=wins, points=[open_at] if open_at is not None else [], dyn=shackle))


def _repo(ov, th, W, H, U, fam, cx, cy, layer, sc) -> Group:
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    g = Group(t0, t1, cx, cy, ov.get("anim", "pop"), ov.get("out", "fade"), layer)
    acc = color("pink", th)
    w, h = U * 0.84 * sc, U * 0.34 * sc
    bw, sd = _lines(U)
    pa = float(ov["public_at"]) if ov.get("public_at") is not None else None
    p, pw, ph, _a, _b = shape_of(rrect(0, 0, w, h, U * 0.03))
    g.add(El("shape", 0, 0, layer=0, path=p, w=pw, h=ph, fill="#FFFFFF", bord=bw * 0.6, shad=sd))
    em = U * 0.064 * sc
    x0 = -w / 2 + U * 0.05
    # 仓库图标（一本书）＋名称
    bk = em * 0.8
    bp, *_r = shape_of(rrect(0, 0, bk * 0.8, bk, bk * 0.12) + rrect(bk * 0.14, bk * 0.12, bk * 0.52, bk * 0.6, bk * 0.05,
                                                                 ccw=True))
    y1 = -h / 2 + h * 0.30
    g.add(El("shape", x0 + bk * 0.4, y1, layer=1, path=bp, fill="#57606A", bord=0.0, shad=0.0, ghostable=False))
    name = str(ov.get("name", "my-repo"))
    nw = text_w(name, em, fam)
    g.add(El("text", x0 + bk * 1.15 + nw / 2, y1, layer=1, body=richtext._esc(name), em=em, fam=fam, color=acc))
    dem = em * 0.52
    desc = str(ov.get("desc", ""))
    if desc:
        g.add(El("text", x0 + text_w(desc, dem, fam, False) / 2, y1 + em * 0.95, layer=1, body=richtext._esc(desc),
                 em=dem, fam=fam, color="#3A3F45", bold=False))
    # 标签：Private（灰框）→ Public（强调色实心）；授权：小圆点＋文字
    y3 = h / 2 - h * 0.22
    lem = em * 0.42
    priv, pub = str(ov.get("private_label", "Private")), str(ov.get("public_label", "Public"))
    for lab, fill_, txtc, a_, b_ in ((priv, "#FFFFFF", "#57606A", 0.0, pa), (pub, acc, on(acc, th), pa, None)):
        if a_ is None and lab == pub:
            continue
        tw = text_w(lab, lem, fam)
        pp, *_r = shape_of(rrect(0, 0, tw + lem * 1.2, lem * 1.7, lem * 0.85))
        kw = dict(delay=a_ or 0.0, anim="pop" if a_ else None, until=b_)
        g.add(El("shape", x0 + (tw + lem * 1.2) / 2, y3, layer=2, path=pp, fill=fill_, bord=max(1.0, bw * 0.3),
                 bc="#D0D7DE" if fill_ == "#FFFFFF" else fill_, shad=0.0, ghostable=False, keep_ink=True, **kw))
        g.add(El("text", x0 + (tw + lem * 1.2) / 2, y3, layer=3, body=richtext._esc(lab), em=lem, fam=fam, color=txtc,
                 **kw))
    lic = ov.get("license", "MIT License")
    if lic:
        lx = x0 + text_w(max(priv, pub, key=len), lem, fam) + lem * 2.2
        dp, *_r = shape_of(ellipse(0, 0, lem * 0.3, lem * 0.3))
        g.add(El("shape", lx, y3, layer=2, path=dp, fill="#E3B341", bord=0.0, shad=0.0, ghostable=False))
        g.add(El("text", lx + lem * 0.6 + text_w(str(lic), lem, fam, False) / 2, y3, layer=2,
                 body=richtext._esc(str(lic)), em=lem, fam=fam, color="#57606A", bold=False))
    _lock(g, w / 2 - U * 0.08, -h / 2 + U * 0.07, U * 0.075, _mix(acc, "#000000", 0.25), pa, 6, 0.1)
    # 分支线：卡片下面一条主线＋节点；公开那一刻长出一条分支
    gy = h / 2 + U * 0.07
    lw = max(2.0, U * 0.006)
    gx0, gx1 = -W * 0.48, W * 0.48
    mid = _mix(acc, "#FFFFFF", 0.35)

    def draw_line(u, a, d, pts):
        q = _cl((u - a) / d)
        if q <= 0.01:
            return None
        # 沿折线走 q 比例
        segs = list(zip(pts, pts[1:]))
        L = sum(math.hypot(b[0] - a_[0], b[1] - a_[1]) for a_, b in segs)
        left = L * q
        cm = []
        for a_, b in segs:
            sl = math.hypot(b[0] - a_[0], b[1] - a_[1])
            if left <= 0:
                break
            k = min(1.0, left / sl)
            cm += stroke(a_, (a_[0] + (b[0] - a_[0]) * k, a_[1] + (b[1] - a_[1]) * k), lw)
            left -= sl
        pp, _w, _h, ccx, ccy = shape_of(cm)
        return {"path": pp, "ox": ccx, "oy": ccy}
    main = [(gx0, gy), (gx1, gy)]
    g.add(El("shape", 0, gy, layer=0, path="", fill=mid, bord=0.0, shad=0.0, ghostable=False,
             windows=[(0.1, 0.8)], dyn=lambda u: draw_line(u, 0.1, 0.6, main)))
    for k in range(4):
        nx = gx0 + (gx1 - gx0) * (0.12 + 0.24 * k)
        np_, *_r = shape_of(ellipse(0, 0, U * 0.016, U * 0.016))
        g.add(El("shape", nx, gy, layer=1, delay=0.15 + 0.12 * k, anim="pop", path=np_, fill=mid, bord=0.0, shad=0.0,
                 ghostable=False))
    if pa is not None:
        bx0 = gx0 + (gx1 - gx0) * 0.36
        br = [(bx0, gy), (bx0 + U * 0.08, gy + U * 0.07), (gx1, gy + U * 0.07)]
        g.add(El("shape", 0, gy, layer=0, delay=pa, anim="none", path="", fill=acc, bord=0.0, shad=0.0,
                 ghostable=False, windows=[(pa, pa + 0.8)], dyn=lambda u: draw_line(u, pa, 0.7, br)))
        for k in range(2):
            nx = br[1][0] + (gx1 - br[1][0]) * (0.25 + 0.35 * k)
            np_, *_r = shape_of(ellipse(0, 0, U * 0.016, U * 0.016))
            g.add(El("shape", nx, gy + U * 0.07, layer=1, delay=pa + 0.35 + 0.15 * k, anim="pop", path=np_,
                     fill=acc, bord=0.0, shad=0.0, ghostable=False))
    return g


# ---------------------------------------------------------------- 结尾清单
def droplist_times(ov: dict) -> List[float]:
    n = len(ov.get("items") or [])
    gap = float(ov.get("gap", 0.38))
    return [0.35 + gap * i for i in range(n)]


def _droplist(ov, th, W, H, U, fam, cx, cy, layer, sc) -> Group:
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    g = Group(t0, t1, cx, cy, "none", ov.get("out", "fade"), layer)
    acc = color("pink", th)
    items = [x if isinstance(x, dict) else {"text": str(x)} for x in ov.get("items") or []]
    em = U * 0.050 * sc
    y = 0.0
    if ov.get("kicker"):
        kem = em * 0.75
        g.add(El("text", 0, y, layer=2, anim="fade", body=richtext._esc(str(ov["kicker"])), em=kem, fam=fam,
                 color="#FFFFFF", bold=False, italic=True, halo=2.0))
        y += kem * 1.4
    if ov.get("title"):
        tem = U * 0.14 * sc
        g.add(El("text", 0, y + tem * 0.4, layer=2, delay=0.05, anim="blurin", body=richtext._esc(str(ov["title"])),
                 em=tem, fam=fam, color="#FFFFFF", halo=max(2.5, tem * 0.05)))
        y += tem * 1.05
    # 竖线（从标题下面往下长）＋顶端小把手
    lw = max(2.0, U * 0.004)
    line_x = -U * 0.30
    rows = len(items)
    rh = em * 2.0
    ly0, ly1 = y, y + rh * rows + em * 0.6
    lp, *_r = shape_of(rrect(0, 0, lw, ly1 - ly0, lw / 2))
    g.add(El("shape", line_x, (ly0 + ly1) / 2, ax=line_x, ay=ly0, layer=0, delay=0.15, anim="fade", path=lp,
             fill="#FFFFFF", fa=0.15, bord=0.0, shad=0.0, ghostable=False))
    kp, *_r = shape_of(rrect(0, 0, em * 0.6, em * 0.75, em * 0.18))
    g.add(El("shape", line_x, ly0, layer=1, delay=0.15, anim="pop", path=kp, fill="#FFFFFF", bord=0.0, shad=0.0,
             ghostable=False))
    cols = [acc, "#3B82F6", "#D9534F", "#7B5CD6", "#14B8A6"]
    for i, (it, at) in enumerate(zip(items, droplist_times(ov))):
        yy = ly0 + em * 0.9 + rh * (i + 0.5)
        txt = str(it.get("text", ""))
        col = color(it["fill"], th) if it.get("fill") else cols[i % len(cols)]
        icon = it.get("icon")
        isz = em * 1.1 if icon else 0.0
        tw = text_w(txt, em * 0.9, fam)
        pw_ = tw + em * 1.4 + (isz + em * 0.35 if icon else 0)
        ph_ = em * 1.65
        px = line_x + pw_ / 2 - em * 0.2
        pp, *_r = shape_of(rrect(0, 0, pw_, ph_, ph_ * 0.18))
        g.add(El("shape", px, yy, ax=px, ay=yy, layer=10 + i * 10, delay=at, anim="rise", path=pp, fill=col,
                 bord=0.0, shad=_lines(U)[1] * 0.5, ghostable=False))
        x = px - pw_ / 2 + em * 0.7
        if icon:
            _icon(g, icon, isz, x + isz / 2, yy, 0.0, th, 11 + i * 10, delay=at, anim="rise")
            x += isz + em * 0.35
        g.add(El("text", x + tw / 2, yy, ax=px, ay=yy, layer=15 + i * 10, delay=at, anim="rise",
                 body=richtext._esc(txt), em=em * 0.9, fam=fam, color=on(col, th)))
    if ov.get("footer"):
        fem = em * 0.56
        g.add(El("text", 0, ly1 + fem * 1.6, layer=2, delay=0.3, anim="fade", body=richtext._esc(str(ov["footer"])),
                 em=fem, fam=fam, color="#FFFFFF", bold=False, halo=1.5))
    # 整组垂直置中
    shift = -(ly1 + em) / 2.0
    for el in g.els:
        el.oy += shift
        el.ay += shift
    return g


# ---------------------------------------------------------------- 代码墙
DEFAULT_CODE = [
    '{ "id": "a7", "type": "media", "in": 12.4,', '  "start": 8.9333, "dur": 1.5, "gain": -3 },',
    "const pps = width / (dur * fps)", "clips.map(c => ({ ...c, start: c.start + offset }))",
    "  .filter(c => c.in + c.dur <= src.length)", "[a0][a1]concat=n=2:v=0:a=1[out]",
    "drawtext=fontfile=zh.otf:textfile=cap.txt:", "  x=(w-text_w)/2:y=h*0.72:enable=",
    "  'between(t,3.2,4.9)'", "loudnorm=I=-14:TP=-1:LRA=11", "error: clip a9 overlaps a10 by 0.0333",
    "  at Timeline.insert (timeline.js:214:11)", "retry 2/3 - re-encoding segment 14",
    "ffmpeg -ss 00:00:04.200 -i raw.mov -t 2", "scale=1080:-2,crop=1080:1920:0:(ih-1920)/2",
    "-c:v libx264 -crf 18 -pix_fmt yuv420p", "const fade = (t, d) => Math.min(1, t / d)",
    "afade=t=in:st=0:d=0.004[a0]", "[0:v]trim=start=4.2:end=6.466,setpts=PTS-STARTPTS[v0];",
]
KEYWORDS = ("const", "=>", "error", "retry", "ffmpeg", "at ", "drawtext", "loudnorm", "concat", "filter", "map")


def _hl_code(line: str, acc: str, err: str) -> str:
    esc = richtext._esc(line)
    if line.strip().startswith("error"):
        return "{\\c%s}%s" % (_ac(err), esc)
    for k in KEYWORDS:
        if k in line:
            i = line.index(k)
            return "%s{\\c%s}%s{\\c&HE6E6E6&}%s" % (richtext._esc(line[:i]), _ac(acc), richtext._esc(k),
                                                   richtext._esc(line[i + len(k):]))
    return esc


def _ac(hexc: str) -> str:
    h = hexc.lstrip("#")
    return "&H%s%s%s&" % (h[4:6], h[2:4], h[0:2])


def _code(ov, th, W, H, U, fam, cx, cy, layer, sc) -> Group:
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    g = Group(t0, t1, W / 2.0, H / 2.0, "fade", ov.get("out", "fade"), layer)
    acc = color("pink", th)
    hlc = _mix(acc, "#FFFFFF", 0.35)
    lines = [str(x) for x in (ov.get("lines") or DEFAULT_CODE)]
    em = U * 0.030 * sc
    lh = em * 1.45
    # 满屏半透明深底
    bg, *_r = shape_of(rrect(0, 0, W, H, 0))
    g.add(El("shape", 0, 0, layer=0, path=bg, fill=ov.get("bg", "#0B0F14"), fa=1.0 - float(ov.get("dim", 0.82)),
             bord=0.0, shad=0.0, ghostable=False))
    # 代码（含行号）往上卷：整块重复两遍，卷完一遍接上
    n = len(lines)
    block_h = n * lh
    rows = int(H / lh) + n + 2
    speed = float(ov.get("speed", lh * 2.2))   # 每秒卷几像素

    def body_lines(k0):
        out = []
        for r in range(rows):
            ln = lines[(k0 + r) % n]
            out.append("{\\c&H6E6A65&}%3d  {\\c&HE6E6E6&}%s" % (100 + (k0 + r) % 999, _hl_code(ln, hlc, "#FF6B6B")))
        return "\\N".join(out)

    def scroll(u):   # \\an7：位置是这块字的左上角
        return {"oy": -H / 2 + lh * 0.5 - (u * speed) % block_h}
    g.add(El("text", -W / 2 + U * 0.05, 0, layer=1, body=body_lines(0), em=em, fam=MONO, color="#E6E6E6",
             bold=False, an=7, windows=[(0, t1 - t0)], dyn=scroll, anim="fade"))
    # 终端小窗
    term = [str(x) for x in (ov.get("term") or lines[:8])]
    tw_, th_ = W * 0.84, U * 0.06 + len(term) * lh * 1.05 + U * 0.04
    tx, ty = (float((ov.get("xy") or [0.5, 0.70])[0]) - 0.5) * W, (float((ov.get("xy") or [0.5, 0.70])[1]) - 0.5) * H
    tp, *_r = shape_of(rrect(0, 0, tw_, th_, U * 0.028))
    g.add(El("shape", tx, ty, layer=10, delay=0.15, anim="rise", path=tp, fill="#12181F", fa=0.04, bord=1.2,
             bc="#2A3440", keep_ink=True, shad=_lines(U)[1], shc="#000000", ghostable=False))
    for i, c in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
        dp, *_r = shape_of(ellipse(0, 0, U * 0.010, U * 0.010))
        g.add(El("shape", tx - tw_ / 2 + U * 0.035 + i * U * 0.028, ty - th_ / 2 + U * 0.030, layer=11, delay=0.15,
                 anim="rise", path=dp, fill=c, bord=0.0, shad=0.0, ghostable=False))
    step = max(0.05, (t1 - t0 - 0.6) / max(1, len(term)))
    for i, ln in enumerate(term):
        yy = ty - th_ / 2 + U * 0.06 + (i + 0.5) * lh * 1.05
        g.add(El("text", tx - tw_ / 2 + U * 0.035, yy, layer=12, delay=0.35 + step * i, anim="fade",
                 body="{\\c&H6E6A65&}%d  {\\c&HE6E6E6&}%s" % (42 + i, _hl_code(ln, hlc, "#FF6B6B")),
                 em=em * 1.05, fam=MONO, color="#E6E6E6", bold=False, an=4))
    return g


# ---------------------------------------------------------------- 乱线变直线
def _scribble(ov, th, W, H, U, fam, cx, cy, layer, sc) -> Group:
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    g = Group(t0, t1, cx, cy, "none", ov.get("out", "fade"), layer)
    rnd = random.Random(int(t0 * 1000) + 3)
    n = int(ov.get("points", 64))
    bw_, bh_ = W * 0.55 * sc, W * 0.42 * sc
    # 乱线：随机游走后平滑一下，像手画的一团
    pts = []
    x, y, a = 0.0, 0.0, 0.0
    for i in range(n):
        a += rnd.uniform(-1.6, 1.6)
        x = max(-bw_ / 2, min(bw_ / 2, x + math.cos(a) * bw_ * 0.16))
        y = max(-bh_ / 2, min(bh_ / 2, y + math.sin(a) * bh_ * 0.16))
        pts.append((x, y))
    for _ in range(2):
        pts = [pts[0]] + [((pts[i - 1][0] + 2 * pts[i][0] + pts[i + 1][0]) / 4, (pts[i - 1][1] + 2 * pts[i][1]
                                                                                   + pts[i + 1][1]) / 4)
                          for i in range(1, n - 1)] + [pts[-1]]
    line_w = W * float(ov.get("width", 0.90)) * sc
    goal = [(-line_w / 2 + line_w * i / (n - 1), 0.0) for i in range(n)]
    ua = float(ov.get("untangle_at", max(0.6, (t1 - t0) * 0.40)))
    draw_d = min(0.6, ua * 0.8)
    sw = U * float(ov.get("stroke", 0.008))
    col = color(ov["fill"], th) if ov.get("fill") else "#FFFFFF"

    def shape(u):
        shown = n if u >= draw_d else max(2, int(n * u / draw_d))
        cur = []
        for i in range(shown):
            q = ease_io(_cl((u - ua - 0.004 * i) / 0.75))
            cur.append((pts[i][0] + (goal[i][0] - pts[i][0]) * q, pts[i][1] + (goal[i][1] - pts[i][1]) * q))
        cm = []
        for a_, b in zip(cur, cur[1:]):
            cm += stroke(a_, b, sw)
        p, _w, _h, ccx, ccy = shape_of(cm)
        return {"path": p, "ox": ccx, "oy": ccy}
    g.add(El("shape", 0, 0, layer=0, path="", fill=col, bord=0.0, shad=_lines(U)[1] * 0.35, shc="#000000",
             ghostable=False, windows=[(0, draw_d + 0.05), (ua, ua + 1.1)], dyn=shape))
    return g


# ---------------------------------------------------------------- 线框组装
def wire_geom(ov: dict, W: int, H: int) -> Tuple[float, float, float, float]:
    """(框中心 x, 中心 y, 宽, 高)（像素）。"""
    sc = float(ov.get("scale", 1.0))
    xy = ov.get("xy") or [0.5, 0.48]
    w = W * float(ov.get("width", 0.88)) * sc
    h = w * float(ov.get("aspect", 0.70))
    return float(xy[0]) * W, float(xy[1]) * H, w, h


def _wireframe(ov, th, W, H, U, fam, cx, cy, layer, sc) -> Group:
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    wcx, wcy, w, h = wire_geom(ov, W, H)
    g = Group(t0, t1, wcx, wcy, "none", ov.get("out", "fade"), layer)
    sw = max(1.6, U * 0.0035)
    col = color(ov["fill"], th) if ov.get("fill") else "#FFFFFF"
    # 版面：外框、顶栏、左栏、预览、右栏、时间轴
    L, T = -w / 2, -h / 2
    rects = [(L, T, w, h), (L, T, w, h * 0.07), (L, T + h * 0.07, w * 0.26, h * 0.55),
             (L + w * 0.26, T + h * 0.07, w * 0.48, h * 0.55), (L + w * 0.74, T + h * 0.07, w * 0.26, h * 0.55),
             (L, T + h * 0.62, w, h * 0.38)]

    def outline(r, frac):
        x, y, rw, rh = r
        pts = [(x, y), (x + rw, y), (x + rw, y + rh), (x, y + rh), (x, y)]
        per = 2 * (rw + rh)
        left = per * frac
        cm = []
        for a_, b in zip(pts, pts[1:]):
            sl = math.hypot(b[0] - a_[0], b[1] - a_[1])
            if left <= 0:
                break
            k = min(1.0, left / sl)
            cm += stroke(a_, (a_[0] + (b[0] - a_[0]) * k, a_[1] + (b[1] - a_[1]) * k), sw)
            left -= sl
        return cm
    for i, r in enumerate(rects):
        a = 0.05 + 0.16 * i

        def dyn(u, r=r, a=a):
            q = ease_io(_cl((u - a) / 0.45))
            if q <= 0.01:
                return None
            p, _w, _h, ccx, ccy = shape_of(outline(r, q))
            return {"path": p, "ox": ccx, "oy": ccy}
        g.add(El("shape", 0, 0, layer=i, path="", fill=col, bord=0.0, shad=_lines(U)[1] * 0.30, shc="#000000",
                 ghostable=False, windows=[(a, a + 0.5)], dyn=dyn))
    # 时间轴：几排彩色小条弹进来
    rnd = random.Random(int(t0 * 1000) + 11)
    cols = [color("pink", th)] + list(TRACK_COLS[1:4])
    base_t = 0.05 + 0.16 * len(rects) + 0.1
    lane_h = h * 0.38 / 5.0
    k = 0
    for lane in range(4):
        x = L + w * 0.04
        yy = T + h * 0.62 + lane_h * (lane + 1)
        while x < L + w * 0.94:
            bwid = w * rnd.uniform(0.04, 0.12)
            if x + bwid > L + w * 0.96:
                break
            bp, *_r = shape_of(rrect(0, 0, bwid, lane_h * 0.62, lane_h * 0.15))
            g.add(El("shape", x + bwid / 2, yy, layer=20 + lane, delay=base_t + 0.015 * k, anim="pop", path=bp,
                     fill=cols[lane % len(cols)], bord=0.0, shad=0.0, ghostable=False))
            x += bwid + w * 0.012
            k += 1
    # 播放头
    lw = sw * 1.4
    pp, *_r = shape_of(rrect(0, 0, lw, h * 0.40, lw / 2))
    d = max(0.5, t1 - t0 - base_t)
    g.add(El("shape", L + w * 0.3, T + h * 0.81, layer=30, delay=base_t, anim="fade", path=pp, fill="#FFFFFF",
             bord=0.0, shad=0.0, ghostable=False, windows=[(base_t, t1 - t0)],
             dyn=lambda u: {"ox": L + w * (0.3 + 0.4 * _cl((u - base_t) / d))}))
    if ov.get("file"):   # 换成真截图后，线框跟着淡掉
        sa = float(ov.get("shot_at", (t1 - t0) * 0.6)) + 0.35
        for el in g.els:
            el.until = sa if el.until is None else min(el.until, sa)
    return g


def wire_layers(ov: dict, th: dict, W: int, H: int, base: str) -> List[dict]:
    """给了 file：在 shot_at 用真截图盖住线框（淡入、轻轻放大到位）。"""
    import os
    from . import env
    if not ov.get("file"):
        return []
    f = os.path.normpath(os.path.join(base, ov["file"]))
    if not os.path.isfile(f):
        raise env.ToolError("线框组装的截图找不到：%s" % f)
    t0, t1 = float(ov["t"][0]), float(ov["t"][1])
    wcx, wcy, w, h = wire_geom(ov, W, H)
    at = t0 + float(ov.get("shot_at", (t1 - t0) * 0.6))
    ww, hh = int(w) & ~1, int(h) & ~1
    pre = "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,format=rgba" % (ww, hh, ww, hh)
    return [{"input": ["-loop", "1", "-t", "%.3f" % max(0.1, t1 - at), "-i", f], "t0": at, "t1": t1, "pre": pre,
             "x": "%d" % int(wcx - ww / 2), "y": "%d" % int(wcy - hh / 2), "di": 0.30, "do": 0.16}]


# ---------------------------------------------------------------- 入口与音效
BUILDERS = {"prompt": _prompt, "progress": _progress, "tracks": _tracks, "repo": _repo, "droplist": _droplist,
            "code": _code, "scribble": _scribble, "wireframe": _wireframe}


def build(kind, ov, th, W, H, U, fam, cx, cy, layer, sc) -> Group:
    return BUILDERS[kind](ov, th, W, H, U, fam, cx, cy, layer, sc)


def sfx(ov: dict) -> Optional[List[Tuple[float, str, float]]]:
    kind = ov.get("kind")
    if kind == "prompt":
        _s, _st, send, stop = prompt_times(ov)
        out = [(0.0, "pop", -4.0), (send, "click", -2.0)]
        if stop is not None:
            out.append((stop, "click", -1.0))
        return out
    if kind == "progress":
        out = [(0.0, "pop", -4.0)]
        if ov.get("slash_at") is not None:
            out.append((float(ov["slash_at"]), "whoosh", -2.0))
        return out
    if kind == "tracks":
        n = len(ov.get("items") or [0, 0, 0, 0])
        out = [(0.10 + 0.14 * i, "pop", -6.0) for i in range(n)]
        if ov.get("speed_at") is not None:
            out.append((float(ov["speed_at"]), "whoosh", -4.0))
        return out
    if kind == "repo":
        out = [(0.0, "pop", -4.0)]
        if ov.get("public_at") is not None:
            out.append((float(ov["public_at"]), "ding", -4.0))
        return out
    if kind == "droplist":
        return [(at + 0.25, "thud", -5.0) for at in droplist_times(ov)]
    if kind == "scribble":
        t0, t1 = float(ov["t"][0]), float(ov["t"][1])
        return [(float(ov.get("untangle_at", max(0.6, (t1 - t0) * 0.40))), "whoosh", -4.0)]
    if kind in ("code", "wireframe"):
        return []
    return None
