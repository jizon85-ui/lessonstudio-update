# 학년을 두 단계로 고르는 칸 시험: 단추 글, 차림표 짜임, 고르면 단추 글과 지시문이 바뀌는지. 실행: xvfb-run -a -s "-screen 0 1400x1100x24" python3.12 tools/ui/s9.py <그림 폴더>
import sys
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/s9"
from harness import *
os.makedirs(OUT, exist_ok=True)
def snap(win, name):
    win.update(); subprocess.run(["import", "-window", "root", os.path.join(OUT, name + ".png")])
def script(win):
    b = find(win, "▾", ttk.Button)
    assert b.cget("text") == "초6 ▾", b.cget("text")
    menu = [w for w in win.winfo_children() if isinstance(w, tk.Menu)][0]
    groups = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)]
    assert groups == ["초등", "중학교", "고등학교", "전공과"], groups
    subs = [menu.nametowidget(menu.entrycget(i, "menu")) for i in range(4)]
    assert [s.index("end") + 1 for s in subs] == [6, 3, 3, 2]
    x, y = b.winfo_rootx(), b.winfo_rooty() + b.winfo_height()
    menu.post(x, y); win.update(); snap(win, "1_groups")
    menu.activate(0); menu.tk.call(menu._w, "postcascade", 0); win.update(); time.sleep(0.3); snap(win, "2_grades")
    menu.unpost(); subs[3].invoke(1); win.update()
    assert b.cget("text") == "전공과2 ▾", b.cget("text")
    subs[0].invoke(1); win.update()
    assert b.cget("text") == "초2 ▾"
    print("ok 학년 고르기"); win.destroy()
run(script, (1180, 1000))
