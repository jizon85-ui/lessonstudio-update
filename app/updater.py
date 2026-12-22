# -*- coding: utf-8 -*-
"""수업공방 온라인 업데이트.

배포한 뒤에도 프로그램 파일(app 폴더의 작은 파일들)만 인터넷에서 새로 받아 다음 실행부터 쓴다.
설치된 프로그램은 건드리지 않고 %LOCALAPPDATA%\\LessonStudio\\update\\<버전> 에 따로 둔다.
새 파일이 고장 나 있으면 run.pyw가 원래 들어 있던 파일로 되돌아간다.
자동 확인과 수동 확인, 또는 창 두 개가 겹쳐도 update.lock을 잡은 한 곳만 update 폴더를 고친다.
"""
import hashlib
import json
import os
import re
import shutil
import time
import urllib.request
import uuid
from contextlib import contextmanager
from pathlib import Path

UPDATE_URL = "https://raw.githubusercontent.com/jizon85-ui/lessonstudio-update/main/"
ALLOWED = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.\-]*\.(py|html|json|txt|ps1|ico)$")
NEEDED = ("studio.py", "lesson_core.py", "lesson_template.html", "teaching.txt", "version.json")
MAX_FILE, MAX_TOTAL = 3 * 1024 * 1024, 12 * 1024 * 1024
LOCK_WAIT = 90        # 다른 곳에서 업데이트를 받는 중일 때 기다리는 시간(초)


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
    version = _current(base)
    folder = base / version
    if not version or version == bad_version(root) or vkey(version) <= vkey(bundled_version):
        return None
    if not all((folder / name).is_file() for name in NEEDED):
        return None
    return folder


class Busy(Exception):
    """다른 곳에서 업데이트를 받는 중이라 기다리다 그만둠."""


def _try_lock(f):
    """파일 잠금을 한 번 시도한다. 프로그램이 갑자기 꺼져도 운영체제가 저절로 풀어 준다."""
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


@contextmanager
def _locked(base, wait):
    """update 폴더를 고치는 동안 잡는 잠금. 같은 프로그램의 다른 스레드와 다른 창을 모두 막는다."""
    base.mkdir(parents=True, exist_ok=True)
    with open(base / "update.lock", "a+b") as f:      # 닫으면 잠금도 풀린다. 파일은 지우지 않는다
        end = time.monotonic() + wait
        while not _try_lock(f):
            if time.monotonic() >= end:
                raise Busy()
            time.sleep(0.2)
        try:
            yield
        finally:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def _replace(src, dst):
    """os.replace. Windows에서 백신이나 다른 창이 잠깐 열어 둔 경우를 위해 몇 번 더 해 본다."""
    for left in range(9, -1, -1):
        try:
            return os.replace(src, dst)
        except PermissionError:
            if not left:
                raise
            time.sleep(0.1)


def _current(base):
    try:
        return str(json.loads((base / "current.json").read_text(encoding="utf-8")).get("version") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def _set_current(base, version):
    """current.json을 한 번에 바꾼다. 읽는 쪽은 옛 내용이나 새 내용만 보고, 쓰다 만 내용은 보지 않는다."""
    tmp = base / ("current-%s.tmp" % uuid.uuid4().hex)
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": version}, f)
            f.flush()
            os.fsync(f.fileno())
        _replace(tmp, base / "current.json")
    finally:
        tmp.unlink(missing_ok=True)


def _complete(folder, files):
    """folder에 manifest의 파일이 모두 온전하게 들어 있는지."""
    try:
        return all(hashlib.sha256((folder / name).read_bytes()).hexdigest() == str(info.get("sha256"))
                   for name, info in files.items())
    except OSError:
        return False


def _download(base, version, files, base_url):
    """이번 작업만 쓰는 임시 폴더에 받아 확인한 뒤 <버전> 폴더로 옮긴다."""
    final = base / version
    tmp, old = (base / ("%s-%s.tmp" % (version, uuid.uuid4().hex)) for _ in range(2))
    try:
        tmp.mkdir()
        total = 0
        for name, info in files.items():
            data = _fetch(base_url + "app/" + name, MAX_FILE)
            total += len(data)
            if total > MAX_TOTAL or hashlib.sha256(data).hexdigest() != str(info.get("sha256")):
                raise ValueError("파일 확인 실패 " + name)
            (tmp / name).write_bytes(data)
        if read_version(tmp)[0] != version:
            raise ValueError("버전 표시가 맞지 않음")
        if final.exists():      # 깨진 채 남은 같은 버전: 지우는 대신 옆으로 옮겨 두고, 실패하면 되돌린다
            _replace(final, old)
        try:
            _replace(tmp, final)
        except OSError:
            if old.exists():
                _replace(old, final)
            raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(old, ignore_errors=True)


def _clean(base, keep):
    """지난 버전과, 중간에 꺼져서 남은 임시 폴더·파일을 치운다(잠금을 잡은 동안에만 부른다)."""
    for old in base.iterdir():
        if old.is_dir():
            if old.name not in keep:
                shutil.rmtree(old, ignore_errors=True)
        elif old.suffix == ".tmp":
            try:
                old.unlink()
            except OSError:
                pass


def _fetch(url, limit, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "LessonStudio-Updater", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("파일이 너무 큼")
    return data


def check(running_version, root, bundled_exe=0, base_url=None, wait=LOCK_WAIT):
    """새 버전이 있으면 받아 두고 결과를 돌려준다.

    {"ready": 버전, "notes": 글} 새 버전을 받아 둠(다음 실행부터 적용) · {"notice": 글} 새 설치 파일 안내 · {} 할 일 없음.
    인터넷이 안 되거나 받다가 실패하면 {"failed": True}.
    다른 곳에서 받는 중이라 wait초를 기다려도 차례가 오지 않으면 {"busy": True}.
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
        for name, info in files.items():
            if not ALLOWED.match(name) or not isinstance(info, dict):
                raise ValueError("허용되지 않는 파일 " + str(name))
        base = update_root(root)
        with _locked(base, wait):
            # 기다리는 사이에 다른 곳에서 상태를 바꿨을 수 있으니 잠금을 잡은 뒤에 다시 본다
            if version == bad_version(root):
                return out
            before, ready = _current(base), staged(root, running_version)
            if ready and vkey(ready.name) > vkey(version):      # 다른 곳에서 더 새 버전을 받아 둠: 되돌리지 않는다
                out.update(ready=ready.name, notes="")
                return out
            if not _complete(base / version, files):
                _download(base, version, files, base_url)
            if before != version:
                _set_current(base, version)
            # 다른 창이 막 열면서 쓰고 있을 수 있는 바로 전 버전도 남긴다
            _clean(base, {version, str(running_version), before})
        out.update(ready=version, notes=str(man.get("notes") or "")[:600])
    except Busy:
        out["busy"] = True
    except Exception:
        out["failed"] = True      # 인터넷이 안 되거나 받다가 실패함(자동 확인에서는 조용히 넘어간다)
    return out
