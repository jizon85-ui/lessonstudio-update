# -*- coding: utf-8 -*-
"""수업공방 창의 ‘아기자기한 모양’: 파스텔 색, 둥글고 도톰한 단추와 카드, 작은 그림.

빠르기를 지키는 규칙(2026-12-10에 그림 테마가 Windows에서 버벅여 걷어낸 적이 있다):
- 그림은 프로그램을 열 때 한 번만 만든다. 창 크기가 바뀌어도 다시 만들지 않는다(ttk가 가장자리만 남기고 늘려 그린다).
- 모든 그림은 투명한 곳이 없다. 둥근 모서리 바깥은 놓일 자리의 바탕색으로 미리 칠한다.
  (투명한 그림은 Tk가 그릴 때마다 화면을 읽어 와 섞기 때문에 Windows에서 느리다.)
- 늘어나는 가운데 조각을 넉넉히 크게 만들어, 큰 카드도 몇 번만 찍으면 다 그려지게 한다.
- Canvas에 그리지 않고 Pillow도 쓰지 않는다.
"""
import base64
import hashlib
import json
import struct
import zlib
from pathlib import Path

PALETTE = {"bg": "#fff9f1", "card": "#ffffff", "line": "#efe3d4", "ink": "#4a3b34", "muted": "#8b786c", "accent": "#17917a",
           "accent_hover": "#127a66", "accent_off": "#b9dfd6", "soft": "#e3f6f0", "soft_hover": "#c9eee3", "soft_off": "#f6efe6",
           "head": "#ffe6d3", "head_soft": "#fff6ee", "head_hover": "#ffffff", "head_ink": "#9a6f55", "field": "#fffcf7",
           "warn": "#c2571f", "grip": "#e6d5c3"}
# 카드 색: (머리띠, 테두리, 진한 색)
CARDS = {"mint": ("#dcf5e8", "#b9e6d0", "#27a680"), "sky": ("#e0eefd", "#c0daf6", "#4a90dc"),
         "lemon": ("#fff0c2", "#f2dc94", "#e2a21b"), "pink": ("#ffe2ec", "#f6c4d4", "#e3668f"),
         "lilac": ("#ece5fb", "#d5c9f3", "#8a6fd2")}
TIP = ("#fff4cf", "#f4de9b")        # 안내 말풍선: 바탕, 테두리
SUN = {"face": "#ffd45e", "hover": "#ffde7e", "press": "#f7c746", "lip": "#e3a92f", "ink": "#5a3d12", "off": "#f3eadb",
       "off_ink": "#b6a792"}       # 큰 단추(해님 노랑)
_S = (0.125, 0.375, 0.625, 0.875)      # 한 점을 네 번씩 나눠 보는 자리(▾ 그림에만 쓴다)


def _rgb(color):
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def _png(w, h, rows):
    """불투명한 RGB 점 그림을 PNG로 만든다(rows: 한 줄에 w*3바이트)."""
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    raw = b"".join(b"\x00" + r for r in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 1)) + chunk(b"IEND", b""))


def _cover(px, py, x0, y0, x1, y1, r):
    """점 (px, py)가 둥근 네모에 덮이는 정도(0~1). 점 가운데에서 테두리까지의 거리로 셈한다."""
    qx = abs(px + 0.5 - (x0 + x1) / 2.0) - ((x1 - x0) / 2.0 - r)
    qy = abs(py + 0.5 - (y0 + y1) / 2.0) - ((y1 - y0) / 2.0 - r)
    if qx <= 0.0 or qy <= 0.0:
        d = (qx if qx > qy else qy) - r
    else:
        d = (qx * qx + qy * qy) ** 0.5 - r
    return 1.0 if d <= -0.5 else (0.0 if d >= 0.5 else 0.5 - d)


