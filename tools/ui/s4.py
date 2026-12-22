from harness import *
IN='/home/user/t/in/'
studio.write_profile(None,"지적장애","김하늘은 그림 고르기를 잘함","김하늘")
def script(win):
    lb=[w for w in walk(win) if isinstance(w,tk.Listbox)][0]
    filedialog.askopenfilenames=lambda **k:[IN+"수업.pptx",IN+"활동지.pdf",IN+"메모.txt",IN+"pic0.png"]
    find(win,"자료 추가",ttk.Button).invoke()
    out=os.path.join(home,"out.html"); filedialog.asksaveasfilename=lambda **k:out
    PLAN["activities"][1]["for"]="학생1"
    prev=find(win,"활동안 미리 보기",ttk.Button)
    t0=time.time(); prev.invoke()
    box=[w for w in walk(win) if isinstance(w,tk.Text) and int(w.cget("height"))==5][0]   # 활동안 글 상자
    def p1():
        print("1st plan %.1fs"%(time.time()-t0)); txt=box.get("1.0","end"); print([(str(w),len(w.get("1.0","end"))) for w in walk(win) if isinstance(w,tk.Text)],asked); assert "김하늘" in txt, txt
        # 활동안 새로 받기 → 자료 다시 안 읽음
        t1=time.time(); find(win,"활동안 새로 받기",ttk.Button).invoke()
        def p2():
            print("2nd plan %.1fs"%(time.time()-t1), asked); del asked[:]
            # 고치기: 3번째 활동 줄 지우기 + 제목 고치기
            lines=box.get("1.0","end").splitlines(); i=[k for k,l in enumerate(lines) if l.strip().startswith("3.")][0]
            gone=lines.pop(i); lines=[l.replace("듣고 찾기","소리 듣고 김하늘이 찾기") for l in lines]
            box.delete("1.0","end"); box.insert("1.0","\n".join(lines)); shot(win,"s4_plan")
            cb=[w for w in walk(win) if isinstance(w,ttk.Checkbutton) and "보기 수" in str(w.cget("text"))][0]; cb.invoke()
            find(win,"이 내용으로 수업 완성",ttk.Button).invoke()
            def p3():
                b=[c for c in calls if c[0]=="build"][-1][5]
                print("removed:",gone.strip()); assert gone.strip().split(") ")[-1].split("  [")[0] not in b.split("교사가 확인한 활동안")[1].split("최종 피드백")[0]
                assert "김하늘" not in b and "학생1이 찾기" in b, "이름 가림 실패"
                print("feedback:", b.split("최종 피드백 ")[1].split("\n")[0][:200])
                print(asked); print("saved",os.path.getsize(out), os.listdir(os.path.join(home,"LessonStudio","lessons")))
                # 읽을 수 없게 고친 경우
                del asked[:]; box.delete("1.0","end"); box.insert("1.0","아무 말"); find(win,"이 내용으로 수업 완성",ttk.Button).invoke(); print(asked)
                del asked[:]; find(win,"처음 활동안으로 되돌리기",ttk.Button).invoke(); print(asked, "전개" in box.get("1.0","end"))
                # 보관함
                find(win,"만든 수업 보관함",ttk.Button).invoke(); win.update(); shot(win,"s4_archive")
                d=tops(win)[-1]; out2=os.path.join(home,"again.html"); filedialog.asksaveasfilename=lambda **k:out2
                find(d,"열어 보기",ttk.Button).invoke(); find(d,"다른 곳에 저장",ttk.Button).invoke(); print("again",os.path.getsize(out2), asked[-3:], os.listdir(home))
                # 설정 창 + 직접 업데이트 확인
                studio.updater.check=lambda *a,**k:{"ready":"2099.1.1.1","notes":"시험"}
                find(win,"설정",ttk.Button).invoke(); win.update(); d=tops(win)[-1]; shot(win,"s4_settings"); del asked[:]
                find(d,"새 버전 확인",ttk.Button).invoke()
                def p4():
                    print(asked); find(d,"완료",ttk.Button).invoke(); shot(win,"s4_update")
                    del asked[:]; find(win,"지금 다시 열어",ttk.Button).invoke(); print("restart:",asked)
                    find(win,"① 수업 만들기").invoke(); win.update(); shot(win,"s4_main"); win.destroy()
                win.after(1200,p4)
            wait_idle(win,p3)
        wait_idle(win,p2)
    wait_idle(win,p1)
run(script)
