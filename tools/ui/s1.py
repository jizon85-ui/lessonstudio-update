from harness import *
IN='/home/user/t/in/'
def script(win):
    lb=[w for w in walk(win) if isinstance(w,tk.Listbox)][0]
    filedialog.askopenfilenames=lambda **k:[IN+"수업.pptx",IN+"활동지.docx",IN+"활동지.pdf",IN+"메모.txt",IN+"pic0.png"]
    find(win,"자료 추가",ttk.Button).invoke(); print("files",lb.size())
    out=os.path.join(home,"out.html"); filedialog.asksaveasfilename=lambda **k:out
    t0=time.time()
    find(win,"활동안 미리 보기",ttk.Button).invoke()
    def after_plan():
        print("plan time %.1f"%(time.time()-t0), [c[:5] for c in calls], asked); shot(win,"s1_plan")
        t1=time.time()
        find(win,"이 내용으로 수업 완성",ttk.Button).invoke()
        def after_build():
            print("build time %.1f"%(time.time()-t1),[c[:5] for c in calls][1:], asked[-3:]); print("saved",os.path.exists(out) and os.path.getsize(out))
            print(os.listdir(home), os.listdir(os.path.join(home,"LessonStudio")))
            shot(win,"s1_done"); win.destroy()
        wait_idle(win,after_build)
    wait_idle(win,after_plan)
run(script)
