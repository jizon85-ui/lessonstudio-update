# 수업을 만드는 동안 화면이 느려지지 않는지 잰다(탭 바꾸기·창 크기 바꾸기, ms 가운데값/최댓값).
# 실행: xvfb-run -a python3.12 tools/ui/s7.py <함께 넣을 수업 수>   (옛 버전과 견줄 때는 1)
import sys, statistics
N = int(sys.argv[1]) if len(sys.argv) > 1 else 3
from harness import *
def timed(win, fn, n=40):
    ts = []
    for i in range(n):
        t = time.perf_counter(); fn(i); win.update(); ts.append((time.perf_counter() - t) * 1000)
    return "%.1f / %.1f" % (statistics.median(ts), max(ts))
def script(win):
    memo = os.path.join(home, "메모.txt"); open(memo, "w", encoding="utf-8").write("분리배출을 배워요.")
    filedialog.askopenfilenames = lambda **k: [memo]; find(win, "자료 추가", ttk.Button).invoke()
    topic=[w for w in walk(win) if isinstance(w,ttk.Entry) and not isinstance(w,ttk.Combobox) and str(w.cget("textvariable")) and int(w.cget("width"))>10][0]
    fake["delay"] = 12
    real = studio.ask_claude
    def chatty(system,text,images,model,effort,progress=None,cancel=None,total=900,idle=300):   # 진짜처럼 진행 알림을 자주 보낸다
        t=time.time(); n=0
        while time.time()-t<fake["delay"]:
            if cancel is not None and cancel.is_set(): raise studio.Cancelled()
            n+=40; progress and progress("text",'"title": "활동 %d"'%n,n); time.sleep(0.02)
        return real(system,text,images,model,effort,progress,cancel,total,idle)
    studio.ask_claude = chatty
    prev = find(win, "활동안 미리 보기", ttk.Button)
    for k in range(N):
        topic.delete(0,"end"); topic.insert(0,"수업%d"%k); prev.invoke(); win.update()
    def measure():
        w, h = win.winfo_width(), win.winfo_height()
        print("함께 넣은 수업 %d개 · 크기 바꾸기 %s · 창 옮기기 %s" % (N, timed(win, lambda i: win.geometry("%dx%d" % (w - 40 + (i % 2) * 40, h - 30 + (i % 2) * 30))),
              timed(win, lambda i: win.geometry("+%d+%d" % (10 + i % 7, 10 + i % 5)))))
        tt=[]
        for i in range(60):
            t=time.perf_counter(); win.update(); tt.append((time.perf_counter()-t)*1000); time.sleep(0.05)
        print("가만히 있을 때 화면 갱신 %.1f / %.1f" % (statistics.median(tt), max(tt)))
        fake["delay"] = 0
        win.after(100, win.destroy)
    win.after(2500, measure)
run(script)