def shape(w, h, bg, layers):
    """바탕색 위에 둥근 네모를 차례로 겹쳐 그린 PNG. layers: (x0, y0, x1, y1, 둥글기, 색)

    가운데 부분은 줄마다 한 가지 색이므로 양쪽 끝의 좁은 띠만 점마다 계산한다.
    """
    w, h = int(w), int(h)
    layers = [(x0, y0, x1, y1, max(0.0, min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0)), _rgb(c)) for x0, y0, x1, y1, r, c in layers]
    base = _rgb(bg)
    strip = 0
    for x0, y0, x1, y1, r, _ in layers:
        strip = max(strip, int(x0 + r) + 1, int(w - x1 + r) + 1)
    whole = strip * 2 >= w
    even = all(abs(x0 - (w - x1)) < 1e-6 for x0, y0, x1, y1, r, _ in layers)     # 좌우가 같으면 왼쪽만 셈하고 뒤집어 쓴다
    xs = list(range((w + 1) // 2 if even else w)) if whole else list(range(strip)) + ([] if even else list(range(w - strip, w)))
    memo, rows = {}, []

    def pixel(px, py):
        c = base
        for x0, y0, x1, y1, r, col in layers:
            a = _cover(px, py, x0, y0, x1, y1, r)
            if a >= 1.0:
                c = col
            elif a > 0.0:
                c = (c[0] + (col[0] - c[0]) * a, c[1] + (col[1] - c[1]) * a, c[2] + (col[2] - c[2]) * a)
        return bytes((int(c[0] + 0.5), int(c[1] + 0.5), int(c[2] + 0.5)))

    for py in range(h):
        key = tuple("o" if (py + 1 <= y0 or py >= y1) else ("i" if (y0 + r <= py and py + 1 <= y1 - r) else py)
                    for x0, y0, x1, y1, r, _ in layers)
        row = memo.get(key)
        if row is None:
            px = [pixel(x, py) for x in xs]
            if whole:
                row = b"".join(px + px[w // 2 - 1::-1]) if even else b"".join(px)
            else:
                row = b"".join(px[:strip]) + pixel(strip, py) * (w - 2 * strip) + b"".join(px[strip - 1::-1] if even else px[strip:])
            memo[key] = row
        rows.append(row)
    return _png(w, h, rows)


def check_png(size, bg, box, edge, mark=None, r=None):
    """표시 칸 그림. mark 색을 주면 안에 ✓를 그린다."""
    r = size * 0.3 if r is None else r
    rows = []
    b, e, bx = _rgb(bg), _rgb(edge), _rgb(box)
    m = _rgb(mark) if mark else None
    pts = ((size * 0.24, size * 0.52), (size * 0.43, size * 0.70), (size * 0.77, size * 0.31))
    half = size * 0.085

    def near(x, y):
        best = 9.0
        for (ax, ay), (cx, cy) in ((pts[0], pts[1]), (pts[1], pts[2])):
            dx, dy = cx - ax, cy - ay
            t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
            qx, qy = ax + dx * t - x, ay + dy * t - y
            best = min(best, (qx * qx + qy * qy) ** 0.5 - half)
        return 1.0 if best <= -0.5 else (0.0 if best >= 0.5 else 0.5 - best)
    for py in range(size):
        row = []
        for px in range(size):
            c = b
            a = _cover(px, py, 0, 0, size, size, r)
            if a:
                c = tuple(c[i] + (e[i] - c[i]) * a for i in range(3))
            a = _cover(px, py, 1.5, 1.5, size - 1.5, size - 1.5, max(0.0, r - 1.5))
            if a:
                c = tuple(c[i] + (bx[i] - c[i]) * a for i in range(3))
            if m:
                a = near(px + 0.5, py + 0.5)
                if a:
                    c = tuple(c[i] + (m[i] - c[i]) * a for i in range(3))
            row.append(bytes(int(v + 0.5) for v in c))
        rows.append(b"".join(row))
    return _png(size, size, rows)


def arrow_png(w, h, bg, color):
    """고르는 칸의 ▾ 그림."""
    b, c = _rgb(bg), _rgb(color)
    tw, th = w * 0.42, h * 0.30
    cx, top = w / 2.0, (h - th) / 2.0
    rows = []
    for py in range(h):
        row = []
        for px in range(w):
            n = 0
            for sy in _S:
                t = (py + sy - top) / th
                if 0 <= t <= 1:
                    half = tw / 2.0 * (1 - t)
                    n += sum(1 for sx in _S if abs(px + sx - cx) <= half)
            a = n / 16.0
            row.append(bytes(int(b[i] + (c[i] - b[i]) * a + 0.5) for i in range(3)))
        rows.append(b"".join(row))
    return _png(w, h, rows)


class Look:
    """만든 그림을 붙잡아 두고(지워지지 않게) 작은 그림을 꺼내 준다."""

    def __init__(self, win, tk, zoom, folder):
        self.win, self.tk, self.zoom = win, tk, zoom
        self.keep, self.cache = [], {}
        try:
            self.icons = json.loads((Path(folder) / "ui_icons.json").read_text(encoding="utf-8"))["icons"]
        except (OSError, ValueError, KeyError):
            self.icons = {}

    def px(self, v):
        return max(1, int(round(v * self.zoom)))

    # 만든 그림은 파일에 적어 두고 다음에 열 때 그대로 읽는다(이 파일이나 화면 배율이 바뀌면 새로 만든다).
    def load(self, store):
        self.saved, self.fresh, self.at, self.path = [], False, 0, None
        try:
            mark = hashlib.md5(Path(__file__).read_bytes()).hexdigest()[:12]
            self.path = Path(store) / ("look-%s-%d.cache" % (mark, int(self.zoom * 100)))
            for old in Path(store).glob("look-*.cache"):
                if old != self.path and not old.name.startswith("look-" + mark):
                    old.unlink()
            if self.path.exists():
                self.saved = [base64.b64decode(line) for line in self.path.read_bytes().split(b"\n") if line]
        except Exception:
            self.saved = []

    def memo(self, func):
        def made(*args):
            self.at += 1
            if self.at <= len(self.saved):
                return self.saved[self.at - 1]
            self.fresh = True
            self.saved.append(func(*args))
            return self.saved[-1]
        return made

    def save(self):
        if self.fresh and self.path:
            try:
                tmp = self.path.with_suffix(".tmp")
                tmp.write_bytes(b"\n".join(base64.b64encode(x) for x in self.saved))
                tmp.replace(self.path)
            except OSError:
                pass

    def photo(self, png):
        img = self.tk.PhotoImage(master=self.win, data=base64.b64encode(png))
        self.keep.append(img)
        return img

    def band(self, color):
        return CARDS[color][0]

    def deep(self, color):
        return CARDS[color][2]

    def icon(self, name, bg):
        """작은 그림을 바탕색 bg와 미리 섞어 불투명하게 만든 것. 없으면 ''(그림 없이 글만 보인다)."""
        key = (name, bg)
        if key in self.cache:
            return self.cache[key]
        img = ""
        sizes = self.icons.get(name)
        if sizes:
            try:
                first = min(int(s) for s in sizes)
                n = min((int(s) for s in sizes), key=lambda s: abs(s - first * self.zoom))
                raw = zlib.decompress(base64.b64decode(sizes[str(n)]))
                b = _rgb(bg)
                out = bytearray(n * n * 3)
                for i in range(n * n):
                    a = raw[i * 4 + 3]
                    j = i * 3
                    if a == 255:
                        out[j:j + 3] = raw[i * 4:i * 4 + 3]
                    elif a == 0:
                        out[j:j + 3] = bytes(b)
                    else:
                        out[j] = (raw[i * 4] * a + b[0] * (255 - a) + 127) // 255
                        out[j + 1] = (raw[i * 4 + 1] * a + b[1] * (255 - a) + 127) // 255
                        out[j + 2] = (raw[i * 4 + 2] * a + b[2] * (255 - a) + 127) // 255
                img = self.photo(_png(n, n, [bytes(out[y * n * 3:(y + 1) * n * 3]) for y in range(n)]))
            except Exception:
                img = ""
        self.cache[key] = img
        return img

    def icon_states(self, name, normal, **states):
        """단추에 얹는 작은 그림: 단추 상태(disabled, pressed, active)마다 그 바탕색과 섞은 그림을 쓴다."""
        first = self.icon(name, normal)
        if not first:
            return ""
        out = [first]
        for state in ("disabled", "pressed", "active"):
            if state in states:
                out += [state, self.icon(name, states[state])]
        return tuple(out)

    def badge(self, color):
        """카드 번호를 얹는 동그라미."""
        key = ("badge", color)
        if key not in self.cache:
            n = self.px(26)
            self.cache[key] = self.photo(shape(n, n, CARDS[color][0], [(0, 0, n, n, n / 2.0, CARDS[color][2])]))
        return self.cache[key]


def apply(win, tk, ttk, zoom, folder, store=None, font="맑은 고딕"):
    """아기자기한 모양을 입힌다. Look을 돌려준다. store: 만든 그림을 적어 둘 폴더(없으면 매번 새로 만든다)"""
    T = PALETTE
    look = Look(win, tk, zoom, folder)
    look.load(store) if store else look.__dict__.update(saved=[], fresh=False, at=0, path=None)
    shape, check_png, arrow_png = (look.memo(globals()[name]) for name in ("shape", "check_png", "arrow_png"))
    px, photo = look.px, look.photo
    style = ttk.Style(win)
    style.theme_use("clam")
    win.configure(background=T["bg"])
    BG, CARD, HEAD = T["bg"], T["card"], T["head"]
    grounds = (("", BG), ("Card.", CARD))

    win.option_add("*TCombobox*Listbox.font", (font, 11))
    for key, value in (("background", "white"), ("foreground", T["ink"]), ("selectBackground", T["soft_hover"]),
                       ("selectForeground", T["ink"]), ("borderWidth", 0)):
        win.option_add("*TCombobox*Listbox." + key, value)
    for kind in ("Text", "Listbox"):
        for key, value in (("relief", "flat"), ("highlightThickness", 1), ("highlightBackground", T["line"]),
                           ("highlightColor", T["accent"]), ("selectBackground", T["soft_hover"]), ("selectForeground", T["ink"]),
                           ("foreground", T["ink"])):
            win.option_add("*%s.%s" % (kind, key), value, "widgetDefault")
    win.option_add("*Text.insertBackground", T["accent"], "widgetDefault")
    style.configure(".", font=(font, 11), background=BG, foreground=T["ink"], bordercolor=T["line"], focuscolor=T["accent"])

    def element(name, normal, *states, **kw):
        kw.setdefault("height", 4)     # 그림 크기가 아니라 안쪽 여백이 크기를 정하게 한다
        kw.setdefault("width", 4)
        kw.setdefault("padding", 0)    # 주지 않으면 테두리 폭만큼 안쪽 여백이 덧붙는다
        try:
            style.element_create(name, "image", normal, *states, **kw)
        except tk.TclError:      # 같은 창에서 두 번 불렸을 때
            pass

    # --- 글
    for name, back in grounds:
        style.configure(name + "TLabel", background=back, foreground=T["ink"])
        style.configure(name + "Small.TLabel", background=back, foreground=T["muted"], font=(font, 9))
        style.configure(name + "TFrame", background=back)
    style.configure("Head.TFrame", background=HEAD)
    style.configure("Title.TLabel", font=(font, 21, "bold"), foreground="#6b4a35", background=HEAD)
    style.configure("HeadSub.TLabel", font=(font, 10), foreground=T["head_ink"], background=HEAD)
    style.configure("Sub.TLabel", font=(font, 10), foreground=T["muted"])
    style.configure("Tip.TLabel", font=(font, 11), foreground="#6b5a2a", background=TIP[0])
    style.configure("Head.Card.TLabel", background=CARD, font=(font, 13, "bold"))
    style.configure("On.TLabel", foreground=T["accent"], font=(font, 9, "bold"))
    style.configure("Off.TLabel", foreground=T["warn"], font=(font, 9, "bold"))
    style.configure("Big.TLabel", font=(font, 15, "bold"))
    style.configure("Clock.TLabel", font=(font, 13, "bold"), foreground=T["accent"])
    for color, (band, edge, deep) in CARDS.items():
        cap = color.capitalize()
        style.configure(cap + ".Head.Card.TLabel", background=band, foreground="#3f332d", font=(font, 13, "bold"))
        style.configure(cap + ".Num.TLabel", background=band, foreground="white", font=(font, 11, "bold"))
        style.configure(cap + ".Band.TLabel", background=band)

    # --- 카드: 위쪽에 색 머리띠가 있는 둥근 흰 상자
    r, top, lip, mid = px(14), px(40), px(3), px(520)
    for color, (band, edge, deep) in CARDS.items():
        w, h = 2 * r + mid, top + px(360) + r + lip
        img = photo(shape(w, h, BG, [(0, 0, w, h, r, edge), (1, 1, w - 1, h - lip, r - 1, CARD), (1, 1, w - 1, top + r, r - 1, band),
                                     (1, top, w - 1, top + r + 1, 0, CARD)]))
        name = color.capitalize() + ".Card.TFrame"
        element(color + ".card", img, border=(r, top + 2, r, r + lip), sticky="nsew")
        style.layout(name, [(color + ".card", {"sticky": "nsew"})])
        style.configure(name, background=CARD, borderwidth=0)
    style.configure("Card.TFrame", background=CARD, relief="solid", borderwidth=1, bordercolor=T["line"])
    look.card_top = top

    # --- 둥근 상자들: 안내 말풍선, 자료 넣는 자리, 글 상자
    def box(style_name, ground, fill, edge, rad=12, ew=1.5, lipc=None):
        rr, w, h, lp = px(rad), 2 * px(rad) + px(480), 2 * px(rad) + px(200), (px(2) if lipc else 0)
        layers = [(0, 0, w, h, rr, lipc or edge), (0, 0, w, h - lp, rr, edge), (ew, ew, w - ew, h - lp - ew, rr - ew, fill)]
        el = style_name.replace(".", "_") + ".box"
        element(el, photo(shape(w, h, ground, layers)), border=(rr, rr, rr, rr + lp), sticky="nsew")
        style.layout(style_name, [(el, {"sticky": "nsew"})])
        style.configure(style_name, background=fill, borderwidth=0)
    box("Tip.TFrame", BG, TIP[0], TIP[1], 14, lipc="#ecd286")
    box("Well.TFrame", CARD, T["field"], "#ead9c5", 12)
    box("Paper.TFrame", BG, "#ffffff", CARDS["lilac"][1], 12, lipc=CARDS["lilac"][1])
    box("Note.TFrame", CARD, "#ffffff", "#e3d3c1", 10)
    box("Plain.Note.TFrame", BG, "#ffffff", "#e3d3c1", 10)

    # --- 단추: 아래쪽이 살짝 두꺼운 둥근 단추. 누르면 내려앉는다.
    count = [0]

    def chunky(name, ground, face, lipc, edge, fg, hover, press, off, off_fg, pad=(14, 6), size=11, bold=False, rad=10, mid=160,
               lp=3, focus=None):
        rr, L = px(rad), px(lp)
        w, h = 2 * rr + px(mid), 2 * rr + 6 + L

        def up(f, e, l):
            return photo(shape(w, h, ground, [(0, 0, w, h, rr, l), (0, 0, w, h - L, rr, e), (1.2, 1.2, w - 1.2, h - L - 1.2, rr - 1.2, f)]))
        down = photo(shape(w, h, ground, [(0, L, w, h, rr, edge), (1.2, L + 1.2, w - 1.2, h - 1.2, rr - 1.2, press)]))
        flat = photo(shape(w, h, ground, [(0, 0, w, h - L, rr, off if edge == face else "#ece2d4"), (1.2, 1.2, w - 1.2, h - L - 1.2, rr - 1.2, off)]))
        count[0] += 1
        el = "b%d.button" % count[0]
        states = [("disabled", flat), ("pressed", down), ("active", up(hover, edge, lipc))]
        if focus:
            states.append(("focus", up(face, focus, lipc)))
        element(el, up(face, edge, lipc), *states, border=(rr, rr, rr, rr + L), sticky="nsew")
        style.layout(name, [(el, {"sticky": "nsew", "children": [("Button.padding", {"sticky": "nsew", "children": [
            ("Button.label", {"sticky": "nsew"})]})]})])
        style.configure(name, background=face, foreground=fg, padding=(px(pad[0]), px(pad[1]), px(pad[0]), px(pad[1]) + L), anchor="center",
                        font=(font, size, "bold" if bold else "normal"), borderwidth=0, relief="flat")
        style.map(name, foreground=[("disabled", off_fg)], background=[("disabled", off), ("pressed", press), ("active", hover)],
                  padding=[("pressed", (px(pad[0]), px(pad[1]) + L, px(pad[0]), px(pad[1])))])

    for name, ground, pad in (("TButton", BG, (13, 5)), ("Card.TButton", CARD, (13, 5)), ("Wide.Card.TButton", CARD, (14, 7))):
        chunky(name, ground, "#ffffff", "#e2d0bc", "#e2d0bc", T["ink"], "#fff4e6", "#ffe9d0", "#f8f2ea", "#b3a497", pad=pad,
               focus=T["accent"])
    chunky("Primary.TButton", BG, SUN["face"], SUN["lip"], SUN["face"], SUN["ink"], SUN["hover"], SUN["press"], SUN["off"], SUN["off_ink"],
           pad=(18, 10), size=14, bold=True, rad=16, mid=640, lp=4)
    chunky("Accent.TButton", BG, SUN["face"], SUN["lip"], SUN["face"], SUN["ink"], SUN["hover"], SUN["press"], SUN["off"], SUN["off_ink"],
           pad=(16, 5), bold=True)
    chunky("Head.TButton", HEAD, "#ffffff", "#efc9ae", "#f6d7c1", "#6b4a35", "#fff6ee", "#ffeadb", "#fbeee4", "#c9ae9c", pad=(12, 4), lp=2)
    look.head_pad = lambda tight: (px(6 if tight else 12), px(4), px(6 if tight else 12), px(4) + px(2))

    # --- 탭과 AI 고르기: 알약 모양
    def pills(name, ground, face, edge, fg, on, on_edge, on_fg, hover, off, off_fg, pad, bold, rad=15):
        rr = px(rad)
        w, h = 2 * rr + px(120), 2 * rr + 2

        def one(f, e):
            return photo(shape(w, h, ground, [(0, 0, w, h, rr, e), (1.3, 1.3, w - 1.3, h - 1.3, rr - 1.3, f)]))
        el = name.replace(".", "_") + ".pill"
        element(el, one(face, edge), ("selected", one(on, on_edge)), ("disabled", one(off, off)), ("active", one(hover, edge)),
                border=(rr, rr, rr, rr), sticky="nsew")
        style.layout(name, [(el, {"sticky": "nsew", "children": [("Radiobutton.padding", {"sticky": "nsew", "children": [
            ("Radiobutton.label", {"sticky": "nsew"})]})]})])
        style.configure(name, padding=(px(pad[0]), px(pad[1])), background=face, foreground=fg, anchor="center", relief="flat",
                        borderwidth=0, font=(font, 11, "bold" if bold else "normal"))
        style.map(name, background=[("selected", on), ("disabled", off), ("active", hover)],
                  foreground=[("selected", on_fg), ("disabled", off_fg)])
    pills("Seg.TRadiobutton", BG, "#ffffff", "#e6d5c3", T["ink"], T["accent"], T["accent"], "#ffffff", T["soft"], "#f6efe6", "#b3a497",
          (20, 8), True, rad=18)
    pills("Head.Seg.TRadiobutton", HEAD, "#fff3ea", "#fff3ea", "#9a6f55", "#ffffff", "#f1b48f", "#c2571f", "#fffaf6", "#fff3ea", "#c9ae9c",
          (12, 4), True, rad=14)
    look.seg_pad = lambda tight: (px(6 if tight else 12), px(4))

    # --- 글 칸
    def field(ground, tag):
        rr = px(9)
        w, h = 2 * rr + px(320), 2 * rr + 8

        def one(e, ew, f="#ffffff"):
            return photo(shape(w, h, ground, [(0, 0, w, h, rr, e), (ew, ew, w - ew, h - ew, rr - ew, f)]))
        el = tag + ".field"
        element(el, one("#e3d3c1", 1.3), ("focus", one(T["accent"], 2)), ("disabled", one("#eee4d8", 1.3, "#faf6f0")),
                border=(rr, rr, rr, rr), sticky="nsew", padding=px(2))
        return el
    aw, ah = px(24), px(16)
    element("cute.downarrow", photo(arrow_png(aw, ah, "#ffffff", T["muted"])), ("disabled", photo(arrow_png(aw, ah, "#faf6f0", "#cfc2b4"))),
            ("active", photo(arrow_png(aw, ah, "#ffffff", T["accent"]))), sticky="", width=aw, height=ah)
    for name, ground in grounds:
        el = field(ground, "c" if name else "p")
        pad = (px(8), px(7))
        style.layout(name + "TEntry", [(el, {"sticky": "nsew", "children": [("Entry.padding", {"sticky": "nsew", "children": [
            ("Entry.textarea", {"sticky": "nsew"})]})]})])
        style.layout(name + "TCombobox", [(el, {"sticky": "nsew", "children": [
            ("cute.downarrow", {"side": "right", "sticky": ""}),
            ("Combobox.padding", {"expand": "1", "sticky": "nsew", "children": [("Combobox.textarea", {"sticky": "nsew"})]})]})])
        for kind in ("TEntry", "TCombobox"):
            style.configure(name + kind, fieldbackground="white", background="white", padding=pad, borderwidth=0, relief="flat",
                            arrowcolor=T["muted"], bordercolor="white", lightcolor="white", darkcolor="white", arrowsize=px(13),
                            selectbackground=T["soft_hover"], selectforeground=T["ink"], insertcolor=T["accent"], foreground=T["ink"])
            style.map(name + kind, fieldbackground=[("readonly", "white"), ("disabled", "#faf6f0")], arrowcolor=[("active", T["accent"])],
                      background=[("active", "white"), ("readonly", "white")], bordercolor=[("focus", "white")],
                      lightcolor=[("focus", "white")], darkcolor=[("focus", "white")], foreground=[("disabled", "#b3a497")])
    style.configure("TSpinbox", fieldbackground="white", bordercolor="#e3d3c1", lightcolor="white", darkcolor="white", padding=6,
                    arrowcolor=T["muted"], background="white", selectbackground=T["soft_hover"], selectforeground=T["ink"],
                    insertcolor=T["accent"], arrowsize=13)
    style.map("TSpinbox", bordercolor=[("focus", T["accent"])], arrowcolor=[("active", T["accent"])], background=[("active", T["soft"])])

    # --- 표시 칸
    n = px(19)
    for name, ground in grounds:
        el = ("c" if name else "p") + "chk.indicator"
        element(el, photo(check_png(n, ground, "#ffffff", "#d3bfa9")),
                ("selected", "disabled", photo(check_png(n, ground, T["accent_off"], T["accent_off"], "#ffffff"))),
                ("selected", photo(check_png(n, ground, T["accent"], T["accent"], "#ffffff"))),
                ("disabled", photo(check_png(n, ground, "#f6efe6", "#e6dccf"))),
                ("active", photo(check_png(n, ground, T["soft"], T["accent"]))), sticky="w", padding=(0, 0, px(7), 0), width=n + px(7), height=n)
        style.layout(name + "TCheckbutton", [("Checkbutton.padding", {"sticky": "nsew", "children": [
            (el, {"side": "left", "sticky": ""}), ("Checkbutton.label", {"side": "left", "sticky": "nsew"})]})])
        style.configure(name + "TCheckbutton", background=ground, padding=(px(2), px(3)))
        style.map(name + "TCheckbutton", background=[("active", ground)], foreground=[("disabled", "#b3a497")])
        style.configure(name + "TRadiobutton", background=ground)

    # --- 진행 막대: 둥글고 도톰하게
    hh, rr = px(12), px(6)
    w = 2 * rr + 40
    element("cute.trough", photo(shape(w, hh, BG, [(0, 0, w, hh, rr, "#f1e4d3")])), border=(rr, 0, rr, 0), sticky="nsew", height=hh, width=2 * rr)
    element("cute.pbar", photo(shape(w, hh, "#f1e4d3", [(0, 0, w, hh, rr, "#ff9db5"), (rr, px(2), w - rr, px(5), px(2), "#ffc0cf")])),
            border=(rr, 0, rr, 0), sticky="nsew", height=hh, width=px(64))
    for name in ("Thin.Horizontal.TProgressbar", "Horizontal.TProgressbar"):
        style.layout(name, [("cute.trough", {"sticky": "nsew", "children": [("cute.pbar", {"side": "left", "sticky": "ns"})]})])
        style.configure(name, background="#ff9db5", troughcolor="#f1e4d3", borderwidth=0)
    for name in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
        style.configure(name, background=T["grip"], troughcolor=BG, bordercolor=BG, lightcolor=T["grip"], darkcolor=T["grip"],
                        arrowcolor=T["muted"], arrowsize=12, gripcount=0, relief="flat")
        style.map(name, background=[("pressed", "#c9b29b"), ("active", "#d8c3ad")],
                  lightcolor=[("pressed", "#c9b29b"), ("active", "#d8c3ad")], darkcolor=[("pressed", "#c9b29b"), ("active", "#d8c3ad")])
    style.configure("TSeparator", background=T["line"])
    style.configure("TLabelframe", background=BG)
    style.configure("TLabelframe.Label", background=BG, foreground=T["ink"], font=(font, 11, "bold"))
    look.save()
    return look
