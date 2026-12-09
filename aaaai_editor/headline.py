"""两段式标题字幕（captions.mode = "headline"）：每句拆成「小斜体铺垫」＋「大粗体重点」，放在画面上方，
取代底部字幕。铺垫先淡入，重点字跟着讲话的进度一个个从模糊落定；关键词那一段垫强调色色块。

拆法（字幕轨 work/captions.json 的 text）：
  · 写了 "|"：前面是铺垫、后面是重点，例「AI剪辑|最麻烦的地方」
  · 有关键词（**词** 或 hl）：从关键词开始到句尾是重点
  · 都没有：按分词把句尾 2–7 个字当重点（整句 ≤5 个字就整句当重点）

storyboard：
  "captions": {"mode": "headline", "headline_y": 0.16, "headline_box": "keyword", "headline_scale": 1.0}
  · headline_y：重点那一行的中心高度（占画面高，默认 0.16，在头顶上方）
  · headline_box：keyword（默认，关键词垫色块）｜all（整段重点都垫）｜none
  · 有英文（en）时，英文小字放在重点下面
"""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from . import richtext


def split(text: str, hl: Sequence[str]) -> Tuple[str, str, List[bool]]:
    """→ (铺垫, 重点, 重点里每个字是不是关键词)。"""
    from .captions import _mask, word_chunks
    t = text.replace("\n", " ").strip()
    if "|" in t:
        a, b = t.split("|", 1)
        plain_b, m_b = _mask(b.strip(), hl)
        return _mask(a.strip(), ())[0], plain_b, m_b
    plain, m = _mask(t, hl)
    if any(m):   # 从关键词开始到句尾是重点（关键词在句首就整句当重点）
        k = m.index(True)
        return _trim(plain[:k], [False] * k)[0], *_trim(plain[k:], m[k:])
    if len(plain.replace(" ", "")) <= 5:
        return "", plain, [False] * len(plain)
    starts: List[int] = []   # 每组在原句里的起点（按顺序往后找）
    pos = 0
    for c, _kw, _w in word_chunks(plain, ()):
        k = plain.find(c, pos)
        if k < 0:
            continue
        if starts and c.isascii() and plain[starts[-1]:k].strip().isascii():   # 连着的英文词并成一组（「MR ONE」不拆开）
            pos = k + len(c)
            continue
        starts.append(k)
        pos = k + len(c)
    cut = len(plain)
    for k in reversed(starts):   # 从句尾往前收，重点 3–7 个字
        n = sum(1 for ch in plain[k:] if ch not in _PUN)
        if n > 7 and cut < len(plain):
            break
        cut = k
        if n >= 3:
            break
    setup, punch = plain[:cut], plain[cut:]
    p2, m2 = _trim(punch, [False] * len(punch))
    return _trim(setup, [False] * len(setup))[0], p2, m2


_PUN = "，。！？、；：,.!?;:… 「」『』“”\"'（）()《》"


def _trim(t: str, m: List[bool]) -> Tuple[str, List[bool]]:
    """去掉头尾的空格与标点（标记跟着一起裁）。"""
    i, j = 0, len(t)
    while i < j and t[i] in _PUN:
        i += 1
    while j > i and t[j - 1] in _PUN:
        j -= 1
    return t[i:j], list(m[i:j])


