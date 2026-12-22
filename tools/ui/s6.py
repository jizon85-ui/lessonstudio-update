# 수업 여러 개를 함께 만드는 시험: 가짜 AI로 4개를 넣어 성공·실패·그만두기를 섞고, 한도(2개)·줄 서기·입력이 섞이지 않는지 본다.
from harness import *
IN='/home/user/t/in/'
live=[0]; peak=[0]; ok=[]
def check(name,cond,extra=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"),name,extra)
def script(win):
    filedialog.askopenfilenames=lambda **k:[IN+"메모.txt"]; find(win,"자료 추가",ttk.Button).invoke()
    prev=find(win,"활동안 미리 보기",ttk.Button)
    topic=[w for w in walk(win) if isinstance(w,ttk.Entry) and not isinstance(w,ttk.Combobox) and str(w.cget("textvariable")) and int(w.cget("width"))>10][0]
    real=studio.ask_claude
    def counted(system,text,images,model,effort,progress=None,cancel=None,total=900,idle=300):
        live[0]+=1; peak[0]=max(peak[0],live[0])
        try:
            if "실패할수업" in text: 
                time.sleep(0.4); raise RuntimeError("Claude 생성 실패. 로그인 상태, 첨부 크기와 사용 한도를 확인해 주세요.\nYou've hit your usage limit · resets 3pm")
            return real(system,text,images,model,effort,progress,cancel,total,idle)
        finally: live[0]-=1
    studio.ask_claude=counted
    fake["delay"]=1.5
    names=["첫째수업","실패할수업","셋째수업","넷째수업"]
    for n in names:
        topic.delete(0,"end"); topic.insert(0,n); prev.invoke()
    win.update()
    def rows():
        return [w.cget("text") for w in walk(win) if isinstance(w,ttk.Label) and str(w.cget("text"))[:3] in ("1. ","2. ","3. ","4. ","5. ")]
    def row_buttons(no):
        for w in walk(win):
            if isinstance(w,ttk.Label) and str(w.cget("text")).startswith("%d. "%no):
                return {b.cget("text"):b for b in w.master.winfo_children()[0].winfo_children()}
        return {}
    def states():
        return {no:[c.cget("text") for c in walk(win) if isinstance(c,ttk.Label) and c.master in [w.master for w in walk(win) if isinstance(w,ttk.Label) and str(w.cget("text")).startswith("%d. "%no)] and c.cget("style")=="Small.TLabel"][0] for no in (1,2,3,4)}
    st=states(); print(st)
    check("줄 4개가 생김",len(rows())==4,rows())
    check("2개만 먼저 시작하고 나머지는 줄 서기",sum("줄 서서" in v for v in st.values())==2)
    check("만드는 중에도 미리 보기 단추를 누를 수 있음","disabled" not in prev.state())
    check("취소 단추가 ‘모두 취소’로 바뀜",find(win,"취소",ttk.Button).cget("text")=="모두 취소")
    shot(win,"s6_running")
    def t1():   # 0.9초 뒤: 넷째(줄 서 있음)를 그만두기
        row_buttons(4)["그만두기"].invoke(); win.update()
        check("줄 서 있던 수업 그만두기",("그만두었어요" in states()[4]))
    win.after(300,t1)
    def t2():   # 실패(한도)한 뒤
        st=states(); print(st, asked)
        check("실패한 수업은 그 줄에만 표시",("만들지 못했어요" in st[2]))
        check("한도 안내 문구",any("사용량 한도에 닿은" in a for a in asked))
        check("한도면 줄 서 있던 수업을 멈춰 둠",("멈춰 두었어요" in st[3]) and "지금 시작" in row_buttons(3))
        check("첫째는 영향 없이 계속",("줄 서서" not in st[1]) and "만들지 못" not in st[1])
        shot(win,"s6_limit")
        row_buttons(3)["지금 시작"].invoke()
    win.after(1300,t2)
    def t3():   # 모두 끝난 뒤: 첫째·셋째는 활동안 준비됨
        st=states(); print(st)
        check("함께 돈 AI 호출이 2개를 넘지 않음",peak[0]==2,peak[0])
        check("첫째·셋째 활동안 준비됨","활동안 준비됨" in st[1] and "활동안 준비됨" in st[3])
        plans=[c for c in calls if c[0]=="plan"]
        check("주제가 작업마다 따로 들어감",sorted(n for n in names for c in plans if n in c[5])==sorted(["첫째수업","셋째수업"]),[n for n in names for c in plans if n in c[5]])
        box=[w for w in walk(win) if isinstance(w,tk.Text) and int(w.cget("height"))==5][0]
        out={1:os.path.join(home,"one.html"),3:os.path.join(home,"three.html")}
        # 첫째 활동안을 고치고 완성 누름 → 만드는 동안 셋째 활동안을 보고 완성 누름
        row_buttons(1)["활동안 보기"].invoke(); win.update()
        lines=box.get("1.0","end").replace("듣고 찾기","첫째만 고친 활동"); box.delete("1.0","end"); box.insert("1.0",lines)
        fake["delay"]=1.2
        go=find(win,"이 내용으로 수업 완성",ttk.Button); go.invoke(); win.update()
        check("만드는 중인 수업은 완성 단추가 꺼짐","disabled" in go.state())
        row_buttons(3)["활동안 보기"].invoke(); win.update()
        check("셋째 활동안에는 첫째에서 고친 글이 없음","첫째만 고친 활동" not in box.get("1.0","end"))
        check("셋째는 완성 단추를 누를 수 있음","disabled" not in go.state())
        filedialog.asksaveasfilename=lambda **k:out[3]      # 마지막에 끝나는 수업은 저장 창이 저절로 뜬다
        go.invoke(); win.update(); shot(win,"s6_building")
        # 닫으려 하면 물어봄
        answers["yesno"]=False; del asked[:]; win.tk.call(win.protocol("WM_DELETE_WINDOW"))
        check("만드는 중에 닫으려 하면 물어봄",any("2개를 만들고" in a for a in asked) and win.winfo_exists(),asked)
        answers["yesno"]=True
        def t4():
            st=states(); print(st, asked)
            builds=[c[5] for c in calls if c[0]=="build"]
            check("수업 2개 완성","수업 완성" in st[1] and "수업 완성" in st[3])
            check("고친 활동안은 첫째 수업에만 들어감",sum("첫째만 고친 활동" in b for b in builds)==1 and all(("첫째수업" in b)==("첫째만 고친 활동" in b) for b in builds))
            check("먼저 끝난 수업은 저장 창을 띄우지 않고 줄에 남김, 마지막 수업은 저장 창이 뜸","아직 저장하지" in st[1] and os.path.exists(out[3]) and not os.path.exists(out[1]),st)
            filedialog.asksaveasfilename=lambda **k:out[1]; row_buttons(1)["저장"].invoke()
            win.update(); st=states()
            check("수업마다 따로 저장",os.path.exists(out[1]) and os.path.exists(out[3]) and "저장했어요" in st[1] and "저장했어요" in st[3],st)
            check("보관함에 2개",len(studio.archive_list())==2)
            # 실패한 수업 다시 시도 → 이번에는 성공
            studio.ask_claude=real; fake["delay"]=0.3
            row_buttons(2)["다시 시도"].invoke()
            def t5():
                st=states(); print(st)
                check("다시 시도하면 활동안이 준비됨","활동안 준비됨" in st[2])
                check("취소 단추는 다시 꺼지고 ‘취소’로",find(win,"취소",ttk.Button).cget("text")=="취소")
                row_buttons(4)["지우기"].invoke(); win.update()
                check("끝난 줄 지우기",not any(r.startswith("4. ") for r in rows()))
                find(win,"① 수업 만들기").invoke(); win.update(); shot(win,"s6_done")
                print("결과: %d/%d 통과"%(sum(ok),len(ok))); win.destroy()
            wait_idle(win,t5)
        wait_idle(win,t4)
    win.after(1400,lambda:wait_idle(win,t3))
run(script)
