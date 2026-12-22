import sys, json
app = sys.argv[1]; sys.path.insert(0, app)
import lesson_core as core
ex = json.load(open(app + "/example_lesson.json", encoding="utf-8"))
steps = [
 {"phase":"도입","engine":"reveal","title":"무엇일까요","prompt":"조각을 열어 무엇인지 맞혀요.","art":"사과","open":3,"question":"무슨 과일일까요?",
  "choices":[{"label":"사과","art":"사과","correct":True,"why":"빨갛고 둥근 사과예요."},{"label":"바나나","art":"바나나","hint":"색을 다시 봐요."},{"label":"포도","art":"포도"}]},
 {"phase":"전개","engine":"shop","title":"가게에서 사기","prompt":"적힌 것을 장바구니에 담아요.","for":"모두",
  "goods":[{"art":"우유","label":"우유","price":1000},{"art":"빵","label":"빵","price":1500},{"art":"사탕","label":"사탕","price":500},{"art":"연필","label":"연필","price":300}],"want":["우유","빵"]},
 {"phase":"전개","engine":"steps","title":"손 씻기","prompt":"차례대로 눌러 손을 씻어요.","for":"학생1",
  "data":{"start":{"art":"손","text":"손이 더러워요."},"steps":[{"label":"물 묻히기","art":"물방울","text":"손에 물을 묻혔어요."},{"label":"비누칠","art":"비누","text":"비누 거품이 났어요."},{"label":"닦기","art":"반짝임","text":"손이 깨끗해요."}]}},
 {"phase":"전개","engine":"memory","title":"짝 찾기","prompt":"짝이 되는 카드를 찾아요.",
  "pairs":[{"a":{"art":"개","label":"개"},"b":{"art":"뼈","label":"뼈"}},{"a":{"art":"토끼","label":"토끼"},"b":{"art":"당근","label":"당근"}},{"a":{"art":"원숭이","label":"원숭이"},"b":{"art":"바나나","label":"바나나"}}]},
 {"phase":"전개","engine":"collect","title":"과일 모으기","prompt":"과일만 바구니에 담아요.","box":{"art":"바구니","label":"바구니"},"need":3,
  "items":[{"art":"사과","label":"사과","ok":True},{"art":"포도","label":"포도","ok":True},{"art":"딸기","label":"딸기","ok":True},{"art":"당근","label":"당근","hint":"당근은 채소예요."},{"art":"연필","label":"연필"}]},
 {"phase":"전개","engine":"switch","title":"전기 아끼기","prompt":"안 쓰는 것을 눌러 꺼요.",
  "items":[{"label":"전구","art":"전구","on":{"art":"가위표","label":"끈 전구"},"goal":True,"text":"전구를 껐어요."},{"label":"텔레비전","art":"텔레비전","on":{"art":"가위표","label":"끈 텔레비전"}},{"label":"냉장고 대신 시계","art":"시계","on":{"art":"가위표","label":"멈춘 시계"},"goal":False}]},
 {"phase":"전개","engine":"spin","title":"동작 뽑기","prompt":"뽑은 동작을 몸으로 해요.","need":2,
  "items":[{"art":"달리기","label":"달리기","text":"제자리에서 달려요."},{"art":"박수","label":"박수","text":"박수를 세 번 쳐요."},{"art":"춤","label":"춤","text":"춤을 춰요."}]},
 {"phase":"전개","engine":"decorate","title":"공원 꾸미기","prompt":"공원에 놓고 싶은 것을 붙여요.","scene":"공원","need":2,
  "stickers":[{"art":"나무","label":"나무"},{"art":"꽃","label":"꽃"},{"art":"새","label":"새"}]},
 {"phase":"전개","engine":"custom","code":1,"title":"대표","prompt":"해 봐요.","data":ex["lesson"]["steps"][4].get("data",{}) if False else {"pics":["사과","포도","딸기"],"bin":"바구니"}},
 {"phase":"전개","engine":"pick","title":"고르기","prompt":"과일을 골라요.","choices":[{"art":"사과","label":"사과","correct":True},{"art":{"lib":"자동차"},"label":"자동차"},{"art":"없는그림","label":"글자"}]},
 {"phase":"정리","engine":"review","title":"정리","prompt":"정리해요.","cards":[{"art":"사과","text":"사과는 과일이에요."},{"art":"우유","text":"우유를 샀어요."}]},
 {"phase":"퀴즈","engine":"quiz","title":"퀴즈","prompt":"풀어요.","questions":[{"q":"과일은?","choices":[{"label":"사과","art":"사과","correct":True},{"label":"연필","art":"연필"}]}]*3},
]
lesson = {"title":"놀이 틀 시험","goal":"오늘은 놀이 틀을 시험해요.","arts":{"모름":{"lib":"없는이름"},"x":{"svg":"<svg viewBox='0 0 1 1'></svg>"}},"steps":steps}
fixes, bad, missing = core.validate_lesson(lesson, [])
print("fixes", fixes); print("bad", bad, "missing", missing)
assert not bad and not missing
again = core.validate_lesson(lesson, [])
assert not again[1], again
print(core.teacher_guide(lesson))
used = core.prune_arts(lesson)
js = ex["js"] if isinstance(ex["js"], dict) else {1: ex["js"]}
html = core.build_html(open(app + "/lesson_template.html", encoding="utf-8").read(), lesson, {}, {1: js.get(1) or js.get("1")}, ex["css"])
assert '"lib"' not in html.split("window.IMAGES")[0].split("window.LESSON=")[1] and "Twemoji" in html and "SIGNATURES[11]" in html
open(sys.argv[2], "w", encoding="utf-8").write(html); print(len(html))
# 나쁜 놀이 틀은 그 단계만 다시 요청
l2 = {"steps":[{"phase":"전개","engine":"shop","title":"t","prompt":"p","goods":[]},{"engine":"review","cards":[{"text":"a"}]},{"engine":"quiz","questions":[]}]}
f,b,m = core.validate_lesson(l2, []); print("bad2", b)
rp = core.repair_steps_prompt(l2, b, m, []); print(len(rp), "shop" in rp, "instrument" not in rp)
# 활동안
plan = core.normalize_plan({"goal":"g","activities":[{"engine":"shop","do":"a"},{"engine":"custom","do":"b"},{"engine":"sort","do":"c"}]})
print([a["engine"] for a in plan["activities"]], core.plan_text(plan)[:120].replace("\n"," / "))
bp = core.build_prompt("초6","요청",[], "", "자료", plan, "", [], subject="")
assert "instrument " not in bp and "shop " in bp and "CUSTOM_JS_n" in bp and "memory  " not in bp
plan2 = core.normalize_plan({"goal":"g","activities":[{"engine":"shop","do":"a"},{"engine":"pick","do":"b"},{"engine":"sort","do":"c"}]})
bp2 = core.build_prompt("초6","요청",[], "", "자료", plan2, "", [], subject="", worksheet=True)
assert "===CUSTOM_JS_1===" not in bp2 and "api.el(" not in bp2
print(len(bp), len(bp2)); print(bp2[bp2.index("출력 형식"):][:260])
