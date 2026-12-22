# -*- coding: utf-8 -*-
"""온라인 업데이트용 파일 묶음을 만든다.

저장소 안에서(가장 흔한 쓰임):  python3 tools/make_update.py <버전> . "바뀐 점"
    app/ 의 파일을 그대로 두고 app/version.json 과 manifest.json 만 새로 쓴다.
다른 폴더의 소스로:              python3 make_update.py <버전> <저장소 폴더> "바뀐 점" <소스 폴더>
    소스 폴더의 파일을 <저장소 폴더>/app/ 에 복사한 뒤 같은 일을 한다.

main 가지에 올라가면 배포된 프로그램이 다음 실행 때 받아 간다.
run.pyw·runtime·exe 실행기를 바꿨을 때는 version.json의 exe 숫자를 올리고 새 exe를 따로 배포한다.
"""
import hashlib, json, pathlib, shutil, sys

FILES = ("studio.py", "lesson_core.py", "updater.py", "lesson_template.html", "example_lesson.json", "teaching.txt",
         "pdfpages.ps1", "icon.ico", "version.json")
# 있으면 함께 올리는 파일(미리 만든 삽화, 놀이 틀, 활동 추천 등). 새 파일을 더하면 여기에 이름을 적는다.
OPTIONAL = ("art_library.json", "kits.json", "activity_mix.py", "studio_look.py", "ui_icons.json")

version, out = sys.argv[1], pathlib.Path(sys.argv[2])
notes = sys.argv[3] if len(sys.argv) > 3 else ""
app = out / "app"
src = pathlib.Path(sys.argv[4]) if len(sys.argv) > 4 else app
app.mkdir(parents=True, exist_ok=True)
names = list(FILES) + [n for n in OPTIONAL if (src / n).exists()]
if src.resolve() != app.resolve():
    for name in names:
        shutil.copyfile(src / name, app / name)
info = json.loads((app / "version.json").read_text(encoding="utf-8"))
info["version"] = version
(app / "version.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
if src.resolve() != app.resolve():
    shutil.copyfile(app / "version.json", src / "version.json")
files = {}
for name in names:
    data = (app / name).read_bytes()
    files[name] = {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
man = {"version": version, "exe": info.get("exe", 1), "min_exe": info.get("exe", 1), "notes": notes, "files": files}
(out / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
print("ok", version, len(files), "files")
