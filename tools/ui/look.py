# 프로그램 창의 모양을 찍고 빠르기를 잰다. 실행: xvfb-run -a -s "-screen 0 1400x1100x24" python3.12 tools/ui/look.py <그림 폴더>
# 재는 것: 창 크기 바꾸기, 창 옮기기, 탭 바꾸기를 여러 번 하고 화면을 다시 그리는 데 걸린 시간(ms, 가운데값)
import sys, statistics
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/look"
from harness import *
os.makedirs(OUT, exist_ok=True)
def snap(win, name):
    win.update(); subprocess.run(["import", "-window", "root", os.path.join(OUT, name + ".png")])
def timed(win, fn, n=40):
    ts = []
    for i in range(n):
        t = time.perf_counter(); fn(i); win.update(); ts.append((time.perf_counter() - t) * 1000)
    return "%.1f" % statistics.median(ts), "%.1f" % max(ts)
def script(win):
    memo = os.path.join(home, "메모.txt"); open(memo, "w", encoding="utf-8").write("분리배출을 배워요. 종이, 플라스틱, 캔을 나눠요.")
    filedialog.askopenfilenames = lambda **k: [memo]
    find(win, "자료 추가", ttk.Button).invoke()
    snap(win, "1_main")
    for label, name in (("설정", "3_settings"), ("넣고 싶은 활동", "4_choose"), ("학생 설정", "5_student"), ("기본 지침 보기", "7_rules")):
        try:
            find(win, label, ttk.Button).invoke(); win.update(); snap(win, name)
            d = tops(win)[-1]
            try: find(d, "완료", ttk.Button).invoke()
            except KeyError: d.destroy()
        except Exception as e:
            print("건너뜀", label, repr(e))
    find(win, "활동안 미리 보기", ttk.Button).invoke()
    def after_plan():
        snap(win, "2_plan")
        t1 = find(win, "① 수업 만들기"); t2 = find(win, "② 활동안")
        print("위젯 수", sum(1 for _ in walk(win)), "| 그림 수", len(win.tk.call("image", "names")))
        print("탭 바꾸기 ms(가운데, 최대)", timed(win, lambda i: (t1 if i % 2 else t2).invoke()))
        t1.invoke(); win.update()
        print("창 크기 바꾸기 ms", timed(win, lambda i: win.geometry("%dx%d+0+0" % (900 + (i % 8) * 40, 800 + (i % 5) * 40))))
        win.geometry("980x900+0+0"); win.update()
        print("창 옮기기 ms", timed(win, lambda i: win.geometry("+%d+%d" % (i * 7 % 200, i * 5 % 100))))
        win.geometry("620x560+0+0"); win.update(); time.sleep(0.3); win.update(); snap(win, "6_small")
        win.destroy()
    wait_idle(win, after_plan)
t0 = time.perf_counter()
run(script, (980, 1000))
