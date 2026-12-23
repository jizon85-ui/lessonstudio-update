# 학년 규칙 표 시험. 실행: python3 tools/t_grades.py app
import sys, json
sys.path.insert(0, sys.argv[1])
import lesson_core as core
assert len(core.GRADES) == 14 and core.GRADES[0] == "초1" and core.GRADES[-1] == "전공과2"
want = {"초1": ("low", 1), "초3": ("low", 1), "초4": ("mid", 2), "초6": ("mid", 2), "중1": ("teen", 2), "고3": ("teen", 2), "전공과2": ("teen", 2)}
for g, (band, level) in want.items():
    r = core.grade_rule(g)
    assert (r["band"], r["level"]) == (band, level), (g, r)
    assert g in r["line"] and "어렵게 만들지 않는다" in r["line"] and len(r["line"]) < 220, r["line"]
assert "존댓말" in core.grade_rule("전공과1")["line"] and "직업" in core.grade_rule("전공과1")["line"]
assert core.grade_rule("중학생")["band"] == "teen" and core.grade_name("고등학생") == "고1"
assert core.grade_rule("")["band"] == "" and core.grade_rule("")["line"] == "대상 특수학교 초6"
p = core.plan_prompt("초2", "가게", [], [], "", "자료", [])
assert p.startswith("대상 특수학교 초2."), p[:40]
old = len(core.plan_prompt("", "가게", [], [], "", "자료", []))
assert len(p) - old < 220, (len(p), old)
t = open(sys.argv[1] + "/lesson_template.html", encoding="utf-8").read()
for k in ("band-low", "band-teen", "BANDS=", '"남색"'):
    assert k in t, k
print("ALL OK")
