import sys, json
app=sys.argv[1]; sys.path.insert(0,app)
import lesson_core as core
ex=json.load(open(app+"/example_lesson.json",encoding="utf-8"))
f,b,m=core.validate_lesson(ex["lesson"],[]); assert not b and not m,(b,m)
html=core.build_html(open(app+"/lesson_template.html",encoding="utf-8").read(),ex["lesson"],{},ex["js"],ex["css"])
assert "Twemoji" not in html and "kit-box" not in html
open(sys.argv[2],"w",encoding="utf-8").write(html)
# 가짜 AI 응답: 삽화 이름만 쓰고 놀이 틀을 섞은 수업을 구획 형식으로 받아 처리
raw="===LESSON_JSON===\n"+json.dumps({"title":"가게","goal":"물건을 사요.","steps":[
 {"phase":"도입","engine":"pick","title":"가게","prompt":"가게에서 파는 것을 골라요.","choices":[{"art":"우유","label":"우유","correct":True},{"art":"구름","label":"구름"}]},
 {"phase":"전개","engine":"shop","for":"학생1, 학생2","title":"장보기","prompt":"담아요.","data":{"goods":[{"art":"우유","label":"우유"},{"art":"빵","label":"빵"},{"art":"연필","label":"연필"}],"want":["우유"]}},
 {"phase":"전개","engine":"custom","code":1,"title":"대표","prompt":"해요.","data":{}},
 {"engine":"review","prompt":"정리","cards":[{"art":"우유","text":"우유를 샀어요."}]},
 {"engine":"quiz","prompt":"퀴즈","questions":[{"q":"산 것은?","choices":[{"label":"우유","correct":True},{"label":"구름"}]}]}]},ensure_ascii=False)+"\n===CUSTOM_JS_1===\nroot.appendChild(api.btn('bigbtn','끝',function(){api.done();}));\n===END==="
parts=core.split_sections(raw); lesson=core.parse_json_loose(parts["LESSON_JSON"])
f,b,m=core.validate_lesson(lesson,[]); assert not b and not m,(b,m)
customs=[s for s in lesson["steps"] if s.get("engine")=="custom"]; assert len(customs)==1 and customs[0]["code"]==1
core.order_steps(lesson); guide=core.teacher_guide(lesson); core.prune_arts(lesson)
assert lesson["arts"]["우유"]=={"lib":"우유"}
h=core.build_html(open(app+"/lesson_template.html",encoding="utf-8").read(),lesson,{},core.custom_codes(parts),parts["SIGNATURE_CSS"])
assert "SIGNATURES[1]=" in h and "SIGNATURES[11]=" in h and "학생1" not in h and "Twemoji" in h
print("ok", len(html), len(h)); print(guide)
