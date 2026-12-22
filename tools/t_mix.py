import sys, json, os, tempfile, collections
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, sys.argv[1])
import lesson_core as core, activity_mix as m
import studio
ok = True
def check(name, cond):
    global ok
    print(("OK  " if cond else "FAIL"), name); ok = ok and cond
A = [{"학생":"학생1","특성":"지적장애","관찰":"무발화. 그림카드로 요구함. 자동차를 좋아함. 색칠을 좋아함"},
     {"학생":"학생2","특성":"뇌병변","관찰":"휠체어 사용, 끌기가 어려움. 낱말을 읽을 수 있음. 노래를 좋아함"},
     {"학생":"학생3","특성":"자폐성장애","관찰":"집중 시간이 짧음. 퍼즐을 좋아함. 10까지 셀 수 있음. 큰 소리를 싫어함"}]
B = [{"학생":"학생1","특성":"지적장애","관찰":"문장으로 말하고 낱말을 따라 쓸 수 있음. 스스로 할 수 있는 일이 많음. 정리를 좋아함"},
     {"학생":"학생2","특성":"시각장애","관찰":"저시력으로 화면을 가까이 대고 봄. 음악을 좋아함. 글자를 읽지 못함"},
     {"학생":"학생3","특성":"지적장애","관찰":"신체적 촉구가 필요함. 반응이 느림. 순서가 바뀌면 힘들어함"}]
TOPIC = {"국어":"이야기를 듣고 일어난 차례대로 말하기","수학":"한 자리 수의 덧셈","사회":"우리 마을의 공공기관과 하는 일",
         "과학":"전기가 통하는 물체와 통하지 않는 물체 실험","음악":"자진모리장단 치며 노래 부르기","미술":"가을 나무를 여러 가지 색으로 꾸미기",
         "실과":"샌드위치 만들기 순서","체육":"공 던지고 받기"}
def slots(text):
    return [l.split(" — ")[0].split("] ")[1] for l in text.split("\n") if l[:1].isdigit()]
rows = []
for subj, topic in TOPIC.items():
    for cname, cls in (("없음", []), ("가반", A), ("나반", B)):
        t = m.mix_rule(subj, topic, cls, 8, True, seed=7)
        s = slots(t)
        rows.append((subj, cname, s))
        check("%s/%s 8칸, 4종류 이상, 같은 engine 2번 이하(중심 제외)" % (subj, cname),
              len(s) == 8 and len(set(s)) >= 4 and not m.variety_issues({"activities":[{"engine":e} for e in s]}, subj, topic))
        check("%s/%s 피할 engine 없음" % (subj, cname), not set(s) & set(m.KITS[subj].get("avoid", ())))
print("\n| 과목 | 학급 | 전개 활동 짜임 |\n|---|---|---|")
for subj, cname, s in rows:
    print("| %s | %s | %s |" % (subj, cname, " · ".join(core.ENGINE_NAMES[e] for e in s)))
# 과목끼리 얼마나 다른가: 과목 중심 engine 묶음 비교
sig = {subj: [l for l in m.mix_rule(subj, TOPIC[subj], [], 8, True, seed=7).split("\n") if l[:1].isdigit()] for subj in TOPIC}
shared = max(len(set(sig[a]) & set(sig[b])) for a in sig for b in sig if a != b)
check("과목이 다르면 하는 일이 겹치는 칸은 많아야 1칸(따라쓰기) → %d칸" % shared, shared <= 1)
names = list(sig)
same = [(a, b) for i, a in enumerate(names) for b in names[i+1:] if sig[a] == sig[b]]
check("과목끼리 같은 짜임 없음", not same)
# 같은 과목도 만들 때마다 달라지는가
kinds = {tuple(slots(m.mix_rule("사회", TOPIC["사회"], A, 8, True, seed=i))) for i in range(12)}
check("같은 과목 12번 중 서로 다른 짜임 %d가지" % len(kinds), len(kinds) >= 6)
# 과목 자동 짐작
for text, want in [("전선 안과 바깥은 무엇이 다를까요. 전기가 통하는 물체 실험 관찰", "과학"), ("소중한 우리 땅을 지킨 두 장군 역사", "사회"),
                   ("덧셈과 뺄셈 몇 개인지 세어 봅시다", "수학"), ("장구로 장단 치며 노래 부르기", "음악"), ("안녕", "")]:
    check("과목 짐작 %s → %s" % (text[:14], want or "모름"), m.resolve_subject("", text)[0] == want)
