"""字幕：transcript 分段 → 按标点/宽度切句 → 映射到成片时间轴 → ASS。

支持双语（每句可带英文一行）与关键词高亮（每句 hl 列表、全局 highlight、或 **标记**）。
切好的句子可导出成 work/captions.json 手改（修错字、填英文、标高亮）；
存的是**原片时间**，之后改剪辑点也不会错位。
"""
from __future__ import annotations

import json
import os
import re
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import env
from .timeline import Timeline

TRACK = "work/captions.json"

BREAK = "。！？!?；;\n"
SOFT = "，、,：:"
STRIP = "。！？!?；;，、,：:… —–"   # 句尾悬空的标点／破折号一并清掉

# 三套字幕样式（颜色为 ASS 的 &HAABBGGRR）
STYLES: Dict[str, dict] = {
    "clean": dict(size=0.031, bold=1, primary="&H00FFFFFF", outline="&H00000000", outline_w=0.0028,
                  shadow=1, margin_v=0.30, back="&H80000000", max_w=17, hold=0.40),
    "punch": dict(size=0.036, bold=1, primary="&H0000E0FF", outline="&H00000000", outline_w=0.0040,
                  shadow=1, margin_v=0.30, back="&H80000000", max_w=16, hold=0.40),
    "box": dict(size=0.030, bold=1, primary="&H00FFFFFF", outline="&HB0000000", outline_w=0.010,
                shadow=0, margin_v=0.30, back="&HB0000000", border_style=3, max_w=17, hold=0.40),
    # 双语＋高亮风格（配合同名卡片风格；关键词颜色与卡片高亮一致）
    # 口播字幕：字小一点、放在画面约 65% 处（不压桌面／不被 Reels 底部按钮盖住），每段更长、停得更久
    "mrone": dict(size=0.029, bold=1, primary="&H00FFFFFF", outline="&H00000000", outline_w=0.0022,
                  shadow=2, margin_v=0.30, back="&H80000000", hl="#FFC933", en_ratio=0.74,
                  en_font="Avenir Next Bold", max_w=17, hold=0.40),
    "otg": dict(size=0.030, bold=1, primary="&H00FFFFFF", outline="&H00000000", outline_w=0.0030,
                shadow=0, margin_v=0.30, back="&H00000000", hl="#FF2A3A", en_ratio=0.74,
                en_font="Avenir Next Bold", max_w=17, hold=0.40),
    # 居家暖调（配合 cozy 风格）：暖白字、细的暖褐描边＋柔和投影，不用硬黑描边；关键词琥珀色
    "cozy": dict(size=0.030, bold=1, primary="&H00E8F6FF", outline="&H60182A3B", outline_w=0.0018,
                 shadow=2, margin_v=0.30, back="&H7A101A26", hl="#FFC27A", en_ratio=0.72,
                 en_font="Avenir Next Bold", max_w=17, hold=0.45),
    # 贴纸打字框（配合 sticker 风格）：每句放进白色贴纸框（黑粗描边＋硬投影），框弹出、字逐个打进去；
    # 关键词粉字，字幕轨里写 ==词== 是黄色荧光笔底条。框放在胸口（画面约 60% 处），不压脸
    "sticker": dict(size=0.035, bold=1, primary="&H000A0A0B", outline="&H00000000", outline_w=0.0,
                    shadow=0, margin_v=0.33, back="&H00000000", hl="#FF4F9A", en_ratio=0.62,
                    en_font="Avenir Next Bold", max_w=12, hold=0.40, sticker=True, box="#FFFFFF",
                    font="Yuanti SC"),
}
# 英文行用具体字形名：libass 给「Avenir Next」加粗时会挑中 Bold Italic，写死字形名才稳定是正体
DEF_HL, DEF_EN_RATIO, DEF_EN_FONT = "#FFD23F", 0.62, "Avenir Next Bold"


def width(s: str) -> float:
    """显示宽度：CJK 全角=1，其余=0.55。"""
    return sum(1.0 if ord(c) > 0x2E80 else 0.55 for c in s)


def is_latin(text: str) -> bool:
    """以拉丁字母为主（英文等）：按词断行，不在单词中间切。"""
    han = sum(1 for c in text if ord(c) > 0x2E80)
    alnum = sum(1 for c in text if c.isalnum())
    return alnum > 0 and han < 0.3 * alnum


