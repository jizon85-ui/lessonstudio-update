from harness import *
IN='/home/user/t/in/'
def script(win):
    prev=find(win,"활동안 미리 보기",ttk.Button)
    filedialog.askopenfilenames=lambda **k:[IN+"메모.txt"]; find(win,"자료 추가",ttk.Button).invoke()
    ents=[w for w in walk(win) if isinstance(w,ttk.Entry) and not isinstance(w,ttk.Combobox)]
    print([str(e) for e in ents])
    period_box(win).insert(0,"5-6"); od=os.path.join(home,"many"); os.makedirs(od); filedialog.askdirectory=lambda **k:od
    studio.os.startfile=lambda p:asked.append("startfile")
    prev.invoke(); print(asked)
    wait_idle(win,lambda:(print(os.listdir(od),asked),shot(win,"s3"),win.destroy()))
run(script)
