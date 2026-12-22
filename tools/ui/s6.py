# 학생 자료 가져오기(직접 고르기)와 AI에 보낼 학생 정보(기본=지원 정보만, 원문=미리보기 뒤)를 화면에서 눌러 본다.
from harness import *
A=studio.write_profile(None,"지적장애","한빛병원 다님. 무발화임","")
B=studio.write_profile(None,"자폐성 장애","공룡을 좋아함","김하늘")
docs=[]
for n,t in (("가.txt","성명: 박바다\n지적장애\n낱말을 읽을 수 있음"),("나.txt","성명: 김하늘\n색칠을 좋아함"),("다.txt","성명: 이구름\n집중이 짧음")):
    p=os.path.join(home,n); open(p,"w",encoding="utf-8").write(t); docs.append(p)
def radios(w): return [c for c in walk(w) if isinstance(c,ttk.Radiobutton)]
def texts(): return [c[5] for c in calls]
def script(win):
    before=studio.load_profiles()
    find(win,"학생 설정",ttk.Button).invoke(); d=tops(win)[-1]
    filedialog.askopenfilenames=lambda **k:docs
    find(d,"자료에서 가져오기",ttk.Button).invoke(); w=[x for x in walk(d) if isinstance(x,tk.Toplevel) and x is not d][-1]; win.update()
    assert studio.load_profiles()==before
    table=[x for x in walk(w) if isinstance(x,ttk.Treeview)][0]; who=[x for x in walk(w) if isinstance(x,ttk.Combobox)][0]
    find(w,"고른 대로 저장").invoke(); assert "아직 고르지 않은" in asked[-1] and studio.load_profiles()==before
    find(w,"새 학생으로",ttk.Radiobutton).invoke()
    table.selection_set("1"); win.update(); who.current(1); who.event_generate("<<ComboboxSelected>>"); win.update(); shot(win,"s6_import")
    table.selection_set("2"); win.update(); find(w,"가져오지 않기",ttk.Radiobutton).invoke()
    table.selection_set("0"); win.update()
    print([table.item(i,"values") for i in table.get_children()])
    find(w,"고른 대로 저장").invoke(); win.update()
    rows=studio.load_profiles(); print(rows)
    assert len(rows)==3 and rows[0]==before[0] and rows[1]["observation"].startswith("공룡을 좋아함") and "색칠" in rows[1]["observation"] and rows[2]["name"]=="박바다"
    shot(win,"s6_students"); find(d,"완료",ttk.Button).invoke(); win.update(); shot(win,"s6_main")
    win.after(300,lambda:(shot(win,"s6_safe"),find(tops(win)[-1],"닫기",ttk.Button).invoke())); find(win,"AI에 보낼 내용",ttk.Button).invoke()
    filedialog.askopenfilenames=lambda **k:[memo]; memo=os.path.join(home,"메모.txt"); open(memo,"w",encoding="utf-8").write("덧셈 공부")
    find(win,"자료 추가",ttk.Button).invoke()
    prev=find(win,"활동안 미리 보기",ttk.Button); raw=find(win,"관찰 원문도",ttk.Checkbutton)
    out=os.path.join(home,"out.html"); filedialog.asksaveasfilename=lambda **k:out
    def press(label,name):
        def f():
            d=tops(win)[-1]; shot(win,name); find(d,label,ttk.Button).invoke()
        return f
    def plan1():
        assert calls and all("한빛" not in t and "무발화" not in t and "수업 지원" in t for t in texts()); 
        find(win,"이 내용으로 수업 완성",ttk.Button).invoke(); wait_idle(win,build1)
    def build1():
        assert any(c[0]=="build" for c in calls) and all("한빛" not in t for t in texts()); del calls[:]
        raw.invoke(); win.after(400,press("취소","s6_raw")); prev.invoke(); assert not calls and raw.instate(["selected"])
        win.after(400,press("원문 빼고","s6_raw")); prev.invoke(); wait_idle(win,plan2)
    def plan2():
        assert calls and all("한빛" not in t for t in texts()) and not raw.instate(["selected"]); del calls[:]
        raw.invoke(); win.after(400,press("이 원문을","s6_raw")); prev.invoke(); wait_idle(win,plan3)
    def plan3():
        assert calls and all("한빛" in t and "김하늘" not in t for t in texts()); studio.delete_profile(A)   # 활동안 뒤에 학생을 지워도 번호가 그대로
        find(win,"이 내용으로 수업 완성",ttk.Button).invoke(); wait_idle(win,build3)
    def build3():
        assert calls[-1][0]=="build" and "한빛" in calls[-1][5]; del calls[:]
        prev.invoke(); wait_idle(win,plan4)
    def plan4():
        assert calls and all("한빛" not in t and "수업 지원" in t for t in texts()); print("S6 통과"); win.destroy()
    prev.invoke(); wait_idle(win,plan1)
run(script,(1100,760) if len(sys.argv)<2 else tuple(map(int,sys.argv[1].split("x"))))