def lines(events, st: dict, w: int, h: int, words: Sequence[str], font: str, cap: dict,
          hl_color: Optional[str] = None, fps: float = 30.0, light: Sequence = ()) -> List[str]:
    """light：[(起, 止)] 这些时段背景是浅色（浅色场景、纸面接管），字改成深色、不加深色光晕。"""
    from . import sticker
    from .sticker import El, Group, rrect, shape_of
    U = float(min(w, h))
    fam = sticker.family(font or "PingFang SC")
    scale = float(cap.get("headline_scale", 1.0))
    em = U * (0.105 if w < h else 0.075) * scale       # 重点字
    sem = em * 0.42                                      # 铺垫字
    y_mid = h * float(cap.get("headline_y", 0.16))
    box_mode = cap.get("headline_box", "keyword")
    accent = hl_color or st.get("hl") or "#FFD23F"
    out: List[str] = []
    for i, e in enumerate(events):
        a, b = float(e[0]), float(e[1])
        extra = (e[3] if len(e) > 3 else None) or {}
        hl = list(extra.get("hl") or []) + list(words or [])
        setup, punch, kwm = split(e[2], hl)
        if not punch:
            continue
        lit = any(la <= (a + b) / 2.0 <= lb for la, lb in light)
        ink = "#1E1B16" if lit else "#FFFFFF"
        halo_k = 0.0 if lit else 1.0
        # 一句横跨浅底和深底：字的颜色在背景换的那一刻跟着换
        flips = sorted({x - a for la, lb in light for x in (la, lb) if a < x < b})

        def tone(u, base_halo, a=a):
            on_light = any(la <= a + u < lb for la, lb in light)
            return {"color": "#1E1B16" if on_light else "#FFFFFF", "halo": 0.0 if on_light else base_halo}
        # 重点太长：缩字号塞进画面宽 90%（最多缩到 0.62 倍，再长就换两行）
        pem = em
        maxw = w * 0.90
        tw = sticker.text_w(punch, pem, fam)
        if tw > maxw:
            pem = max(em * 0.62, pem * maxw / tw)
        chars = [(c, "block" if (box_mode == "all" or (box_mode == "keyword" and k)) else "plain")
                 for c, k in zip(punch, kwm + [False] * (len(punch) - len(kwm)))]
        rows = sticker.wrap(chars, pem, fam, maxw)
        lh = pem * 1.18
        n_punch = max(1, sum(len(r) for r in rows))
        dur = b - a
        # 铺垫一开口就出；重点从这句 18% 处开始，一个字 0.04–0.09 秒很快打完（停住的时间才看得清）
        p0 = min(0.45, dur * 0.18) if setup else 0.0
        step = max(0.04, min(0.09, (dur * 0.45) / n_punch))

        def at_of(k: int) -> float:
            return p0 + step * k
        # 下一句紧接着出现：这句直接切掉，不淡出（淡出会和下一句叠在一起）
        nxt = events[i + 1][0] if i + 1 < len(events) else None
        joined = nxt is not None and float(nxt) - b < 0.12
        g = Group(a, b, w / 2.0, y_mid, "none", "cut" if joined else "fade", 0)
        top = -(len(rows) - 1) * lh / 2.0
        if setup:
            hb = max(2.0, sem * 0.10)
            g.add(El("text", 0.0, top - pem * 0.5 - sem * 0.85, layer=4, delay=0.0, anim="fade",
                     body=richtext._esc(setup), em=sem, fam=fam, color=ink, bold=False, italic=True,
                     halo=hb * halo_k, points=flips, dyn=(lambda u, hb=hb: tone(u, hb)) if flips else None))
        idx = 0
        for ri, row in enumerate(rows):
            y = top + ri * lh
            rw = sticker.text_w("".join(c for c, _k in row), pem, fam)
            x = -rw / 2.0
            # 色块：同一行里连续的 block 字一段一块，跟着字一个个长出来
            j = 0
            while j < len(row):
                if row[j][1] != "block":
                    j += 1
                    continue
                k = j
                while k < len(row) and row[k][1] == "block":
                    k += 1
                bx = x + sticker.text_w("".join(c for c, _ in row[:j]), pem, fam)
                bw_ = sticker.text_w("".join(c for c, _ in row[j:k]), pem, fam)
                pad = pem * 0.14
                cws = [sticker.text_w(c, pem, fam) for c, _ in row[j:k]]
                a_blk = at_of(idx + j)   # noqa: F841

                def grow(u, j=j, k=k, bx=bx, cws=cws, pad=pad, y=y, base=idx, at_of=at_of):   # 色块跟着字一起变长
                    n_ = sum(1 for m in range(k - j) if u >= at_of(base + j + m))
                    if n_ <= 0:
                        return None
                    ww = sum(cws[:n_]) + 2 * pad
                    pp, *_r = shape_of(rrect(0, 0, ww, pem * 1.16, pem * 0.10))
                    return {"path": pp, "ox": bx - pad + ww / 2.0, "oy": y + pem * 0.02}
                g.add(El("shape", bx + bw_ / 2.0, y + pem * 0.02, layer=1, delay=a_blk, anim="none", path="",
                         fill=accent, bord=0.0, shad=0.0, ghostable=False,
                         points=[at_of(idx + j + m) for m in range(k - j)], dyn=grow))
                j = k
            for ci, (c, kind) in enumerate(row):
                cw = sticker.text_w(c, pem, fam)
                at = at_of(idx + ci)
                col = sticker.on(accent, {}) if kind == "block" else ink
                hb = max(2.5, pem * 0.07)
                g.add(El("text", x + cw / 2.0, y, ax=x + cw / 2.0, ay=y, layer=5, delay=at, anim="blurin",
                         body=richtext._esc(c), em=pem, fam=fam, color=col,
                         halo=0.0 if kind == "block" else hb * halo_k, points=flips,
                         dyn=(lambda u, hb=hb: tone(u, hb)) if (flips and kind != "block") else None))
                x += cw
            idx += len(row)
        if extra.get("en"):
            en = str(extra["en"]).replace("**", "")
            yb = top + (len(rows) - 1) * lh + pem * 0.95
            g.add(El("text", 0.0, yb, layer=4, delay=0.1, anim="fade", body=richtext._esc(en), em=pem * 0.28,
                     fam=fam, color=ink, bold=False, halo=2.0 * halo_k, points=flips,
                     dyn=(lambda u: tone(u, 2.0)) if flips else None))
        out += [ln.replace(",C,,", ",Cap,,", 1) for ln in sticker.render(g, fps, w, h)]
    return out
