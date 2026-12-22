"""Dry-run the teacher window construction with stub Tk widgets, no display or API calls."""
import sys, tkinter as tk, types, os, tempfile
from pathlib import Path
_test_home=tempfile.TemporaryDirectory()
os.environ["LOCALAPPDATA"]=_test_home.name
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
from tkinter import ttk
import studio
class Var:
 def __init__(self,*a,value=None,**k):self.v=value if value is not None else k.get('value','')
 def get(self):return self.v
 def set(self,v):self.v=v
 def trace_add(self,*x):return "trace"
class Widget:
 all=[]
 def __init__(self,master=None,**kw):
  self.master=master;self.kw=dict(kw);self.children=[];self.bindings={};self.states=set();self.visible=False
  if master and hasattr(master,'children'):master.children.append(self)
  Widget.all.append(self);self.tk=self
 def configure(self,**kw):self.kw.update(kw)
 config=configure
 def cget(self,k):return self.kw.get(k,"")
 def __getitem__(self,k):return self.cget(k)
 def __setitem__(self,k,v):self.kw[k]=v
 def pack(self,**kw):self.visible=True;self.packed=kw
 def pack_forget(self):self.visible=False
 def grid(self,**kw):self.visible=True;self.gridded=kw
 def grid_configure(self,**kw):self.gridded.update(kw)
 def place(self,**kw):self.visible=True
 def after(self,*a,**kw):return "scheduled"
 def after_cancel(self,*a):pass
 def bind(self,event,fn,**kw):self.bindings[event]=fn
 def bind_all(self,*a,**kw):pass
 def state(self,a=None):
  if isinstance(a,str):return "normal"
  if a is None:return tuple(self.states)
  for x in a:
   if x.startswith("!"):self.states.discard(x[1:])
   else:self.states.add(x)
 def winfo_children(self):return self.children
 def winfo_fpixels(self,*a):return 96
 def winfo_screenwidth(self):return 1440
 def winfo_screenheight(self):return 1000
 def winfo_width(self):return 1140
 def winfo_height(self):return 910
 def winfo_reqwidth(self):return 800
 def winfo_reqheight(self):return 600
 def winfo_ismapped(self):return self.visible
 def winfo_exists(self):return True
 def get(self,*a):return ""
 def set(self,*a):pass
 def curselection(self):return ()
 def size(self):return 0
 def invoke(self):
  v=self.kw.get('variable');value=self.kw.get('value')
  if v is not None and value is not None:v.set(value)
  cmd=self.kw.get('command')
  if cmd and 'disabled' not in self.states:return cmd()
 def __getattr__(self,n):
  if n.startswith('__'):raise AttributeError(n)
  return lambda *a,**kw:None
class Root(Widget):
 def mainloop(self):
  if "<Configure>" in self.bindings:
   f=self.bindings["<Configure>"]
   f(types.SimpleNamespace(widget=self,width=1330))
   # sidebar should exist and be shown at wide width, hidden when narrow.
   side=[w for w in Widget.all if w.cget("style")=="Side.TFrame" and w.master is self]
   assert len(side)==1 and side[0].visible
   f(types.SimpleNamespace(widget=self,width=700));assert not side[0].visible
   f(types.SimpleNamespace(widget=self,width=1330));assert side[0].visible
class Style:
 def __init__(self,*a,**k):pass
 def __getattr__(self,n):return lambda *a,**k:None
class Photo:
 def __init__(self,*a,**k):pass
for n in "Frame Label Text Listbox Canvas Toplevel Scrollbar Button Checkbutton Entry Radiobutton LabelFrame".split():setattr(tk,n,type(n,(Widget,),{}))
for n in "Frame Label Entry Text Button Radiobutton Checkbutton Combobox Progressbar Separator Scrollbar Spinbox LabelFrame Notebook Treeview".split():setattr(ttk,n,type(n,(Widget,),{}))
ttk.Style=Style;tk.Tk=Root;tk.PhotoImage=Photo;tk.StringVar=tk.IntVar=tk.BooleanVar=tk.DoubleVar=Var
studio.find_claude=lambda:None
studio.claude_logged_in=lambda *a:False
studio.updater.check=lambda *a,**k:{}
studio.load_settings=lambda:dict(studio.DEFAULTS,auto_update=False)
studio.save_settings=lambda *a:None
studio.set_icon=lambda *a:None
studio.enable_drop=lambda *a:False
studio.main()
side=[w for w in Widget.all if w.cget('style')=='Side.TFrame']
assert side,"new skin fallback/side not reached"
assert len([w for w in Widget.all if w.cget('style')=='Pastel.Card.TFrame'])==4
print("PASS new theme window creation, 4 panels, responsive sidebar wide/narrow/wide")
