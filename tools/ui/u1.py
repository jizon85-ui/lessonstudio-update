import os,sys,tempfile,json
os.environ["LOCALAPPDATA"]=tempfile.mkdtemp()
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','app'))
import studio, lesson_core as core
plan=core.normalize_plan({"goal":"분리배출을 안다","intro":"쓰레기 사진 보기","activities":[
 {"engine":"mark","do":"다 쓴 물건 찾기","for":"모두","role":"알아보기","fit":""},
 {"engine":"connect","do":"물건과 통 잇기","for":"학생1, 학생2","role":"연습","fit":"큰 단추로"},
 {"engine":"custom","do":"페트병 버릴 준비","for":"모두","role":"대표"},
 {"engine":"sort","do":"알맞은 통에 담기","for":"모두","role":"적용"}],"signature":"페트병","review":"정리하기","quiz":"3문항","supports":"큰 단추","sources":"교과서","must":"","images":[2,3]})
t=core.plan_text(plan); print(t)
same=studio.plan_from_text(t,plan)
assert same==plan,(same,plan)
# 고치기: 2번 지우고, 순서 바꾸고, 새 활동 더하고, 목표 고침
e=t.replace("목표: 분리배출을 안다","목표: 종이와 플라스틱을 구분한다").splitlines()
i=[k for k,l in enumerate(e) if "물건과 통 잇기" in l][0]; del e[i:i+2]
e.insert(i,"  9) 교실 쓰레기통 사진에서 고르기")
e.insert(i+1,"     (사진은 교과서 12쪽)")
new=studio.plan_from_text("\n".join(e),plan)
print(json.dumps(new,ensure_ascii=False,indent=1))
assert new["goal"]=="종이와 플라스틱을 구분한다" and len(new["activities"])==4 and new["images"]==[2,3]
assert new["activities"][1]=={"engine":"","do":"교실 쓰레기통 사진에서 고르기 (사진은 교과서 12쪽)","for":"","role":"","fit":""}
assert new["activities"][2]["engine"]=="custom" and new["activities"][2]["role"]=="대표"
for bad in ("목표: x\n전개\n1. a\n2. b", t.replace("목표:","목 표 없음"), "\n".join(["목표: x","전개"]+["%d. 활동%d"%(k,k) for k in range(1,11)])):
    try: studio.plan_from_text(bad,plan); print("NO ERROR?!")
    except ValueError as ex: print("ok:",ex)
# 전개 머리줄을 지운 경우
print(len(studio.plan_from_text(t.replace("\n전개\n","\n"),plan)["activities"]))
# 보관함
for k in range(18): studio.archive_add("<html>%d</html>"%k,"g" if k%2 else "","과학_1단원_%d차시(내:용?)"%k)
L=studio.archive_list(); print(len(L),L[0][:2],sorted(os.listdir(studio.archive_dir()))[:3])
print(studio.save_settings({"a":1}), studio.load_settings().get("a"))
