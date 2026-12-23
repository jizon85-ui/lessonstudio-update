# 자유 요청 방식 시험: 지시문, 검사 규칙, 색칠 → 티셔츠에 붙이기 → 발표 수업 만들기. 실행: python3 tools/t_free.py app <out.html>
import sys, json
app = sys.argv[1]; sys.path.insert(0, app)
import lesson_core as core
REQ = "색칠하고 그걸 티셔츠에 그대로 붙여넣어서 완성한 걸 발표하게 만들어줘"
assert core.looks_free(REQ) and core.looks_free("1. 색칠\n2. 붙이기") and not core.looks_free("목표: 가\n전개\n1. 나") and not core.looks_free("  ")
p = core.free_prompt("고2", REQ, [], "", [], "크게")
for k in (REQ, "이것만 만든다", "api.made()", 'phase는 모두 "활동"', "추가 요청 크게", "===CUSTOM_JS_1==="):
    assert k in p, k
for k in ("도입 1개, 전개", "내용의 양", "교사가 확인한 활동안"):
    assert k not in p, k
assert "도입 → 전개" not in core.FREE_SYSTEM and len(core.FREE_SYSTEM) < 500
SHIRT = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400"><rect width="400" height="400" fill="white"/><path d="M125 15 L40 60 L8 150 L75 180 L95 140 L95 390 L305 390 L305 140 L325 180 L392 150 L360 60 L275 15 Q200 70 125 15 Z" fill="white" stroke="#111" stroke-width="6"/></svg>'
STAR = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400"><rect width="400" height="400" fill="white"/><path d="M200 15 L255 140 L390 150 L285 240 L320 380 L200 300 L80 380 L115 240 L10 150 L145 140 Z" fill="white" stroke="#111" stroke-width="6"/></svg>'
L = {"title": "나만의 티셔츠", "goal": "무늬를 색칠해 티셔츠를 꾸미고 발표합니다.", "arts": {"티셔츠": {"svg": SHIRT}, "별무늬": {"svg": STAR}}, "steps": [
    {"phase": "도입", "engine": "color", "title": "무늬 색칠하기", "prompt": "좋아하는 색으로 무늬를 칠하세요.", "scene": "별무늬", "colors": ["빨강", "노랑", "파랑", "초록", "보라", "검정"]},
    {"engine": "custom", "code": 1, "title": "티셔츠에 붙이기", "prompt": "티셔츠를 눌러 무늬를 붙이세요.", "art": "티셔츠", "fallback": "색칠한 무늬를 티셔츠 그림에 대 보세요.", "data": {"shirt": "티셔츠"}},
    {"engine": "custom", "code": 2, "title": "발표하기", "prompt": "완성한 티셔츠를 친구들에게 보여 주고 발표하세요.", "art": "티셔츠", "fallback": "완성한 티셔츠를 보여 주며 발표해요.", "data": {"shirt": "티셔츠"}}]}
JS = {1: '''var sc=api.scene(data.shirt),on=false;sc.style.setProperty("--sh","62vh");root.appendChild(sc);
var hit=api.btn("","",function(){var u=api.made(1);if(!u){api.note("먼저 무늬를 색칠하세요.");return;}
 if(!on){var im=api.el("img","");im.src=u;im.style.cssText="position:absolute;left:30%;top:36%;width:40%;height:40%;object-fit:contain;mix-blend-mode:multiply";sc.appendChild(im);on=true;window.__shirt=u;api.done("무늬를 티셔츠에 붙였습니다.");}});
hit.style.cssText="position:absolute;inset:0;background:transparent;border:0";hit.setAttribute("aria-label","티셔츠");sc.appendChild(hit);''',
      2: '''var sc=api.scene(data.shirt);sc.style.setProperty("--sh","58vh");root.appendChild(sc);var u=api.made(1);
if(u){var im=api.el("img","");im.src=u;im.style.cssText="position:absolute;left:30%;top:36%;width:40%;height:40%;object-fit:contain;mix-blend-mode:multiply";sc.appendChild(im);}
else api.note("먼저 무늬를 색칠하세요.");
root.appendChild(api.btn("bigbtn","발표했어요",function(){api.done("멋지게 발표했습니다.");}));'''}
fixes, bad, missing = core.validate_lesson(L, [], free=True)
assert not bad and not missing, (bad, missing)
assert [s["phase"] for s in L["steps"]] == ["활동"] * 3
assert core.validate_lesson(json.loads(json.dumps(L)), [])[2], "기본 방식에서는 정리·퀴즈가 빠졌다고 알려야 한다"
L["free"] = True; L["band"] = "teen"
core.prune_arts(L)
html = core.build_html(open(app + "/lesson_template.html", encoding="utf-8").read(), L, {}, JS)
assert "api.made" in html or "made:getMade" in html
if len(sys.argv) > 2:
    open(sys.argv[2], "w", encoding="utf-8").write(html)
print("ALL OK", len(p))
