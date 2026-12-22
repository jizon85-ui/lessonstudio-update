from harness import *
IN='/home/user/t/in/'
def script(win):
    lb=[w for w in walk(win) if isinstance(w,tk.Listbox)][0]
    prev=find(win,"활동안 미리 보기",ttk.Button)
    def add(*names):
        filedialog.askopenfilenames=lambda **k:[IN+n for n in names]; find(win,"자료 추가",ttk.Button).invoke()
    def clear(): 
        find(win,"모두 비우기",ttk.Button).invoke()
    steps=[]
    def nxt():
        if steps: steps.pop(0)()
        else: win.destroy()
    def rep(tag):
        def f():
            print("##",tag,"|",find(win,"",ttk.Label) and "", asked[-2:]); del asked[:]; nxt()
        return f
    def a1():  # 깨진 파일
        add("깨진.pptx"); prev.invoke(); wait_idle(win,rep("broken"))
    def a2():
        clear(); add("메모.txt"); fake["mode"]="timeout"; prev.invoke(); wait_idle(win,rep("timeout"))
    def a3():
        fake["mode"]="garbage"; prev.invoke(); wait_idle(win,rep("garbage"))
    def a4():
        fake["mode"]="crash"; prev.invoke(); wait_idle(win,rep("crash"))
    def a5():
        fake["mode"]="ok"; fake["delay"]=3; prev.invoke(); win.after(800,lambda:(find(win,"취소",ttk.Button).invoke(), wait_idle(win,rep("cancel"))))
    def a6():  # 여러 차시
        fake["delay"]=0.2
        ents=[w for w in walk(win) if isinstance(w,ttk.Entry) and not isinstance(w,ttk.Combobox)]
        period_box(win).insert(0,"5-6"); od=os.path.join(home,"many"); os.makedirs(od); filedialog.askdirectory=lambda **k:od
        studio.os.startfile=lambda p:asked.append("startfile")
        prev.invoke(); wait_idle(win,lambda:(print(os.listdir(od)),rep("many")()))
    def a7():  # 없는 파일
        clear(); p=os.path.join(home,"gone.txt"); open(p,"w").write("x"); filedialog.askopenfilenames=lambda **k:[p]; find(win,"자료 추가",ttk.Button).invoke(); os.remove(p)
        ents=[w for w in walk(win) if isinstance(w,ttk.Entry) and not isinstance(w,ttk.Combobox)]; period_box(win).delete(0,"end")
        prev.invoke(); wait_idle(win,rep("gone"))
    def a8():  # 설정 창, 학생 창, 지침
        find(win,"설정",ttk.Button).invoke(); win.update(); shot(win,"s2_settings"); find(tops(win)[-1],"완료",ttk.Button).invoke()
        find(win,"넣고 싶은 활동",ttk.Button).invoke(); win.update(); shot(win,"s2_choose"); find(tops(win)[-1],"완료",ttk.Button).invoke()
        find(win,"학생 설정",ttk.Button).invoke(); win.update(); shot(win,"s2_student"); find(tops(win)[-1],"완료",ttk.Button).invoke()
        rep("dialogs")()
    steps[:]=[a1,a2,a3,a4,a5,a6,a7,a8]; nxt()
run(script)
