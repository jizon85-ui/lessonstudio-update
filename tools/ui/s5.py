from harness import *
IN='/home/user/t/in/'
os.makedirs(os.path.join(home,"LessonStudio"),exist_ok=True)
open(os.path.join(home,"LessonStudio","timing.log"),"w",encoding="utf-8").write("2026-12-21 10:00\tClaude\t빠르게 (권장)\t그림 3→1장\t활동안 42초\t수업 제작 185초\n")
def script(win):
    filedialog.askopenfilenames=lambda **k:[IN+"메모.txt"]; find(win,"자료 추가",ttk.Button).invoke()
    fake["delay"]=2.5
    find(win,"활동안 미리 보기",ttk.Button).invoke()
    win.after(1800,lambda:shot(win,"s5_busy"))
    def p1():
        answers["yesno"]=False; del asked[:]
        win.event_generate("<<x>>"); win.tk.call("wm","protocol",".","WM_DELETE_WINDOW")
        cb=win.protocol("WM_DELETE_WINDOW"); win.tk.call(cb); print("close asked:",asked, win.winfo_exists())
        find(win,"① 수업 만들기").invoke(); win.update(); shot(win,"s5_small"); win.destroy()
    wait_idle(win,p1)
run(script,(820,620))
