import os,sys,tempfile,json,subprocess,time
root=tempfile.mkdtemp()
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','app'))
import updater
print("ok   ->",updater.check("2026.12.14.3",root,2,"http://127.0.0.1:8765/"))
print("same ->",updater.check("2099.1.1.1",root,2,"http://127.0.0.1:8765/"))
print("down ->",updater.check("2026.12.14.3",root,2,"http://127.0.0.1:1/"))
print("staged",updater.staged(root,"2026.12.14.3"), sorted(os.listdir(os.path.join(root,"update","2099.1.1.1"))))
# 파일이 깨진 경우
import pathlib
m=pathlib.Path('/home/user/t/upd/repo/manifest.json'); d=json.loads(m.read_text()); d["version"]="2099.1.1.2"; d["files"]["studio.py"]["sha256"]="0"*64; m.write_text(json.dumps(d))
print("bad  ->",updater.check("2026.12.14.3",root,2,"http://127.0.0.1:8765/"), updater.staged(root,"2026.12.14.3"))