def _split_latin(text: str, maxw: float) -> List[str]:
    out: List[str] = []
    for sent in re.split(r"(?<=[.!?;])\s+|\n", text):
        cur: List[str] = []
        for w in sent.split():
            if cur and width(" ".join(cur + [w]).rstrip(STRIP)) > maxw:
                out.append(" ".join(cur))
                cur = []
            cur.append(w)
        if cur:
            out.append(" ".join(cur))
    return [o.strip(STRIP) for o in out if o.strip(STRIP)]


def _cut_at(cur: str, maxw: float) -> int:
    """硬切位置：不超过 maxw；落在英文单词中间就退回到上一个空格。"""
    k, acc = 0, 0.0
    while k < len(cur) and acc + width(cur[k]) <= maxw:
        acc += width(cur[k])
        k += 1
    if 0 < k < len(cur) and cur[k - 1].isascii() and cur[k - 1].isalnum() and cur[k].isascii() and cur[k].isalnum():
        sp = cur.rfind(" ", 0, k)
        if sp > 0:
            k = sp + 1
    return max(k, 1)


def split_text(text: str, maxw: float) -> List[str]:
    """先按强标点切，再把过长的按弱标点/宽度切成不超过 maxw 的片段。"""
    if is_latin(text):
        return _split_latin(text, maxw)
    parts = [p for p in re.split("[%s]" % re.escape(BREAK), text) if p.strip()]
    out: List[str] = []
    for p in parts:
        chunks = [c for c in re.split("(?<=[%s])" % re.escape(SOFT), p) if c.strip()]
        cur = ""
        for c in chunks:
            if cur and width((cur + c).rstrip(STRIP)) > maxw:   # 句尾标点会被去掉，量宽时不算
                out.append(cur)
                cur = ""
            cur += c
            while width(cur) > maxw * 1.4:  # 单段仍过长：硬切
                k = _cut_at(cur, maxw)
                out.append(cur[:k])
                cur = cur[k:]
        if cur.strip():
            out.append(cur)
    return [o.strip(STRIP) for o in out if o.strip(STRIP)]


SIDE = 0.06   # 字幕左右边距（占画面宽）


def fit_units(style: str, w: int, h: int) -> float:
    """这个字幕样式下，一行放得下多少个中文字宽（中文每句必须单行）。"""
    st = STYLES.get(style) or STYLES["clean"]
    return w * (1 - 2 * SIDE) / (h * st["size"])


def resolve_style(sb: dict) -> str:
    """字幕样式没写就跟随卡片风格（mrone／otg 有配套的双语高亮字幕）。"""
    from . import theme
    cap = sb["captions"]
    if not cap.get("style"):
        cap["style"] = theme.theme(sb.get("style"), sb["_base"], sb.get("brand")).get("captions") or "clean"
    return cap["style"]


def fit(sb: dict) -> float:
    resolve_style(sb)
    o = sb["output"]
    return max_width(sb["captions"], int(o["width"]), int(o["height"]))


def max_width(cap: dict, w: int, h: int) -> float:
    st = STYLES.get(cap.get("style") or "clean") or STYLES["clean"]
    return min(float(cap.get("max_width", st.get("max_w", 15))), fit_units(cap.get("style") or "clean", w, h))


def too_long(pcs: List[dict], cap: dict, w: int, h: int) -> List[str]:
    lim = fit_units(cap.get("style") or "clean", w, h)
    return [pc["text"] for pc in pcs if width(pc["text"].replace("**", "")) > lim + 0.3]


def pieces(segments: List[dict], maxw: float) -> List[dict]:
    """按句切好、按字数分配时长的字幕片段（原片时间）。"""
    out: List[dict] = []
    for sg in segments:
        ps = split_text(sg["text"], maxw)
        if not ps:
            continue
        weights = [max(width(p), 0.5) for p in ps]
        total = sum(weights)
        dur = sg["end"] - sg["start"]
        t = sg["start"]
        for p, w in zip(ps, weights):
            d = dur * w / total
            out.append({"s": [t, t + d], "text": p})
            t += d
    return out