# 학생 특성
tips, w = m.student_traits(A)
check("학생1 말 대신 그림(express)", "express" in tips[0] and "자동차" in tips[0])
check("학생2 손 조작·읽기", "손 조작" in tips[1] and "글자를 읽음" in tips[1])
check("학생3 집중·수·소리 예민", "집중이 짧음" in tips[2] and "큰 소리" in tips[2])
tipsB, wB = m.student_traits(B)
check("나반 다른 방향", "보기 어려움" in tipsB[1] and "글자를 못 읽음" in tipsB[1] and "도움이 많이" in tipsB[2] and tips != tipsB)
check("좋아하지 않음은 좋아함으로 읽지 않음", "소리·음악을 좋아함" not in m.student_traits([{"학생":"학생1","관찰":"노래를 좋아하지 않음"}])[0][0])
check("활동지 수업에는 뼈대 없음", m.mix_rule("국어", "x", A, 8, True, True) == "")
# 지시문에 들어가는가
p = core.plan_prompt("초6", TOPIC["과학"], A, [], "", "자료", [], subject="과학")
check("활동안 지시문에 뼈대·학생 방향 포함", "이번 수업 활동 뼈대" in p and "학생별 맞춤 방향" in p)
print("지시문 길이", len(p), "뼈대 길이", len(m.mix_rule("과학", TOPIC["과학"], A, 8)))
# 단조로운 활동안이면 한 번 다시 묻는가
def plan(engs): return json.dumps({"goal":"g","intro":"i","activities":[{"engine":e,"role":"알아보기","do":"하는 일"} for e in engs],"signature":"s","review":"r","quiz":"q","images":[]}, ensure_ascii=False)
calls = []
def ask(stage, text, images):
    calls.append(text)
    return plan(["pick"]*5+["connect","sort","pick"]) if len(calls) == 1 else plan(["compare","pick","sort","lab","trace","custom","order","lab"])
job = studio.Job(ask, "초6", TOPIC["과학"], A, "", "자료", [], {}, lambda x: None, subject="과학")
r = job.plan([])
check("단조로우면 한 번 다시 물어 더 나은 것으로", len(calls) == 2 and [a["engine"] for a in r["activities"]][0] == "compare" and "부족하다" in calls[1])
calls.clear()
def ask2(stage, text, images):
    calls.append(text); return plan(["compare","pick","sort","lab","trace","custom","order","lab"])
check("좋은 활동안은 다시 묻지 않음", studio.Job(ask2, "초6", "x", A, "", "자료", [], {}, lambda x: None, subject="과학").plan([]) and len(calls) == 1)
calls.clear()
def ask3(stage, text, images):
    calls.append(text); return plan(["pick"]*8)
j3 = studio.Job(ask3, "초6", "x", A, studio.lesson_preferences(["연결·짝짓기"], [], "", ""), "자료", [], {}, lambda x: None, subject="과학")
j3.plan([]); check("교사가 활동을 고르면 다시 묻지 않음", len(calls) == 1)
calls.clear()
j4 = studio.Job(ask3, "초6", "x", A, studio.lesson_preferences([], [], "", ""), "자료", [], {}, lambda x: None, subject="과학")
r4 = j4.plan([]); check("자동이고 다시 짠 것도 나쁘면 처음 것 유지(2번만 호출)", len(calls) == 2 and len(r4["activities"]) == 8)
print("ALL OK" if ok else "SOME FAILED")
