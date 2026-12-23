# 자유 요청 시험: 활동안을 지우고 요청만 적으면 물어본 뒤 기본 짜임 없이 그 요청대로 만드는지. 실행: xvfb-run -a python3.12 tools/ui/s10.py
from harness import *
REQ = "무늬를 색칠하고 그걸 티셔츠에 붙여서 완성한 걸 발표하게 만들어줘. 김하늘이 좋아하는 별 무늬로."
studio.write_profile(None, "지적장애", "김하늘은 그림 고르기를 잘함", "김하늘")
FREE = {"title": "나만의 티셔츠", "goal": "티셔츠를 꾸며요.", "steps": [
    {"phase": "도입", "engine": "color", "title": "무늬 색칠하기", "prompt": "무늬를 칠해요.", "scene": "별", "colors": ["빨강", "노랑", "파랑"]},
    {"engine": "custom", "code": 1, "title": "발표하기", "prompt": "발표해요.", "art": "별", "fallback": "함께 발표해요.", "data": {}}]}
systems = []
old_ai = studio.ask_claude
def ai(system, text, *a, **k):
    systems.append(system)
    if "이것만 만든다" in text:
        calls.append(("free", len(text), 0, "", "", text))
        return "===LESSON_JSON===\n" + json.dumps(FREE, ensure_ascii=False) + "\n===CUSTOM_JS_1===\nroot.appendChild(api.btn('bigbtn','발표했어요',function(){api.done();}));\n===END==="
    return old_ai(system, text, *a, **k)
studio.ask_claude = studio.ask_codex = studio.ask_gemini = ai
def script(win):
    memo = os.path.join(home, "메모.txt"); open(memo, "w", encoding="utf-8").write("티셔츠 꾸미기 수업")
    filedialog.askopenfilenames = lambda **k: [memo]
    find(win, "자료 추가", ttk.Button).invoke()
    out = os.path.join(home, "out.html"); filedialog.asksaveasfilename = lambda **k: out
    find(win, "활동안 미리 보기", ttk.Button).invoke()
    box = [w for w in walk(win) if isinstance(w, tk.Text) and int(w.cget("height")) == 5][0]
    def p1():
        # 아니요를 누르면 만들지 않는다
        box.delete("1.0", "end"); box.insert("1.0", REQ); del asked[:]; answers["yesno"] = False
        n = len(calls); find(win, "이 내용으로 수업 완성", ttk.Button).invoke(); win.update()
        assert any("적으신 요청대로만" in a for a in asked), asked
        assert len(calls) == n and box.get("1.0", "end").strip() == REQ
        answers["yesno"] = True; del asked[:]
        find(win, "이 내용으로 수업 완성", ttk.Button).invoke()
        def p2():
            kind, _, _, _, _, text = calls[-1]
            assert kind == "free", kind
            assert systems[-1] == core.FREE_SYSTEM, systems[-1][:60]
            assert "김하늘" not in text and "학생1이 좋아하는 별 무늬" in text, "이름 가림 실패"
            assert "교사가 확인한 활동안" not in text and "도입 1개, 전개" not in text
            html = open(out, encoding="utf-8").read()
            lesson = json.loads(html.split("window.LESSON=")[1].split(";window.IMAGES")[0])
            assert [s["phase"] for s in lesson["steps"]] == ["활동", "활동"] and lesson.get("free") is True, lesson["steps"]
            assert lesson.get("band") == "mid", lesson.get("band")
            print("ok 자유 요청", len(text), [a[:40] for a in asked]); win.destroy()
        wait_idle(win, p2)
    wait_idle(win, p1)
run(script, (1180, 1000))