def to_events(pcs: List[dict], tl: Timeline) -> list:
    """原片时间片段 → 成片时间事件 (起, 止, 文字, {en, hl})。"""
    ev = []
    for pc in pcs:
        extra = {"en": pc.get("en") or "", "hl": list(pc.get("hl") or [])}
        for a, b in tl.clip(float(pc["s"][0]), float(pc["s"][1])):
            if b - a >= 0.15:
                ev.append((a, b, pc["text"], extra))
    ev.sort(key=lambda e: (e[0], e[1], e[2]))
    if getattr(tl, "varied", False):   # 变速边界把一句切成前后相连的两段：合回一句（不然出字动效会在中间重来一次）
        merged: list = []
        for e in ev:
            if merged and merged[-1][2] == e[2] and abs(merged[-1][1] - e[0]) < 0.02:
                merged[-1] = (merged[-1][0], e[1], e[2], merged[-1][3])
            else:
                merged.append(e)
        ev = merged
    return ev


def track_path(sb: dict) -> str:
    return os.path.join(sb["_base"], sb["captions"].get("track") or TRACK)


def load_pieces(sb: dict, segments: List[dict], maxw: float) -> Tuple[List[dict], Optional[str]]:
    """有手改字幕轨就用它，否则按 transcript 自动切。返回 (片段, 字幕轨路径或 None)。"""
    p = track_path(sb)
    if os.path.isfile(p):
        return list(json.load(open(p, encoding="utf-8"))["pieces"]), p
    return [x for x in pieces(segments, maxw) if not _BRACKETED.match(x["text"].strip())], None


_FW = {",": "，", "?": "？", "!": "！", ":": "：", ";": "；"}


def zh_punct(t: str) -> str:
    """中文句里的半角标点转全角（whisper 常输出半角逗号）；英文之间的不动。"""
    out = list(t)
    for i, c in enumerate(out):
        if c in _FW:
            prev = out[i - 1] if i else ""
            nxt = out[i + 1] if i + 1 < len(out) else ""
            if (prev and ord(prev) > 0x2E80) or (nxt and ord(nxt) > 0x2E80):
                out[i] = _FW[c]
    return "".join(out)


def glossary(sb: dict) -> Dict[str, str]:
    """误听词表：程序通用 glossary.json → 当前频道档案 → 用户 ~/.aaaai-editor/glossary.json → 项目 captions.glossary。"""
    from . import config
    g: Dict[str, str] = {}
    files = [os.path.join(config.APP, "glossary.json")]
    files += [os.path.join(d, "glossary.json") for d in config.profile_dirs()]
    files.append(config.path("glossary.json"))
    for p in files:
        if os.path.isfile(p):
            g.update({k: v for k, v in json.load(open(p, encoding="utf-8")).items() if not k.startswith("_")})
    g.update(sb["captions"].get("glossary") or {})
    return g


_BRACKETED = re.compile(r"^[\(（\[【♪*].*[\)）\]】♪*]$")


def export_track(sb: dict, segments: List[dict], maxw: float, force: bool = False) -> Tuple[str, int, bool]:
    p = track_path(sb)
    if os.path.isfile(p) and not force:
        return p, len(json.load(open(p, encoding="utf-8"))["pieces"]), False
    gl = glossary(sb)
    fixed = []
    pcs = []
    for x in pieces(segments, maxw):
        if _BRACKETED.match(x["text"].strip()):   # 「(音乐)」「[掌声]」「(计算中)」：whisper 在没人讲话时写的标签，不是字幕
            continue
        t = zh_punct(x["text"])
        for wrong, right in gl.items():
            if wrong in t:
                t = t.replace(wrong, right)
                fixed.append("%s→%s" % (wrong, right))
        pcs.append({"s": [round(x["s"][0], 3), round(x["s"][1], 3)], "text": t, "en": "", "hl": []})
    if fixed:
        print("📖 词表自动修正 %d 处：%s" % (len(fixed), "、".join(sorted(set(fixed)))))
    from . import store
    store.write(p, {"version": 1,
                    "note": "s 是原片时间（改剪辑点不会错位）。可改 text 修错字、填 en 出双语、"
                            "hl 列出要高亮的词，或在 text 里写 **关键词**。删掉本文件即回到自动字幕。",
                    "pieces": pcs}, source="captions")
    return p, len(pcs), True


