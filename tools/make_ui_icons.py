# -*- coding: utf-8 -*-
"""프로그램 창에 쓰는 작은 그림(app/ui_icons.json)을 만든다. 실행: python3 tools/make_ui_icons.py  (cairosvg, Pillow 필요)

그림은 app/art_library.json의 삽화(Twemoji, CC-BY 4.0)를 작은 크기로 미리 그려 둔 것이다.
프로그램은 이 점 그림을 창 바탕색과 미리 섞어 불투명한 그림으로 만들어 쓴다(투명한 그림은 Windows에서 그릴 때 느리다).
모양: {"about": ..., "icons": {이름: {크기: base64(zlib(RGBA 점))}}}
"""
import base64, io, json, pathlib, zlib
import cairosvg
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
# 이름: (삽화 이름, 화면 배율 1일 때의 크기)
ICONS = {"logo": ("연필", 34), "books": ("책들", 22), "kids": ("책가방", 22), "target": ("과녁", 22), "palette": ("팔레트", 22),
         "spark": ("반짝임", 22), "folder": ("폴더", 44), "box": ("선물", 22), "memo": ("메모지", 22), "puzzle": ("퍼즐", 22),
         "chick": ("병아리", 30), "grow1": ("새싹", 30), "grow2": ("풀", 30), "grow3": ("튤립", 30), "grow4": ("꽃다발", 30)}
ZOOMS = (1, 1.25, 1.5, 2)

arts = json.loads((ROOT / "app" / "art_library.json").read_text(encoding="utf-8"))["arts"]
out = {}
for key, (art, base) in ICONS.items():
    out[key] = {}
    for z in ZOOMS:
        n = int(round(base * z))
        big = cairosvg.svg2png(bytestring=arts[art].encode("utf-8"), output_width=n * 4, output_height=n * 4)
        im = Image.open(io.BytesIO(big)).convert("RGBA").resize((n, n), Image.LANCZOS)
        out[key][str(n)] = base64.b64encode(zlib.compress(im.tobytes(), 9)).decode("ascii")
data = {"about": "프로그램 창의 작은 그림. Twemoji (c) Twitter, Inc. and other contributors, CC-BY 4.0. tools/make_ui_icons.py로 만든다.",
        "icons": out}
target = ROOT / "app" / "ui_icons.json"
target.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print("ok", len(out), "개,", target.stat().st_size // 1024, "KB")
