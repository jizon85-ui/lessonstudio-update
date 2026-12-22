# 가짜 AI로 수업공방 화면을 실제로 눌러 보는 시험 틀. 실행: xvfb-run -a python3.12 tools/ui/s4.py (tkinter·Pillow 필요)
# 시험 자료 폴더(IN)와 화면 그림 폴더(/home/user/shots)는 시험하는 곳에 맞게 고쳐 쓴다.
import os,sys,tempfile,json,time,subprocess
home=tempfile.mkdtemp(); os.environ["LOCALAPPDATA"]=home; os.environ["HOME"]=home
APPDIR=os.environ.get("APPDIR",os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','app'))
sys.path.insert(0,APPDIR)
import tkinter as tk
from tkinter import messagebox, ttk, filedialog
asked=[]; answers={"yesno":True,"yesnocancel":True}
messagebox.askyesno=lambda *a,**k:(asked.append("yesno:"+str(a[1])[:70].replace("\n"," ")) or answers["yesno"])
messagebox.askyesnocancel=lambda *a,**k:(asked.append("ync:"+str(a[1])[:70].replace("\n"," ")) or answers["yesnocancel"])
messagebox.showinfo=lambda *a,**k:asked.append("info:"+str(a[1])[:160].replace("\n"," "))
messagebox.showerror=lambda *a,**k:asked.append("error:"+str(a[1])[:300].replace("\n"," "))
import studio, lesson_core as core
studio.updater.check=lambda *a,**k:{}
studio.webbrowser.open=lambda u:asked.append("open:"+u[-20:])
ex=json.load(open(os.path.join(APPDIR,'example_lesson.json'),encoding='utf-8'))
L=ex["lesson"]; acts=[s for s in L["steps"] if s["phase"]=="전개"]
PLAN={"goal":L["goal"],"intro":"예상","activities":[{"engine":s["engine"],"do":s["title"],"role":"알아보기","for":"모두"} for s in acts],"signature":"x","review":"r","quiz":"q","images":[1]}
calls=[]; fake={"delay":0.3,"mode":"ok"}
def fake_ai(system,text,images,model,effort,progress=None,cancel=None,total=900,idle=300):
    stage="plan" if '"activities"' in text and "LESSON_JSON" not in text else ("build" if "LESSON_JSON" in text else "fix")
    calls.append((stage,len(text),len(images or []),model,effort,text))
    t=time.time()
    while time.time()-t<fake["delay"]:
        if cancel is not None and cancel.is_set(): raise studio.Cancelled()
        time.sleep(0.05)
    if fake["mode"]=="timeout": raise TimeoutError("AI 응답이 너무 오래 걸립니다.")
    if fake["mode"]=="garbage": return "죄송합니다. 할 수 없습니다."
    if fake["mode"]=="crash": raise KeyError("boom")
    if stage=="plan": return "```json\n"+json.dumps(PLAN,ensure_ascii=False)+"\n```"
    if stage=="build":
        js=ex["js"]; js=js if isinstance(js,dict) else {1:js}
        return "===LESSON_JSON===\n"+json.dumps(L,ensure_ascii=False)+"\n"+"".join("===CUSTOM_JS_%s===\n%s\n"%(k,v) for k,v in js.items())+"===SIGNATURE_CSS===\n"+ex["css"]+"\n===END==="
    return "{}"
studio.ask_claude=fake_ai; studio.ask_codex=fake_ai; studio.ask_gemini=fake_ai
studio.find_claude=lambda:["fake"]; studio.claude_logged_in=lambda c:True; studio.claude_account=lambda c:"t@example.com"
studio.probe_models=lambda *a,**k:["sonnet","haiku","opus","fable"]
def walk(w):
    yield w
    for c in w.winfo_children(): yield from walk(c)
def find(root,text,cls=None):
    for w in walk(root):
        if cls is None or isinstance(w,cls):
            try:
                if text in str(w.cget("text")): return w
            except tk.TclError: pass
    raise KeyError(text)
def period_box(win):
    """차시 칸(화면 배치가 바뀌어도 찾을 수 있게 칸 너비로 찾는다)"""
    return [w for w in walk(win) if isinstance(w,ttk.Entry) and not isinstance(w,ttk.Combobox) and int(w.cget("width"))==5][0]
def tops(win): return [w for w in win.winfo_children() if isinstance(w,tk.Toplevel)]
def shot(win,name):
    win.update(); subprocess.run(["import","-window","root","/home/user/shots/%s.png"%name])
def wait_idle(win,then,limit=60):
    """취소 단추가 꺼질 때까지(작업 끝) 기다렸다가 then 실행"""
    t=time.time()
    def chk():
        c=find(win,"취소",ttk.Button)
        if "disabled" in c.state() or time.time()-t>limit: win.after(300,then)
        else: win.after(100,chk)
    win.after(400,chk)
def run(script,size=None):
    orig=tk.Tk.mainloop
    def fakeloop(win,*a):
        if size: win.geometry("%dx%d+0+0"%size)
        import traceback
        win.report_callback_exception=lambda *a:(traceback.print_exception(*a),win.after(200,win.destroy))
        def go():
            try: script(win)
            except Exception:
                import traceback; traceback.print_exc(); win.destroy()
        win.after(1500,go); orig(win,*a)
    tk.Tk.mainloop=fakeloop
    studio.main()
    log=os.path.join(home,"LessonStudio","error.log")
    print("error.log:",open(log,encoding="utf-8").read()[-1500:] if os.path.exists(log) else "없음")
