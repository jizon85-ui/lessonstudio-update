"""가짜 그림으로 결과용 화질·정확한 복제본·작은 그림 처리 시험. 외부 API 호출 없음."""
import base64, io, os, sys, tempfile
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
    os.environ["LOCALAPPDATA"] = d
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
    import studio
    import lesson_core as core
    from PIL import Image, ImageDraw
    folder = Path(d)
    hi, lo, other = [folder / f"{n}.png" for n in ("hi", "lo", "other")]
    im = Image.new("RGB", (960, 720), "#ffedcd")
    draw = ImageDraw.Draw(im)
    draw.rectangle((100, 150, 700, 550), fill="#34a276")
    draw.ellipse((330, 100, 530, 400), fill="#123456")
    im.save(hi)
    im.resize((240,180), Image.Resampling.LANCZOS).save(lo)
    draw.rectangle((0, 0, 150, 150), fill="#ab1234")
    im.save(other)
    assert studio.exact_larger_source(lo, [hi, other]) == hi
    assert studio.exact_larger_source(lo, [other]) == lo
    assert studio.exact_larger_source(hi, [other]) == hi
    assert studio.result_image_data(hi) == (hi.read_bytes(), "image/png")
    data, mime = studio.result_image_data(lo)
    assert Image.open(io.BytesIO(data)).size == (480, 360) and mime == "image/png"
    assert core.used_arts({"cards":[{"arts":["a","b"]},{"art":"c"}]}) == {"a","b","c"}
    job = studio.Job(lambda *args: None,pictures=[{"n":1,"label":"lo","path":lo},{"n":2,"label":"hi","path":hi}])
    lesson = {"title":"Test", "steps":[{"phase":"도입","engine":"custom","art":"hi","data":{"art":"hi","clues":[{"art":"lo","text":"단서"}]}}],"arts":{"lo":{"img":1},"hi":{"img":2}}}
    html = job.html(lesson, {1:"var p=api.photoLayout(data.art);data.clues.forEach(function(c){p.detail(c.art,c.text);});root.appendChild(p.el);"}, "")
    assert "photoLayout:photoLayout" in html
    assert "복제본 활용" in job.report[0] and "복제본 활용" not in html
    assert base64.b64encode(hi.read_bytes()).decode() in html
    print("모두 통과: 고해상도 완전 동일 복제본, 다른 사진 교체 금지, 원본 유지, 무료 확대, 사진 refs, 교사용 안내")
