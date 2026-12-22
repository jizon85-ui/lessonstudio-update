# -*- coding: utf-8 -*-
"""수업공방 온라인 업데이트.

배포한 뒤에도 프로그램 파일(app 폴더의 작은 파일들)만 인터넷에서 새로 받아 다음 실행부터 쓴다.
설치된 프로그램은 건드리지 않고 %LOCALAPPDATA%\\LessonStudio\\update\\<버전> 에 따로 둔다.
새 파일이 고장 나 있으면 run.pyw가 원래 들어 있던 파일로 되돌아간다.
"""
import hashlib
import json
import os
import re
import shutil
import time
import urllib.request
from pathlib import Path

UPDATE_URL = "https://raw.githubusercontent.com/jizon85-ui/lessonstudio-update/main/"
ALLOWED = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.\-]*\.(py|html|json|txt|ps1|ico)$")
NEEDED = ("studio.py", "lesson_core.py", "lesson_template.html", "teaching.txt", "version.json")
MAX_FILE, MAX_TOTAL = 3 * 1024 * 1024, 12 * 1024 * 1024


def vkey(version):
    return tuple(int(x) for x in re.findall(r"\d+", str(version or "")))[:6]


def read_version(folder):
    """(버전, 실행 파일 단계). 읽지 못하면 ("0", 0)."""
    try:
        data = json.loads((Path(folder) / "version.json").read_text(encoding="utf-8"))
        return str(data.get("version") or "0"), int(data.get("exe") or 0)
    except (OSError, ValueError, TypeError):
        return "0", 0


def update_root(root):
    return Path(root) / "update"


def bad_version(root):
    try:
        return (update_root(root) / "bad.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def mark_bad(root, version):
    try:
        update_root(root).mkdir(parents=True, exist_ok=True)
        (update_root(root) / "bad.txt").write_text(str(version), encoding="utf-8")
    except OSError:
        pass


def staged(root, bundled_version):
    """받아 둔 새 버전 폴더. 쓸 것이 없으면 None."""
    base = update_root(root)
    try:
        version = str(json.loads((base / "current.json").read_text(encoding="utf-8")).get("version") or "")
    except (OSError, ValueError, AttributeError):
        return None
    folder = base / version
    if not version or version == bad_version(root) or vkey(version) <= vkey(bundled_version):
        return None
    if not all((folder / name).is_file() for name in NEEDED):
        return None
    return folder


def _fetch(url, limit, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "LessonStudio-Updater", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("파일이 너무 큼")
    return data


def check(running_version, root, bundled_exe=0, base_url=None):
    """새 버전이 있으면 받아 두고 결과를 돌려준다.

    {"ready": 버전, "notes": 글} 새 버전을 받아 둠(다음 실행부터 적용) · {"notice": 글} 새 설치 파일 안내 · {} 할 일 없음.
    인터넷이 안 되거나 받다가 실패하면 {"failed": True}.
    """
    base_url = UPDATE_URL if base_url is None else base_url
    if not base_url:
        return {}
    out = {}
    try:
        man = json.loads(_fetch(base_url + "manifest.json?t=%d" % (time.time() // 300), 300000).decode("utf-8"))
        version, files = str(man.get("version") or ""), man.get("files")
        if int(man.get("exe") or 0) > int(bundled_exe or 0):
            out["notice"] = str(man.get("exe_note") or "새 설치 파일이 나왔습니다. 배포한 분에게 새 수업공방 파일을 받아 주세요.")[:400]
        if int(man.get("min_exe") or 0) > int(bundled_exe or 0):
            return out
        if not isinstance(files, dict) or vkey(version) <= vkey(running_version) or version == bad_version(root):
            return out
        if not re.match(r"^[0-9][0-9.]{0,30}$", version) or not all(n in files for n in NEEDED):
            return out
        base = update_root(root)
        final, tmp = base / version, base / (version + ".tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True, exist_ok=True)
        total = 0
        for name, info in files.items():
            if not ALLOWED.match(name) or not isinstance(info, dict):
                raise ValueError("허용되지 않는 파일 " + str(name))
            data = _fetch(base_url + "app/" + name, MAX_FILE)
            total += len(data)
            if total > MAX_TOTAL or hashlib.sha256(data).hexdigest() != str(info.get("sha256")):
                raise ValueError("파일 확인 실패 " + name)
            (tmp / name).write_bytes(data)
        if read_version(tmp)[0] != version:
            raise ValueError("버전 표시가 맞지 않음")
        shutil.rmtree(final, ignore_errors=True)
        os.replace(tmp, final)
        (base / "current.json").write_text(json.dumps({"version": version}), encoding="utf-8")
        for old in base.iterdir():      # 지난 버전 정리(지금 쓰는 것과 새것은 남긴다)
            if old.is_dir() and old.name not in (version, str(running_version)):
                shutil.rmtree(old, ignore_errors=True)
        out.update(ready=version, notes=str(man.get("notes") or "")[:600])
    except Exception:
        out["failed"] = True      # 인터넷이 안 되거나 받다가 실패함(자동 확인에서는 조용히 넘어간다)
    return out