def _ts(x: float) -> str:
    cs = int(round(x * 100))
    return "%d:%02d:%02d.%02d" % (cs // 360000, cs // 6000 % 60, cs // 100 % 60, cs % 100)


def _mask(text: str, words: Sequence[str]) -> Tuple[str, List[bool]]:
    from .cards import parse_marks
    plain, m = parse_marks(text)
    for w in words:
        if not w:
            continue
        i = plain.find(w)
        while i >= 0:
            for k in range(i, i + len(w)):
                m[k] = True
            i = plain.find(w, i + len(w))
    return plain, m


def _asscol(hexc: str) -> str:
    h = hexc.lstrip("#")
    return "&H%s%s%s&" % (h[4:6], h[2:4], h[0:2])


def _line(t: str, extra: Optional[dict], st: dict, h: int, words: Sequence[str], w: int = 0,
          box: bool = False, font: str = "") -> str:
    extra = extra or {}
    lift = ("{\\an2\\pos(%d,%d)}" % (w // 2, int(h * 0.55))) if (extra.get("lift") and w) else ""
    hl = list(extra.get("hl") or []) + list(words or [])
    if not extra.get("en") and "**" not in t and not any(w_ and w_ in t for w_ in hl):
        return lift + t.replace("\n", "\\N")   # 没有双语／高亮（也没抬高）：与旧版输出逐字节相同
    plain, m = _mask(t, hl)
    out_prefix = lift
    esc = lambda x: x.replace("{", "｛").replace("}", "｝").replace("\n", "\\N")
    col = _asscol(st.get("hl") or DEF_HL)
    out, i = "", 0
    gaps, sp = (_box_gaps(plain, m), _box_sp(st, h, font)) if box else (set(), 0)
    while i < len(plain):
        j = i
        while j < len(plain) and m[j] == m[i]:
            j += 1
        seg = esc(plain[i:j])
        if (j - 1) in gaps and sp:   # 色块模式：关键词前后各留一点字距，色块才不会压到旁边的字
            seg = esc(plain[i:j - 1]) + "{\\fsp%d}%s{\\fsp0}" % (sp, esc(plain[j - 1]))
        if m[i] and box:   # 色块模式：字放在色块上（色块另一行画在下面），不要描边与投影
            out += "{\\c%s\\bord0\\shad0}%s{\\c\\bord%d\\shad%d}" % (
                _asscol(_on(st.get("hl") or DEF_HL)), seg, max(1, int(round(h * st["outline_w"]))), st["shadow"])
        else:
            out += ("{\\c%s}%s{\\c}" % (col, seg)) if m[i] else seg
        i = j
    if extra.get("en"):
        en_size = int(round(h * st["size"] * st.get("en_ratio", DEF_EN_RATIO)))
        usable = (w or h * 9 / 16.0) * (1 - 2 * SIDE)
        est = len(str(extra["en"])) * 0.56 * en_size
        if usable and est > usable:   # 英文太长：缩字号塞进一行，最小到中文字号的 0.42
            en_size = max(int(h * st["size"] * 0.42), int(en_size * usable / est))
        out += "\\N{\\fn%s\\fs%d\\b0\\i0}%s" % (env.font_family(st.get("en_font", DEF_EN_FONT)), en_size,
                                                esc(str(extra["en"])))
    return out_prefix + out


def _on(hexc: str) -> str:
    h_ = hexc.lstrip("#")
    r, g, b = (int(h_[i:i + 2], 16) for i in (0, 2, 4))
    return "#FFFFFF" if 0.299 * r + 0.587 * g + 0.114 * b < 150 else "#111114"


def _en_size(extra: dict, st: dict, h: int, w: int) -> int:
    en = str(extra.get("en") or "")
    en_size = int(round(h * st["size"] * st.get("en_ratio", DEF_EN_RATIO)))
    usable = (w or h * 9 / 16.0) * (1 - 2 * SIDE)
    est = len(en.replace("**", "")) * 0.56 * en_size
    if usable and est > usable:
        en_size = max(int(h * st["size"] * 0.42), int(en_size * usable / est))
    return en_size


def _metrics(font: str, bold: bool = True) -> Tuple[float, float, Callable[[str, float], float]]:
    """(win 行高倍率, 上沿倍率, 量字宽函数(字串, em))：\\fs N 的字 em ＝ N / win。"""
    from . import richtext, sticker
    fam = sticker.family(font)
    win, asc = 1.2, 0.95
    try:
        path, idx = sticker._face(fam, bold)
        win, asc, _cap = richtext.metrics_file(path, idx)
    except Exception:
        pass
    return win, asc, (lambda s_, em: sticker.text_w(s_, em, fam, bold))


def _box_gaps(plain: str, m: List[bool]) -> set:
    """要加字距的字：关键词前面那个字、关键词最后一个字（后面还有字时）。"""
    return {j for j in range(len(plain) - 1) if m[j] != m[j + 1]}


def _box_sp(st: dict, h: int, font: str) -> int:
    win, _asc, _tw = _metrics(font or "PingFang SC", bool(st.get("bold", 1)))
    return max(2, int(round(int(round(h * st["size"])) / win * 0.22)))


def hl_boxes(e, st: dict, w: int, h: int, words: Sequence[str], mv, font: str, anim: str) -> List[str]:
    """关键词色块：在字幕那一行的关键词后面画一块圆角色块（强调色），字改成色块上的对比色。
    只处理单行中文句（字幕本来就是一句一行）；量字宽用字体档的真实步进。"""
    extra = (e[3] if len(e) > 3 else None) or {}
    hl = list(extra.get("hl") or []) + list(words or [])
    plain, m = _mask(e[2], hl)
    if not any(m) or "\n" in plain:
        return []
    from . import sticker
    size = int(round(h * st["size"]))
    win, asc, tw = _metrics(font, bool(st.get("bold", 1)))
    gaps, sp = _box_gaps(plain, m), _box_sp(st, h, font)

    def xw(k: int) -> float:   # 前 k 个字的宽（含加的字距）
        return tw(plain[:k], em) + sp * sum(1 for g_ in gaps if g_ < k)
    em = size / win
    if extra.get("lift") and w:
        y_bot = h * 0.55
    else:
        y_bot = h - (mv if mv else h * st["margin_v"])
    if extra.get("en"):   # 双语：中文行在英文行上面，英文行高约等于它的字号
        y_bot -= _en_size(extra, st, h, w) * 1.0
    base = y_bot - (win - asc) * em          # 中文行的基线
    total = xw(len(plain))
    x0 = w / 2.0 - total / 2.0
    col = _asscol(st.get("hl") or DEF_HL)
    out = []
    fad = "\\fad(90,70)" if anim != "none" else ""
    i = 0
    while i < len(plain):
        if not m[i]:
            i += 1
            continue
        j = i
        while j < len(plain) and m[j]:
            j += 1
        xs = x0 + xw(i)
        ww = xw(j) - xw(i) - (sp if (j - 1) in gaps else 0)
        padx, top, bot = sp * 0.75, base - em * 0.95, base + em * 0.20
        path, pw, ph, _cx, _cy = sticker.shape_of(sticker.rrect(0, 0, ww + 2 * padx, bot - top, em * 0.20))
        out.append("Dialogue: 0,%s,%s,Cap,,0,0,0,,{\\an7\\pos(%.1f,%.1f)\\bord0\\shad0\\1c%s\\1a&H00&%s\\p1}%s"
                   % (_ts(e[0]), _ts(e[1]), xs - padx, top, col, fad, path))
        i = j
    return out


# ---------------------------------------------------------------- 单字大字幕
AFTER = "的了吗呢吧啊呀嘛着过"        # 词尾虚词：跟着前面
BEFORE = "和与跟就都也还在是把被给让很更最再又才"   # 开头的虚词／副词：从这里断开
PUNCT = "，。！？、；：,.!?;:…—「」“”\"'（）()《》【】 "


_CF = None


def _cf_words(text: str) -> Optional[List[str]]:
    """macOS 自带的中文分词（CoreFoundation 的 CFStringTokenizer，不用装任何东西）；别的系统回传 None。"""
    global _CF
    if env.WIN:
        return None
    try:
        import ctypes
        import ctypes.util
        if _CF is None:
            lib = ctypes.util.find_library("CoreFoundation")
            if not lib:
                _CF = False
                return None
            cf = ctypes.cdll.LoadLibrary(lib)

            class R(ctypes.Structure):
                _fields_ = [("location", ctypes.c_long), ("length", ctypes.c_long)]
            vp = ctypes.c_void_p
            cf.CFStringCreateWithCharacters.restype = vp
            cf.CFStringCreateWithCharacters.argtypes = [vp, vp, ctypes.c_long]
            cf.CFLocaleCreate.restype = vp
            cf.CFLocaleCreate.argtypes = [vp, vp]
            cf.CFStringTokenizerCreate.restype = vp
            cf.CFStringTokenizerCreate.argtypes = [vp, vp, R, ctypes.c_ulong, vp]
            cf.CFStringTokenizerAdvanceToNextToken.restype = ctypes.c_ulong
            cf.CFStringTokenizerAdvanceToNextToken.argtypes = [vp]
            cf.CFStringTokenizerGetCurrentTokenRange.restype = R
            cf.CFStringTokenizerGetCurrentTokenRange.argtypes = [vp]
            cf.CFRelease.argtypes = [vp]
            _CF = (cf, R)
        if not _CF:
            return None
        cf, R = _CF

        def mk(x):
            b = x.encode("utf-16-le")
            return cf.CFStringCreateWithCharacters(None, ctypes.create_string_buffer(b, len(b)), len(b) // 2)
        u = text.encode("utf-16-le")
        st, ls = mk(text), mk("zh_CN")
        loc = cf.CFLocaleCreate(None, ls)
        tk = cf.CFStringTokenizerCreate(None, st, R(0, len(u) // 2), 0, loc)
        out = []
        while cf.CFStringTokenizerAdvanceToNextToken(tk):
            r = cf.CFStringTokenizerGetCurrentTokenRange(tk)
            out.append(u[r.location * 2:(r.location + r.length) * 2].decode("utf-16-le"))
        for x in (tk, st, loc, ls):
            cf.CFRelease(x)
        return out if "".join(out) == text else None
    except Exception:
        _CF = False
        return None


def _group_words(ws: List[str]) -> List[str]:
    """分好的词 → 2–4 字一组：词尾虚词（的、了…）黏前面；介词副词（在、把、被、就…）黏后面；
    其他单字（天、做…）黏前面那组。"""
    out: List[str] = []
    pre = ""
    for w_ in ws:
        if len(w_) == 1 and ord(w_) > 0x2E80:
            if w_ in AFTER and (pre or out):
                if pre:
                    out.append(pre + w_)
                    pre = ""
                else:
                    out[-1] += w_
            elif w_ in BEFORE or pre or not out or len(out[-1]) >= 4:
                pre += w_
                if len(pre) >= 3:
                    out.append(pre)
                    pre = ""
            else:
                out[-1] += w_
            continue
        out.append(pre + w_)
        pre = ""
    if pre:   # 句尾剩下的单字：宁可前一组多一个字（最多 5 字），也不要单独闪一下
        if out and len(out[-1]) + len(pre) <= 5:
            out[-1] += pre
        else:
            out.append(pre)
    return out


def _split_run(run: str) -> List[str]:
    ws = _cf_words(run)
    if ws:
        return _group_words(ws)
    return _split_run_rules(run)


def _split_run_rules(run: str) -> List[str]:
    """一段连续中文 → 2–4 字的组：先在虚词处断开，太长的再平均切成 2–3 字。"""
    segs, cur = [], ""
    for k, c in enumerate(run):
        if c in BEFORE and cur and k + 1 < len(run):
            segs.append(cur)
            cur = ""
        cur += c
        if c in AFTER:
            segs.append(cur)
            cur = ""
    if cur:
        segs.append(cur)
    out: List[str] = []
    for sg in segs:
        n = len(sg)
        if n <= 4:
            out.append(sg)
            continue
        parts = -(-n // 3)
        sizes = [n // parts + (1 if i < n % parts else 0) for i in range(parts)]
        i = 0
        for z in sizes:
            out.append(sg[i:i + z])
            i += z
    merged: List[str] = []   # 单独一个字：词尾虚词并到前面，其他并到较短的一边（并完不超过 4 字）
    for k, c in enumerate(out):
        if len(c) == 1 and merged and (c in AFTER or len(merged[-1]) <= 2) and len(merged[-1]) < 4:
            merged[-1] += c
        else:
            merged.append(c)
    final: List[str] = []
    for k, c in enumerate(merged):
        if final and len(final[-1]) == 1 and final[-1] not in AFTER and len(c) <= 3:
            final[-1] += c
        else:
            final.append(c)
    return final


def word_chunks(text: str, hl: Sequence[str]) -> List[Tuple[str, bool, float]]:
    """一句 → [(词, 是否关键词, 时长权重)]。中文 2–4 字一组（虚词处断开），英文一个词一组；
    **关键词**／高亮词整个当一组；句里写空格可以自己指定断点。"""
    plain, m = _mask(text, hl)
    out: List[Tuple[str, bool, float]] = []
    run = ""

    def flush():
        nonlocal run
        for c_ in _split_run(run) if run else []:
            out.append((c_, False, float(len(c_))))
        run = ""
    i = 0
    while i < len(plain):
        c = plain[i]
        if m[i]:
            flush()
            j = i
            while j < len(plain) and m[j]:
                j += 1
            out.append((plain[i:j], True, float(max(2, len(plain[i:j])))))
            i = j
        elif c in PUNCT or c == "\n":
            flush()
            i += 1
        elif ord(c) > 0x2E80:
            run += c
            i += 1
        else:
            flush()
            j = i
            while j < len(plain) and not m[j] and ord(plain[j]) <= 0x2E80 and plain[j] not in PUNCT and plain[j] != "\n":
                j += 1
            out.append((plain[i:j], False, max(1.0, (j - i) * 0.45)))
            i = j
    flush()
    return out


def word_lines(events, st: dict, w: int, h: int, words: Sequence[str], mvs: Sequence, font: str,
               cap: dict) -> List[str]:
    """单字大字幕：每句拆成词，按字数分配时间，一个词一行 Dialogue（放大弹入）；关键词用强调色、再大一点。
    双语句的英文整句小字放在下面。"""
    size = h * 0.068 * float(cap.get("word_scale", 1.0))
    if w > h:
        size = h * 0.085 * float(cap.get("word_scale", 1.0))
    hl_col = _asscol(st.get("hl") or DEF_HL)
    bw = max(2, int(round(size * 0.075)))
    out = []
    for e, mv in zip(events, mvs):
        a, b = float(e[0]), float(e[1])
        extra = (e[3] if len(e) > 3 else None) or {}
        hl = list(extra.get("hl") or []) + list(words or [])
        chunks = word_chunks(e[2], hl)
        if not chunks:
            continue
        y = (h * 0.55) if extra.get("lift") else h - (mv if mv else h * st["margin_v"]) - size * 0.5
        tot = sum(c[2] for c in chunks)
        t = a
        for k, (txt, kw, wgt) in enumerate(chunks):
            d = (b - a) * wgt / tot
            t_end = b if k == len(chunks) - 1 else t + d
            fs = size * (1.15 if kw else 1.0)
            c = ("\\c%s" % hl_col) if kw else ""
            pop = "\\fscx118\\fscy118\\t(0,90,\\fscx100\\fscy100)"
            out.append("Dialogue: 1,%s,%s,Cap,,0,0,0,,{\\an5\\pos(%d,%d)\\fs%d\\bord%d\\shad%d%s%s}%s"
                       % (_ts(t), _ts(t_end), w // 2, int(y), int(fs), bw, 2, c, pop,
                          txt.replace("{", "｛").replace("}", "｝")))
            t = t_end
        if extra.get("en"):
            en = str(extra["en"]).replace("**", "")
            out.append("Dialogue: 0,%s,%s,Cap,,0,0,0,,{\\an8\\pos(%d,%d)\\fn%s\\fs%d\\b0\\fad(80,60)}%s"
                       % (_ts(a), _ts(b), w // 2, int(y + size * 0.72), env.font_family(st.get("en_font", DEF_EN_FONT)),
                          int(h * st["size"] * 0.62), en.replace("{", "｛").replace("}", "｝")))
    return out


ONLIGHT_TEXT, ONLIGHT_EDGE = "&H161B1E&", "&HE7EFF4&"   # 纸面上的字幕：深字（#1E1B16）、浅色描边


def write_ass(events, path: str, w: int, h: int, font: str, style: str = "clean",
              highlight: Sequence[str] = (), margin_v: Optional[float] = None,
              size_scale: Optional[float] = None, hl_color: Optional[str] = None,
              faces: Optional[list] = None, t_off: float = 0.0, onlight: Optional[list] = None,
              anim: str = "soft", fps: float = 30.0, cap: Optional[dict] = None) -> None:
    """margin_v：字幕底边离画面底部的比例（storyboard 的 captions.margin_v 可覆盖；0.30≈画面 70% 处）；
    size_scale：字号倍率（captions.size_scale）。
    cap：storyboard 的 captions（读 hl_style：box＝关键词垫色块；mode：word＝单字大字幕）。"""
    cap = cap or {}
    st = dict(STYLES[style])
    if margin_v is not None:
        st["margin_v"] = float(margin_v)
    if size_scale:
        st["size"] = st["size"] * float(size_scale)
    if hl_color and not st.get("hl"):   # 通用字幕样式：关键词颜色跟着卡片风格的强调色
        st["hl"] = hl_color
    size = int(round(h * st["size"]))
    head = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,"
        "Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,"
        "MarginR,MarginV,Encoding\n"
        "Style: Cap,%s,%d,%s,&H000000FF,%s,%s,%d,0,0,0,100,100,0,0,%d,%d,%d,2,%d,%d,%d,1\n\n"
        "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"
    ) % (w, h, font, size, st["primary"], st["outline"], st["back"], st["bold"], st.get("border_style", 1),
         max(1, int(round(h * st["outline_w"]))), st["shadow"], int(w * 0.06), int(w * 0.06),
         int(h * st["margin_v"]))
    mvs = [None] * len(events)
    if faces:   # 字幕避脸：脸落在字幕位置的那几句，改放到下巴下面
        from . import faces as faces_mod
        mvs = faces_mod.margins([(e[0] + t_off, e[1] + t_off, e[2], e[3] if len(e) > 3 else None) for e in events],
                                faces, h, st, st["margin_v"])
    lines = []
    if cap.get("mode") == "word":   # 单字大字幕：一次一个词、大字、快节奏（写了就优先，贴纸风格也一样）
        lines = word_lines(events, st, w, h, highlight, mvs, font, cap)
        events = []
    elif cap.get("mode") == "headline":   # 两段式标题字幕：小斜体铺垫＋大粗体重点，放画面上方
        from . import headline
        lines = headline.lines(events, st, w, h, highlight, font, cap, st.get("hl") or hl_color, fps,
                               [(a, b) for a, b, _t, _b in (onlight or [])])
        events = []
    elif st.get("sticker"):   # 贴纸打字框：矢量框＋逐字打出，整句画在 sticker.py
        from . import sticker
        lines = sticker.caption_lines(events, st, w, h, highlight, mvs, fps)
        events = []
    hl_box = cap.get("hl_style") == "box" and not st.get("sticker")
    cap_h = h * st["size"] * 1.35
    for e, mv in zip(events, mvs):
        txt = _line(e[2], e[3] if len(e) > 3 else None, st, h, highlight, w, box=hl_box, font=font)
        boxes = hl_boxes(e, st, w, h, highlight, mv, font, anim) if hl_box else []
        lines += boxes
        if onlight:   # 卡片接管（纸面底）期间，字幕落在浅色纸面上：改深字浅边
            mid = (e[0] + e[1]) / 2.0
            bot = h - (mv if mv else h * st["margin_v"])
            for a, b, top, bottom in onlight:
                if a <= mid <= b and (bot < top or bot - cap_h > bottom):
                    txt = ("{\\1c%s\\3c%s}" % (ONLIGHT_TEXT, ONLIGHT_EDGE)) + txt.replace("{\\c}", "{\\c%s}" % ONLIGHT_TEXT)
                    break
        if anim != "none":   # 出字微动效：轻轻淡入＋极小的放大（围绕底边中心，位置不会挪）
            ms = min(130, max(60, int(round((e[1] - e[0]) * 1000))))
            txt = "{\\fad(90,70)\\fscx96\\fscy96\\t(0,%d,\\fscx100\\fscy100)}" % ms + txt
        lines.append("Dialogue: %d,%s,%s,Cap,,0,0,%d,,%s" % (1 if boxes else 0, _ts(e[0]), _ts(e[1]), mv or 0, txt))
    with open(path, "w", encoding="utf-8") as f:
        f.write(head + "\n".join(lines) + "\n")
