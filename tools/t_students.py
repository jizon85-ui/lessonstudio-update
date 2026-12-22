"""학생 정보 시험(화면 없이): 자료 가져오기에서 기록이 섞이지 않는지, AI에 원문이 나가지 않는지. 실행: python3 tools/t_students.py"""
import json, os, pathlib, sys, tempfile
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "app"))
import activity_mix as mix, lesson_core as core, studio

def check(name, cond, info=""):
    print("OK  " if cond else "FAIL", name, "" if cond else info)
    if not cond:
        sys.exit(1)

# 1. 가져오기: 고른 대로만 저장
a = studio.write_profile(None, "지적장애", "기존 관찰 가", "")            # 이름 없이 등록한 학생
b = studio.write_profile(None, "", "기존 관찰 나", "김하늘")
def item(choice, name="박바다", notes="새 관찰 다"):
    return {"file": "x.txt", "name": name, "kind": "자폐성 장애", "notes": notes, "choice": choice}
before = studio.load_profiles()
for bad in ([item("new"), item(None)], [item(b), item(9999)]):
    try:
        studio.apply_import(bad); check("고르지 않거나 없는 학생이면 멈춤", False)
    except ValueError:
        check("문제가 있으면 하나도 저장하지 않음", studio.load_profiles() == before)
check("빼기는 저장 안 함", studio.apply_import([item("skip")]) == [] and studio.load_profiles() == before)
new = studio.apply_import([item("new")])[0]
rows = {p["id"]: p for p in studio.load_profiles()}
check("새 학생은 따로 생기고 기존 학생은 그대로", new not in (a, b) and [rows[a], rows[b]] == before and rows[new]["name"] == "박바다")
studio.apply_import([item(b, "박바다", "기존 관찰 나\n박바다는 새 관찰 라")])
rows = {p["id"]: p for p in studio.load_profiles()}
check("고른 학생에만 더하고 이름은 유지, 같은 줄은 한 번", rows[b]["observation"] == "기존 관찰 나\n학생는 새 관찰 라" and rows[b]["name"] == "김하늘" and rows[a] == before[0], rows[b])
studio.apply_import([item(a, "이구름", "새 줄")])
rows = {p["id"]: p for p in studio.load_profiles()}
check("이름 없던 학생에 연결하면 이름을 채우고 장애 특성은 유지", rows[a]["name"] == "이구름" and rows[a]["kind"] == "지적장애")

# 2. AI로 나가는 내용
P = [{"id": 1, "name": "김하늘", "kind": "자폐성 장애 김하늘", "observation": "김하늘은 무발화이고 2019년 한빛병원 진단. 민수를 좋아함. 공룡과 기차를 좋아함. 보기 2개 중 고름. 연락 010-1234-5678"},
     {"id": 2, "name": "박바다", "kind": "뇌병변", "observation": "5까지 셀 수 있음. 읽기가 어려움. 스스로 할 수 없음. 저녁에 약을 먹음"},
     {"id": 3, "name": "", "kind": "중복장애", "observation": "가정 형편이 어려움"}]
SECRET = ("자폐", "김하늘", "하늘", "2019", "한빛", "진단", "민수", "010-", "뇌병변", "약을", "가정", "중복장애", "장애 특성")
safe = studio.profiles_for_ai(P)
allowed = set(mix.SUPPORT.values()) | {mix.SUPPORT_NONE}
for p in safe:
    for line in p["수업 지원"]:
        check("정해진 문장만: " + line, line in allowed or line.startswith((mix.SUPPORT_LIKE, "수는 ", "보기 ")))
sent = []
class Stop(Exception): pass
def ask(stage, text, images):
    sent.append((stage, text)); raise Stop()
def both(payload):
    del sent[:]
    job = studio.Job(ask, "초6", "덧셈", payload, "", "자료", roster=P)
    plan = {"goal": "g", "activities": [{"engine": "pick", "do": "x", "for": "학생1"}]}
    for f in (lambda: job.plan([]), lambda: job.build(plan)):
        try: f()
        except Stop: pass
    return dict(sent)
got = both(safe)
check("두 단계 모두 요청함", set(got) == {"plan", "build"})
for stage, text in got.items():
    part = [l for l in text.split("\n") if l.startswith("학생별 수업 지원 정보")][0]
    leaks = [s for s in SECRET if s in part] + [s for s in SECRET[1:13] if s != "장애 특성" and s in text and s not in ("진단",)]
    check(stage + ": 원문 낱말 없음", not leaks, leaks)
    check(stage + ": 같은 내용", json.dumps(safe, ensure_ascii=False) in text)
check("공룡·기차는 소재로 남음", any("공룡, 기차" in x for x in safe[0]["수업 지원"]), safe[0])
check("뒤집힌 말(스스로 할 수 없음)은 뺌", mix.SUPPORT["스스로"] not in safe[1]["수업 지원"] and mix.SUPPORT["못읽음"] in safe[1]["수업 지원"], safe[1])
check("맞춤 방향도 지원 정보에서 나옴", "express" in "".join(mix.student_traits(safe)[0]))
check("읽을 것이 없으면 기본 안내", safe[2]["수업 지원"] == [mix.SUPPORT_NONE])
for text, key, want in (("말로 표현하기 어렵지 않음", "말", False), ("낱말을 읽을 수 없음", "읽음", False), ("낱말을 읽을 수 있음", "읽음", True),
                        ("혼자서는 어렵지만 말을 잘함", "말잘함", True), ("휠체어 사용", "손", True), ("쓰기는 어렵지 않다", "못씀", False)):
    check("%s → %s %s" % (text, key, want), (key in mix.trait_keys(text)) == want, mix.trait_keys(text))
raw = studio.profiles_for_ai(P, raw=True)
for stage, text in both(raw).items():
    check(stage + ": 원문을 고르면 원문, 이름·연락처는 가림", "한빛병원" in text and "하늘" not in text and "010-1234" not in text)
shown = studio.students_preview(raw)
check("미리보기 = 보내는 내용", all(p["특성"] in shown and p["관찰"] in shown for p in raw))
check("지원 정보 미리보기 = 보내는 내용", all(x in studio.students_preview(safe) for p in safe for x in p["수업 지원"]))
# 활동안을 받은 뒤 학생을 지워도 번호가 밀리지 않음
check("만들 때 명단으로 이름을 되돌림", studio.unmask_names("학생2", P) == "박바다")
print("모두 통과")
