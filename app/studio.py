# -*- coding: utf-8 -*-
"""수업공방 · 특수학교 수업 제작 (빠른 생성 구조)

미리 만든 활동 틀(lesson_template.html)에 AI가 내용(JSON)과 대표 활동 하나만 채워 넣는다.
- 형식 오류는 문제 있는 부분만 다시 요청한다(부분 보정).
- 활동안과 수업 제작에 서로 다른 모델·effort를 쓴다.
- 수업 제작 단계에는 활동안에서 고른 그림만 보낸다.
- 응답을 스트리밍으로 받아 진행 상황을 보여 준다.
"""
import base64
import contextlib
import io
import json
import mimetypes
import os
import queue
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import lesson_core as core
import updater

try:
    import studio_look
except Exception:  # 꾸밈 파일이 없거나 고장 나면 단순한 모양으로 연다
    studio_look = None

try:
    from PIL import Image
except Exception:  # Pillow가 없어도 동작하되 그림을 줄이지 못한다
    Image = None

APP = "수업공방 · 특수학교 수업 제작"
HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
VERSION = updater.read_version(HERE)[0]
BUNDLED_EXE = updater.read_version(os.getenv("LESSONSTUDIO_BUNDLED") or HERE)[1]
ROOT = Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local" / "share") / "LessonStudio"
ROOT.mkdir(parents=True, exist_ok=True)
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")
MAX_IMAGES, MAX_BYTES, MAX_TEXT = 80, 150 * 1024 * 1024, 60000
SEND_BUDGET = 7 * 1024 * 1024       # claude -p 표준 입력 한도(10MB)보다 넉넉히 작게
BUILD_IMAGES = 16                   # 수업 제작 단계에 보내는 그림 수 상한

SPEEDS = {
    "빠르게 (권장)": {"plan": ("haiku", "low"), "build": ("sonnet", "low")},
    "균형": {"plan": ("sonnet", "low"), "build": ("sonnet", "medium")},
    "꼼꼼하게": {"plan": ("sonnet", "medium"), "build": ("opus", "medium")},
}
DEFAULTS = {"provider": "Claude", "speed": "빠르게 (권장)", "timeout_min": 15, "grade": "초6",
            "plan_model": "", "plan_effort": "", "build_model": "", "build_effort": "", "gemini_model": "", "gpt_model": "",
            "parallel": 2}
GRADES = core.GRADES
KINDS = ["자폐성 장애", "발달장애", "지적장애", "지체장애", "청각장애", "시각장애", "중복장애"]

AUTO_ACTIVITY, AUTO_SUPPORT = "교과서에 맞게", "자동 추천"
PRESETS = {
    "교과서에 맞게": "자료에서 목표와 장면을 직접 찾아 가장 적합한 대표 활동을 고른다. 교사가 고르지 않아도 조작 방식이 서로 다른 활동을 "
                "풍부하게 구성한다. 누구나 하는 공통 활동을 바탕으로 하고 학생 차이가 큰 부분에는 맞춤 활동을 더한다.",
    "그림 크게 보기": "그림의 중요한 부분을 잘라 크게 제시한다. 살펴본 뒤 다른 장면에 적용한다.",
    "연결·짝짓기": "의미 있는 짝을 연결하는 활동(connect)을 한 번 포함한다.",
    "오려 붙이기": "분리된 원본 조각을 골라 필요한 자리에 붙여 장면을 완성한다(paste).",
    "색칠·표시하기": "색을 골라 손가락으로 직접 칠하는 색칠하기 활동(color)을 넣는다. 누르면 색이 덧씌워지는 방식으로 대신하지 않는다. 표시만 하면 되는 곳은 mark를 쓴다.",
    "말 대신 그림으로": "그림이나 낱말을 골라 요구나 생각을 문장으로 전달하는 활동(express)을 포함한다.",
    "생활 속 문제 해결": "교과서에서 알아낸 단서를 새로운 생활 장면에 적용해 학생이 문제를 직접 고치게 한다.",
    "순서 배열하기": "장면을 시간 또는 절차 순서로 배열하고 전체 흐름을 다시 확인한다(order).",
    "분류함에 담기": "판단 기준을 발견한 후 사물을 범주별 통에 담는다(sort).",
    "장면 속 단서 찾기": "교과서 장면 안의 근거를 직접 표시하고 그 단서로 판단한다(mark).",
    "전후 비교·실험": "버튼으로 상태를 바꿔 이전과 이후를 비교한다(compare). 또는 대표 활동에서 조건을 직접 바꾼다.",
    "따라쓰기·그리기": "목표 낱말이나 모양 위에 직접 쓰고 지우거나 본과 비교한다(trace).",
    "소리 듣고 탐색하기": "음성으로 들려주는 낱말이나 특징 설명을 듣고 알맞은 그림을 고른다(listen). 글자 단서도 함께 준다.",
    "역할놀이·대화": "상황 속 역할을 맡아 그림·낱말을 골라 상대에게 전달한다.",
    "이야기 이어 만들기": "장면을 골라 앞뒤 사건을 이어 보고 완성한 이야기를 다시 듣는다.",
    "장면 속 오류 고치기": "그림에서 어울리지 않는 행동이나 사물을 찾아 직접 바꾼다.",
    "낱말·문장 조립": "그림이나 낱말을 차례로 골라 의미가 통하는 문장을 구성하고 다시 듣는다(express).",
    "수량·크기 비교": "직접 세거나 나란히 놓아 양과 크기를 비교한다.",
    "리듬 따라 두드리기": "시각 신호에 맞추어 두드리며 빠르기를 스스로 조절한다(자동 진행 없이).",
    "악기 체험": "화면의 장구·북·실로폰·건반·기타를 눌러 소리를 내고 교과서의 장단이나 가락을 순서대로 연주한다(instrument).",
    "수학 문제 풀기": "그림을 눌러 세고 숫자판으로 답하는 문제를 3~4개 이어서 푼다(math).",
    "모의 실험": "조건을 골라 실험하고 결과를 비교한다(lab). 교과서에 나온 실험만 쓴다.",
}
SUPPORTS = {
    "자동 추천": "저장된 학생 관찰을 먼저 반영한다. 관찰이 없으면 큰 그림·짧은 안내·단순한 터치로 시작한다.",
    "큰 버튼·두 번 터치": "정밀한 드래그 없이 모든 과제를 완수하게 한다. 대표 활동도 탭만으로 끝낼 수 있게 한다.",
    "한 단계씩": "한 번에 지시 한 가지와 핵심 장면만 제시한다.",
    "그림·음성 안내": "문해 또는 발화를 요구하지 않고 그림과 한국어 음성으로 풀 수 있게 한다.",
    "보기 두 개부터": "선택지를 두 개부터 제공한다. 보기는 쉬운 것부터 적는다.",
    "시선·가리키기": "선택지를 적게, 서로 뚜렷이 다르게 하여 파트너가 대신 눌러 응답을 기록할 수 있게 한다.",
    "그림 의사소통판": "기능성 그림과 낱말로 요청·거절·선택을 표현하는 개방형 고르기를 넣는다.",
    "쉬운 낱말": "한 문장에 행동 하나를 담고 추상어를 친숙한 어휘로 바꾼다.",
    "시범 먼저 보기": "대표 활동에 시범을 다시 볼 수 있는 버튼을 둔다.",
    "같은 방식 반복": "익숙한 조작을 유지하며 예시만 바꿔 일반화한다. 같은 활동 틀을 두 번 쓴다.",
    "시각 일정표": "각 단계 제목을 짧고 일관되게 써서 순서를 예측할 수 있게 한다.",
    "높은 명암 대비": "그림을 직접 그릴 때 윤곽을 굵게, 배경과 대비를 높인다.",
    "움직임 줄이기": "대표 활동에 깜빡임과 자동 애니메이션을 쓰지 않는다.",
    "무음·자막 중심": "음성 없이도 풀 수 있게 모든 단서를 그림과 글로 준다.",
    "실수 되돌리기": "대표 활동에 되돌리기 버튼을 둔다.",
    "쉬어가기": "한 단계가 짧게 끝나도록 과제를 작게 나눈다.",
}
REVISIONS = ["그대로 만들기", "보기 수를 줄여 주세요", "원본 그림을 더 크게 써 주세요", "활동을 더 쉽게 해 주세요", "생활 속 적용 활동을 늘려 주세요"]


class Cancelled(Exception):
    pass


def resource(name):
    return HERE / name


def load_settings():
    data = dict(DEFAULTS)
    try:
        data.update(json.loads((ROOT / "settings.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    if data["speed"] not in SPEEDS:
        data["speed"] = DEFAULTS["speed"]
    return data


def save_settings(data):
    """설정을 저장한다. 디스크 문제로 저장하지 못해도 하던 일은 계속한다(다른 프로그램이 읽는 중이어도 깨지지 않게 바꿔치기)."""
    try:
        tmp = ROOT / "settings.json.tmp"
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, ROOT / "settings.json")
        return True
    except OSError:
        return False


def stage_model(settings, stage):
    """단계(plan/build)에 쓸 (모델, effort). settings.json의 직접 지정이 빠르기 설정보다 우선한다."""
    model, effort = SPEEDS[settings["speed"]]["plan" if stage == "plan" else "build"]
    key = "plan" if stage == "plan" else "build"
    return settings.get(key + "_model") or model, settings.get(key + "_effort") or effort


# ChatGPT(Codex)에서 고를 수 있는 모델. 2026-12 OpenAI 모델 안내 기준. 빈 값은 계정 기본 모델.
GPT_AUTO = "자동 (계정 기본 모델)"
GPT_MODELS = {GPT_AUTO: "", "GPT-6.3 Astra (가장 꼼꼼함·최신)": "gpt-6.3-astra", "GPT-6.2 Astra (꼼꼼함)": "gpt-6.2-astra", "GPT-6.2 Sol (일반 작업)": "gpt-6.2-sol",
              "GPT-6.1 Terra (빠름)": "gpt-6.1-terra", "GPT-6 Luna (가장 가벼움)": "gpt-6-luna"}


CLAUDE_AUTO = "자동 (빠르기에 맞춤)"
CLAUDE_MODELS = {CLAUDE_AUTO: "", "Claude Fable (가장 똑똑함)": "fable", "Claude Opus (꼼꼼함)": "opus",
                 "Claude Sonnet (일반 작업)": "sonnet", "Claude Haiku (가장 빠름)": "haiku"}
CLAUDE_NEAR = {"fable": ("opus", "sonnet", "haiku"), "opus": ("fable", "sonnet", "haiku"),
               "sonnet": ("opus", "fable", "haiku"), "haiku": ("sonnet", "opus", "fable")}


def usable_model(settings, provider, want):
    """로그인한 계정으로 확인된 모델 목록에 맞춰 모델을 고른다. 목록을 아직 모르면 그대로 둔다."""
    known = ((settings.get("models") or {}).get(provider) or {}).get("list")
    if not known or not want or want in known:
        return want
    if provider == "Claude":
        return next((m for m in CLAUDE_NEAR.get(want, ()) if m in known), known[0])
    return want     # ChatGPT는 교사가 고른 모델을 그대로 쓴다(몰래 낮은 모델로 바꾸지 않는다)


LAST_FAIL = {"text": ""}


def codex_catalog():
    """Codex가 이 계정용으로 받아 둔 모델 목록(있으면). {모델 id: 보이는 이름}. 파일 모양이 달라도 견디게 느슨하게 읽는다."""
    home = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex")
    out = {}

    def walk(node):
        if isinstance(node, dict):
            slug = node.get("slug") or node.get("model_slug")
            if isinstance(slug, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{2,60}", slug):
                hidden = str(node.get("visibility", "")).lower() in ("hide", "hidden", "none")
                if not hidden and slug not in out:
                    name = node.get("display_name") or node.get("title") or slug
                    out[slug] = str(name)[:40]
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    for name in ("models_cache.json", "models.json"):
        try:
            walk(json.loads((home / name).read_text(encoding="utf-8", errors="replace")))
        except (OSError, ValueError):
            pass
    return out


def learn_gpt_names(table):
    """계정 목록에서 알게 된 모델을 고를 수 있게 표에 더한다."""
    for slug, name in (table or {}).items():
        if slug and slug not in GPT_MODELS.values():
            label = name if name and name not in GPT_MODELS else slug
            GPT_MODELS[label] = slug


def probe_models(provider, limit=150, why=None):
    """후보 모델마다 아주 짧은 질문을 보내 이 계정으로 쓸 수 있는지 알아본다. 쓸 수 있는 모델 id 목록.

    한 번에 하나씩 묻고(여러 개를 동시에 물으면 계정 제한에 걸려 되는 모델도 실패할 수 있다), 실패하면 한 번 더 해 본다.
    why(dict)를 주면 안 된 모델의 이유(도구가 남긴 말)를 담는다."""
    func = ask_claude if provider == "Claude" else ask_codex
    if provider == "ChatGPT":
        learn_gpt_names(codex_catalog())
    names = [m for m in (CLAUDE_MODELS if provider == "Claude" else GPT_MODELS).values() if m]
    ok, tried = [], set()
    while True:
        todo = [m for m in names if m not in tried][:12 - len(tried)]
        if not todo:
            break
        tried.update(todo)
        _probe_some(func, todo, ok, why, limit)
        if provider != "ChatGPT":
            break
        learn_gpt_names(codex_catalog())       # 첫 실행 뒤에야 계정 목록 파일이 생길 수 있다
        names = [m for m in GPT_MODELS.values() if m]
    return ok


def _probe_some(func, names, ok, why, limit):
    for model in names:
        reason = ""
        for attempt in range(2):
            LAST_FAIL["text"] = ""
            try:
                if (func("한 글자로만 답한다.", "1", [], model, "low", None, None, limit, limit) or "").strip():
                    ok.append(model)
                    reason = ""
                    break
                reason = "응답이 비어 있음"
            except Exception as exc:
                reason = (LAST_FAIL["text"] or str(exc))[-400:]
            time.sleep(2)
        if reason and why is not None:
            why[model] = reason


def gpt_label(model_id):
    for label, value in GPT_MODELS.items():
        if value == model_id:
            return label
    return model_id or GPT_AUTO


EFFORT_KO = {"minimal": "아주 낮음", "low": "낮음", "medium": "보통", "high": "높음", "xhigh": "아주 높음", "max": "최대"}


def gemini_wants_pro(model, stage, speed):
    """Gemini 자동 선택에서 Pro를 쓸지. 수업 제작 단계에서 '균형' 이상일 때만 Pro."""
    return model == "opus" or (model == "sonnet" and stage == "build" and speed != "빠르게 (권장)")


def speed_text(provider, speed, settings, gemini_model="", gpt_model=""):
    """설정 창에 보여 줄, 선택한 AI에서 실제로 쓰이는 모델 설명."""
    chosen = dict(settings, speed=speed)
    rows = []
    for title, stage in (("활동안", "plan"), ("수업 제작", "build")):
        model, effort = stage_model(chosen, stage)
        if provider == "ChatGPT":
            name = gpt_label(gpt_model).split(" (")[0] if gpt_model else "ChatGPT 기본 모델"
        elif provider == "Gemini":
            name = gemini_model or ("Gemini Pro" if gemini_wants_pro(model, stage, speed) else "Gemini Flash")
        else:
            name = "Claude " + usable_model(settings, "Claude", settings.get("claude_model") or model).capitalize()
        rows.append("%s: %s · 생각 깊이 %s" % (title, name, EFFORT_KO.get(effort, effort)))
    if provider == "ChatGPT":
        rows.append("ChatGPT는 아래에서 고른 모델을 두 단계에 똑같이 쓰고, 빠르기는 생각 깊이로 조절합니다.")
    return "\n".join(rows)


# ---------------------------------------------------------------- 수업 자료 읽기

def run_quiet(args, **kwargs):
    kwargs.setdefault("capture_output", True)
    kwargs.setdefault("encoding", "utf-8")
    kwargs.setdefault("errors", "replace")
    kwargs.setdefault("creationflags", NO_WINDOW)
    return subprocess.run(args, **kwargs)


def _xml_text(data):
    try:
        tree = ElementTree.fromstring(data)
    except ElementTree.ParseError:
        return ""
    lines, cur = [], []
    for node in tree.iter():
        tag = node.tag.rsplit("}", 1)[-1]
        if tag == "t" and node.text:
            cur.append(node.text)
        elif tag in ("p", "br") and cur:
            lines.append("".join(cur))
            cur = []
    if cur:
        lines.append("".join(cur))
    return "\n".join(x.strip() for x in lines if x.strip())


SOURCE_NOTES = []      # 자료를 읽으며 자동으로 줄이거나 뺀 내용(교사에게 알림)


def _compact(data, suffix):
    """큰 그림은 받을 때 바로 줄인다(긴 쪽 2200px, 약 1.5MB 이하). 못 읽는 그림은 그대로 둔다."""
    if Image is None or suffix == ".gif":
        return data, suffix
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        return data, suffix
    if max(im.size) <= 2200 and len(data) <= 1_500_000:
        return data, suffix
    if max(im.size) > 2200:
        im.thumbnail((2200, 2200))
    out = io.BytesIO()
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im.save(out, "PNG", optimize=True)
        if out.tell() <= 3_000_000:
            return out.getvalue(), ".png"
        white = Image.new("RGB", im.size, "white")
        rgba = im.convert("RGBA")
        white.paste(rgba, mask=rgba.split()[-1])
        im, out = white, io.BytesIO()
    im.convert("RGB").save(out, "JPEG", quality=85, optimize=True)
    return out.getvalue(), ".jpg"


def _pick_media(z, names, room):
    """문서 안 그림 가운데 쓸 것만 고른다: 아이콘처럼 아주 작은 것과 똑같은 그림은 빼고, 자리가 모자라면 큰 그림부터."""
    seen, cand, small = set(), [], 0
    for n in names:
        info = z.getinfo(n)
        key = (info.CRC, info.file_size)
        if key in seen:
            continue
        seen.add(key)
        area = info.file_size
        if Image is not None:
            try:
                with z.open(n) as f:
                    w, h = Image.open(f).size
                if min(w, h) < 120:
                    small += 1
                    continue
                area = w * h
            except Exception:
                pass
        elif info.file_size < 4000:
            small += 1
            continue
        cand.append((area, n))
    dropped = max(0, len(cand) - room)
    if dropped:
        cand = sorted(cand, reverse=True)[:room]
    return {n for _, n in cand}, dropped


PPT_PS1 = r"""
param([string]$InputFile,[string]$OutDir)
$ErrorActionPreference='Stop'
$app=New-Object -ComObject PowerPoint.Application
$before=$app.Presentations.Count
$pres=$null
try {
    $pres=$app.Presentations.Open($InputFile,-1,0,0)
    $w=2000; $h=[int](2000*$pres.PageSetup.SlideHeight/$pres.PageSetup.SlideWidth)
    $i=0
    foreach($slide in $pres.Slides){ $i++; $slide.Export((Join-Path $OutDir ('slide{0:d3}.png' -f $i)),'PNG',$w,$h) }
} finally {
    if($pres){ $pres.Close() }
    if($before -eq 0){ $app.Quit() }
}
"""


def render_slides(file, tmp):
    """PPT 슬라이드를 한 장씩 그림으로 만든다(Windows에 PowerPoint가 있을 때). 못 하면 빈 목록."""
    try:
        if sys.platform == "win32":
            script = Path(tmp) / "pptslides.ps1"
            script.write_text(PPT_PS1, encoding="utf-8-sig")
            run_quiet(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                       str(script), str(Path(file).resolve()), str(tmp)], timeout=150)
        elif shutil.which("soffice") and shutil.which("pdftoppm"):
            run_quiet(["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(tmp), str(file)], timeout=150)
            pdf = Path(tmp) / (Path(file).stem + ".pdf")
            if pdf.exists():
                run_quiet(["pdftoppm", "-scale-to", "2000", "-png", str(pdf), str(Path(tmp) / "slide")], timeout=150)
    except Exception:
        return []
    return sorted(Path(tmp).glob("slide*.png"), key=lambda p: [int(x) for x in re.findall(r"\d+", p.stem)])


def _slide_order(z, names):
    """화면에 보이는 순서대로 슬라이드 파일 이름을 돌려준다."""
    numeric = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: [int(x) for x in re.findall(r"\d+", n)])
    try:
        rels = {r.get("Id"): r.get("Target", "") for r in ElementTree.fromstring(z.read("ppt/_rels/presentation.xml.rels"))}
        out = []
        for node in ElementTree.fromstring(z.read("ppt/presentation.xml")).iter():
            if node.tag.rsplit("}", 1)[-1] == "sldId":
                rid = next((v for k, v in node.attrib.items() if k.rsplit("}", 1)[-1] == "id" and k.startswith("{")), None)
                name = "ppt/" + rels.get(rid, "").lstrip("/").replace("ppt/", "", 1)
                if name in names:
                    out.append(name)
        return out if len(out) == len(numeric) else numeric
    except Exception:
        return numeric


def read_sources(files, folder):
    """파일들을 읽어 (본문 메모, 그림 목록)을 돌려준다. 그림: [{"n":번호,"label":설명,"path":Path}]"""
    now = [None]
    name = lambda: now[0].name if now[0] else "자료"
    try:
        return _read_sources(files, folder, now)
    except zipfile.BadZipFile:
        raise ValueError("%s: 파일이 손상되었거나 암호가 걸려 있어 열 수 없습니다. 프로그램에서 다시 저장한 뒤 넣어 주세요." % name())
    except FileNotFoundError:
        raise ValueError("%s: 파일을 찾을 수 없습니다. 파일을 옮기거나 지웠다면 자료 목록에서 빼고 다시 넣어 주세요." % name())
    except PermissionError:
        raise ValueError("%s: 파일을 읽을 수 없습니다. 다른 프로그램에서 열려 있으면 닫고 다시 해 주세요." % name())
    except subprocess.TimeoutExpired:
        raise ValueError("%s: 파일을 그림으로 바꾸는 데 너무 오래 걸립니다. 이번 차시에 쓸 쪽만 따로 저장해 넣어 주세요." % name())


def _read_sources(files, folder, now):
    folder = Path(folder)
    notes, pictures = [], []

    SOURCE_NOTES.clear()

    def add(data, suffix, label, main=True):
        """그림을 일단 모두 받는다. 장수가 넘치면 끝에서 골라 쓴다(멈추지 않는다). main: 교사가 직접 넣은 그림·PDF 쪽."""
        data, suffix = _compact(data, suffix)
        suffix = {b"\xff\xd8": ".jpg", b"\x89P": ".png", b"GI": ".gif", b"BM": ".bmp"}.get(bytes(data[:2]), suffix)
        n = len(pictures) + 1
        path = folder / ("raw%04d%s" % (n, suffix))
        path.write_bytes(data)
        area = len(data)
        if Image is not None:
            try:
                with Image.open(io.BytesIO(data)) as im:
                    area = im.size[0] * im.size[1]
            except Exception:
                pass
        pictures.append({"n": n, "label": label, "path": path, "main": main, "area": area, "file": label.split(" ")[0]})
        return n

    def numkey(name):
        return [int(x) for x in re.findall(r"\d+", name)]

    for file in map(Path, files):
        now[0] = file
        ext = file.suffix.lower()
        notes.append("자료: " + file.name)
        if ext == ".txt":
            notes.append(student_file_text(file))
        elif ext == ".hwp":
            text, pics = _hwp_read(file)
            if text:
                notes.append(text)
            for _, data in pics:
                add(data, ".png", "%s 안의 그림" % file.name, False)
            SOURCE_NOTES.append("%s: 한글(HWP) 파일은 글과 안에 든 그림만 읽습니다. 쪽 모양 그대로 쓰려면 한글에서 PDF로 저장해 넣어 주세요." % file.name)
            if not text and not pics:
                raise ValueError("%s: 읽을 수 있는 내용이 없습니다. 한글에서 PDF로 저장해 넣어 주세요." % file.name)
        elif ext == ".pdf":
            with tempfile.TemporaryDirectory() as tmp:
                if shutil.which("pdftoppm"):
                    result = run_quiet(["pdftoppm", "-scale-to", "2000", "-png", str(file), str(Path(tmp) / "page")], timeout=180)
                else:
                    result = run_quiet(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                                        str(resource("pdfpages.ps1")), str(file), tmp], timeout=180)
                pages = sorted(Path(tmp).glob("*.png"), key=lambda p: numkey(p.stem))
                if result.returncode or not pages:
                    if "Maximum 80 pages" in (result.stdout or "") + (result.stderr or ""):
                        raise ValueError("%s: PDF가 80쪽을 넘습니다. 이번 차시에 쓸 쪽만 따로 저장해 넣어 주세요." % file.name)
                    raise ValueError("PDF를 열 수 없습니다: " + file.name)
                for i, page in enumerate(pages, 1):
                    add(page.read_bytes(), ".png", "%s %d쪽" % (file.name, i))
        elif ext in (".pptx", ".docx", ".hwpx"):
            pattern = {".pptx": r"ppt/slides/slide\d+\.xml", ".docx": r"word/document\.xml", ".hwpx": r"Contents/section\d+\.xml"}[ext]
            with zipfile.ZipFile(file) as z:
                names = z.namelist()
                media = [n for n in names if re.search(r"/media/|bindata/", n, re.I) and n.lower().endswith(IMAGE_EXT)]
                keep, dropped = _pick_media(z, sorted(media, key=numkey), 400)
                media = [n for n in media if n in keep]
                done = {}
                parts = _slide_order(z, names) if ext == ".pptx" else sorted((n for n in names if re.fullmatch(pattern, n)), key=numkey)
                shots = []
                if ext == ".pptx":
                    with tempfile.TemporaryDirectory() as tmp:
                        shots = render_slides(file, tmp)
                        if len(shots) == len(parts) and shots:
                            shots = [add(p.read_bytes(), ".png", "%s 슬라이드 %d" % (file.name, i)) for i, p in enumerate(shots, 1)]
                            media = []
                        else:
                            shots = []
                            SOURCE_NOTES.append("%s: 슬라이드를 통째로 그림으로 바꾸지 못해(PowerPoint가 필요합니다) 슬라이드 안의 그림을 따로 꺼내 씁니다." % file.name)
                for num, name in enumerate(parts, 1):
                    text = _xml_text(z.read(name))
                    if ext == ".pptx" and shots:
                        notes.append("[슬라이드 %d]" % num)
                        notes.append("이 슬라이드 전체 모습: 그림 \u27e6%d\u27e7" % shots[num - 1])
                    elif ext == ".pptx":
                        notes.append("[슬라이드 %d]" % num)
                        rel = "ppt/slides/_rels/%s.rels" % name.rsplit("/", 1)[-1]
                        used = []
                        if rel in names:
                            for r in ElementTree.fromstring(z.read(rel)):
                                target = r.get("Target", "")
                                if r.get("Type", "").endswith("/image") and target.lower().endswith(IMAGE_EXT):
                                    full = "ppt/" + target.replace("../", "")
                                    if full in keep:
                                        if full not in done:
                                            done[full] = add(z.read(full), Path(full).suffix.lower(), "%s 슬라이드 %d" % (file.name, num), False)
                                        used.append(done[full])
                        if used:
                            notes.append("이 슬라이드의 그림: " + ", ".join("그림 \u27e6%d\u27e7" % n for n in used))
                    if text:
                        notes.append(text)
                for name in sorted(media, key=numkey):
                    if name not in done:
                        done[name] = add(z.read(name), Path(name).suffix.lower(), "%s 안의 그림" % file.name, False)
        elif ext in IMAGE_EXT:
            add(file.read_bytes(), ext, file.name)
        else:
            raise ValueError("지원하지 않는 파일입니다: " + file.name)
    # 장수·용량이 넘치면 멈추지 않고 골라 쓴다: 직접 넣은 그림과 PDF 쪽을 먼저, 문서 안 그림은 큰 것부터
    order = sorted(pictures, key=lambda p: (not p["main"], 0 if p["main"] else -p["area"], p["n"]))
    keep, size = [], 0
    for p in order:
        b = p["path"].stat().st_size
        if len(keep) < MAX_IMAGES and size + b <= MAX_BYTES:
            keep.append(p)
            size += b
    if len(keep) < len(pictures):
        SOURCE_NOTES.append("그림이 모두 %d장이라 %d장만 골라 씁니다(직접 넣은 그림과 PDF 쪽 먼저, 문서 안 그림은 큰 것부터). 빠진 그림이 필요하면 이번 차시 부분만 넣어 주세요."
                            % (len(pictures), len(keep)))
    keep.sort(key=lambda p: p["n"])
    renum = {}
    for new, p in enumerate(keep, 1):
        renum[p["n"]] = new
        target = folder / ("image%03d%s" % (new, p["path"].suffix))
        p["path"].rename(target)
        p["path"], p["n"] = target, new
    for p in pictures:
        if p not in keep:
            try:
                p["path"].unlink()
            except OSError:
                pass
    pictures = [{"n": p["n"], "label": p["label"], "path": p["path"]} for p in keep]

    def refs(line):
        if "\u27e6" not in line:
            return line
        nums = [renum[int(x)] for x in re.findall("\u27e6(\\d+)\u27e7", line) if int(x) in renum]
        return line.split(":")[0] + ": " + ", ".join("그림 %d" % n for n in nums) if nums else None
    notes = [x for x in map(refs, notes) if x is not None]
    text = "\n".join(notes)
    if len(text) > MAX_TEXT:
        SOURCE_NOTES.append("자료의 글이 너무 길어 앞부분 %d자만 씁니다. 이번 차시 부분만 넣으면 더 정확합니다." % MAX_TEXT)
        text = text[:MAX_TEXT]
    return text, pictures


SHRUNK = {}     # 줄여 둔 그림(같은 그림을 활동안·수업 제작·여러 차시에서 다시 줄이지 않게)
SHRUNK_ROOM = 120 * 1024 * 1024


def shrink(path, max_px, quality=82):
    """그림을 줄여 (바이트, MIME)으로 돌려준다. Pillow가 없으면 원본 그대로. 한 번 줄인 결과는 기억해 둔다."""
    path = Path(path)
    try:
        st = path.stat()
        key = (str(path), st.st_mtime_ns, st.st_size, max_px, quality)
    except OSError:
        key = None
    if key in SHRUNK:
        return SHRUNK[key]
    out = _shrink(path, max_px, quality)
    if key:
        if sum(len(v[0]) for v in SHRUNK.values()) + len(out[0]) > SHRUNK_ROOM:
            SHRUNK.clear()
        SHRUNK[key] = out
    return out


def _shrink(path, max_px, quality):
    raw = path.read_bytes()
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    if Image is None:
        return raw, mime
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
    except Exception:
        return raw, mime
    if max(im.size) <= max_px and mime in ("image/jpeg", "image/png") and len(raw) < 400_000:
        return raw, mime
    if max(im.size) > max_px:
        im.thumbnail((max_px, max_px))
    out = io.BytesIO()
    if im.mode in ("RGBA", "LA", "P") and "transparency" in im.info or im.mode in ("RGBA", "LA"):
        im.save(out, "PNG", optimize=True)
        return out.getvalue(), "image/png"
    im.convert("RGB").save(out, "JPEG", quality=quality, optimize=True)
    return out.getvalue(), "image/jpeg"


def images_for_ai(pictures):
    """보낼 그림을 입력 한도 안에 들어오도록 줄인다. [{"n","label","data","mime"}]"""
    for max_px in (1100, 900, 700, 520, 400):
        out, total = [], 0
        for p in pictures:
            data, mime = shrink(p["path"], max_px, 80)
            total += len(data) * 4 // 3
            out.append({"n": p["n"], "label": p["label"], "data": data, "mime": mime})
        if total <= SEND_BUDGET:
            return out
        if Image is None:
            break
    raise ValueError("그림 용량이 너무 큽니다. 이번 차시에 쓸 쪽만 남겨 주세요.")


# 최종 수업에서는 AI 분석용 작은 그림이 아니라 교과서에서 읽은 원본 해상도를 최대한 유지한다.
# 예외적으로 아주 작은 그림만 처리한다. 생성 AI나 웹에 추가로 사진을 보내지 않는다.
RESULT_IMAGE_LIMIT = 3_000_000
LOW_IMAGE_EDGE = 480
VERY_LOW_IMAGE_EDGE = 320

def image_size(path):
    if Image is None:
        return None
    try:
        with Image.open(path) as im:
            return im.size
    except (OSError, ValueError):
        return None

def exact_larger_source(path, candidates):
    """같은 자료에 고해상도 복제본이 있으면 엄격하게 픽셀을 대조한다.
    색·문구·크롭이 조금이라도 달라 확실하지 않으면 원본을 유지한다."""
    if Image is None:
        return path
    try:
        from PIL import ImageChops
        with Image.open(path) as im:
            # 투명 이미지·움직이는 GIF·합성 화면은 바꾸지 않는다.
            if im.mode not in ("RGB", "L") or getattr(im, "is_animated", False):
                return path
            small = im.convert("RGB")
            w, h = small.size
            if max(w, h) >= VERY_LOW_IMAGE_EDGE or min(w, h) < 32:
                return path
        ranked = []
        for other in candidates:
            if other == path:
                continue
            dim = image_size(other)
            if not dim:
                continue
            W, H = dim
            if max(W,H) >= max(w,h)*2 and abs(W*h-H*w)/max(W*h,H*w) < .004:
                ranked.append((W*H, other))
        for _, other in sorted(ranked, key=lambda item: -item[0])[:8]:
            try:
                with Image.open(other) as im:
                    if im.mode not in ("RGB", "L") or getattr(im, "is_animated", False):
                        continue
                    converted = im.convert("RGB")
                    # 원본 픽셀 완전 일치일 때만 복제본을 인정한다.
                    # LANCZOS/BICUBIC/BOX 중 동일 축소 결과가 하나라도 있는 경우만.
                    for method in (Image.Resampling.LANCZOS, Image.Resampling.BICUBIC, Image.Resampling.BOX):
                        if not ImageChops.difference(small, converted.resize((w,h),method)).getbbox():
                            return other
            except (OSError, ValueError):
                continue
    except (OSError, ValueError, ImportError, AttributeError):
        pass
    return path

def result_image_data(path):
    raw = Path(path).read_bytes()
    if Image is None:
        return shrink(path, 2200, 85)
    try:
        with Image.open(io.BytesIO(raw)) as im:
            w, h = im.size
            kind = (im.format or "").upper()
            mime = {"JPEG":"image/jpeg","PNG":"image/png","WEBP":"image/webp","GIF":"image/gif"}.get(kind)
            if max(w,h) < VERY_LOW_IMAGE_EDGE and min(w,h) >= 32 and kind in ("JPEG","PNG","WEBP") and im.mode == "RGB":
                # 무료 로컬 보간·약한 선명화. 없던 디테일을 만들어내는 AI 복원은 하지 않는다.
                try:
                    from PIL import ImageFilter
                    k = min(2.0, 640/max(w,h))
                    enlarged = im.resize((round(w*k),round(h*k)),Image.Resampling.LANCZOS)
                    enlarged = enlarged.filter(ImageFilter.UnsharpMask(radius=0.7,percent=55,threshold=3))
                    out = io.BytesIO()
                    enlarged.save(out,"PNG",optimize=True)
                    if out.tell() <= RESULT_IMAGE_LIMIT:
                        return out.getvalue(),"image/png"
                except (ImportError,AttributeError,OSError,ValueError):
                    pass
            if mime and max(w,h) <= 2200 and len(raw) <= RESULT_IMAGE_LIMIT:
                return raw,mime
    except (OSError, ValueError):
        pass
    return shrink(path, 2200, 85)

def data_uri(path):
    data, mime = result_image_data(path)
    return "data:%s;base64,%s" % (mime, base64.b64encode(data).decode("ascii"))


# ---------------------------------------------------------------- 학생 정보

def profile_db():
    db = sqlite3.connect(ROOT / "students.sqlite3")
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("CREATE TABLE IF NOT EXISTS profiles (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, observation TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS import_names (id INTEGER PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,name TEXT NOT NULL)")
    return db


def load_profiles():
    with profile_db() as db:
        rows = db.execute("SELECT p.id,p.kind,p.observation,COALESCE(n.name,'') FROM profiles p "
                          "LEFT JOIN import_names n ON n.id=p.id ORDER BY p.id").fetchall()
    return [{"id": r[0], "kind": r[1], "observation": r[2], "name": r[3]} for r in rows]


def write_profile(pid, kind, observation, name):
    with profile_db() as db:
        if pid is None:
            pid = db.execute("INSERT INTO profiles(kind,observation) VALUES(?,?)", (kind, observation)).lastrowid
        else:
            db.execute("UPDATE profiles SET kind=?,observation=? WHERE id=?", (kind, observation, pid))
        db.execute("DELETE FROM import_names WHERE id=?", (pid,))
        if name.strip():
            db.execute("INSERT INTO import_names(id,name) VALUES(?,?)", (pid, name.strip()))
    return pid


def delete_profile(pid):
    with profile_db() as db:
        db.execute("DELETE FROM profiles WHERE id=?", (pid,))


def mask_names(text, profiles):
    """등록된 학생 이름(성 포함·성 제외)을 '학생N'으로 바꾼다. AI로 실명이 나가지 않게 한다."""
    table = []
    for i, p in enumerate(profiles, 1):
        name = (p.get("name") or "").strip()
        if len(name) >= 2:
            table.append((name, "학생%d" % i))
            if len(name) >= 3:
                table.append((name[1:], "학생%d" % i))
    for name, alias in sorted(table, key=lambda t: -len(t[0])):
        text = text.replace(name, alias)
    return text


def unmask_names(text, profiles):
    """'학생N'을 교사 PC 화면에서만 실제 이름으로 되돌린다. AI나 수업 파일에는 쓰지 않는다."""
    for i in range(len(profiles), 0, -1):
        name = (profiles[i - 1].get("name") or "").strip()
        if name:
            text = re.sub(r"학생\s?%d(?!\d)" % i, name, text)
    return text


CONTACT = re.compile(r"[0-9]{6} ?- ?[0-9]{7}|(?<![0-9])0[0-9]{1,2}[-. ]?[0-9]{3,4}[-. ]?[0-9]{4}(?![0-9])|[\w.+-]+@[\w-]+\.[\w.]+")


def profiles_for_ai(profiles, raw=False):
    """AI에 보낼 학생 정보. 기본은 정해진 '수업 지원' 문장만, raw면 장애 특성·관찰 원문(이름·연락처는 가림)."""
    def clean(text):
        return CONTACT.sub("(가림)", mask_names(text, profiles))
    return [{"학생": "학생%d" % i, "특성": clean(p["kind"]), "관찰": clean(p["observation"])} if raw else
            {"학생": "학생%d" % i, "수업 지원": core.activity_mix.support_info(p["kind"], p["observation"])}
            for i, p in enumerate(profiles, 1) if p["kind"] or p["observation"]]


def students_preview(payload):
    """AI에 보낼 학생 정보를 교사가 읽기 쉽게 보여 준다. payload에 있는 내용을 빠짐없이 그대로 적는다."""
    blocks = []
    for p in payload:
        if "수업 지원" in p:
            blocks.append(p["학생"] + "\n" + "\n".join("  · " + s for s in p["수업 지원"]))
        else:
            blocks.append("%s\n  장애 특성: %s\n  관찰: %s" % (p["학생"], p["특성"] or "(없음)", (p["관찰"] or "(없음)").replace("\n", "\n        ")))
    return "\n\n".join(blocks) or "보낼 학생 정보가 없습니다."


def apply_import(items):
    """자료에서 읽은 학생들을 교사가 고른 대로만 저장한다. 하나라도 문제가 있으면 아무것도 저장하지 않는다.

    items: [{"name","kind","notes","choice"}], choice는 기존 학생의 id(정수) / "new" / "skip".
    자동으로 짝짓지 않는다. (저장한 학생 id 목록)을 돌려준다.
    """
    done = []
    with contextlib.closing(profile_db()) as db, db:
        for r in items:
            choice, name, kind = r.get("choice"), r["name"].strip(), r["kind"].strip()
            if choice == "skip":
                continue
            if choice == "new":
                pid = db.execute("INSERT INTO profiles(kind,observation) VALUES(?,?)", (kind, r["notes"])).lastrowid
                old_name = ""
            elif isinstance(choice, int):
                pid = choice
                row = db.execute("SELECT p.kind,p.observation,COALESCE(n.name,'') FROM profiles p LEFT JOIN import_names n ON n.id=p.id "
                                 "WHERE p.id=?", (pid,)).fetchone()
                if not row:
                    raise ValueError("고른 학생을 찾지 못했어요. 창을 닫고 다시 가져와 주세요.")
                old_name, notes = row[2].strip(), r["notes"]
                if name and old_name and name != old_name:      # 다른 이름은 등록된 이름이 아니라서 가려지지 않으므로 글에 남기지 않는다
                    notes = notes.replace(name, "학생")
                lines = row[1].splitlines()
                known = {re.sub(r"\s+", " ", x).strip() for x in lines}
                for x in notes.splitlines():
                    key = re.sub(r"\s+", " ", x).strip()
                    if key and key not in known:
                        known.add(key)
                        lines.append(x)
                db.execute("UPDATE profiles SET kind=?,observation=? WHERE id=?", (row[0] or kind, "\n".join(lines), pid))
            else:
                raise ValueError("‘어떻게 할까요’를 아직 고르지 않은 자료가 있어요.")
            if name and not old_name:
                db.execute("INSERT OR REPLACE INTO import_names(id,name) VALUES(?,?)", (pid, name))
            if pid not in done:
                done.append(pid)
    return done


# ---------------------------------------------------------------- 학생 자료에서 가져오기 (AI를 쓰지 않고 이 PC에서만 읽는다)

IMPORT_EXT = (".hwp", ".hwpx", ".docx", ".txt")
IMPORT_MAX = 2500
PRIVATE_LINE = re.compile(r"주민(?:등록)?번호|생년월일|주\s*소|연락처|전화|휴대폰|핸드폰|보호자|학부모|부모|[0-9]{2,3}-[0-9]{3,4}-[0-9]{4}|[0-9]{6}-[0-9]{7}")
ADMIN_LINE = re.compile(r"^(?:.{0,12})(?:결\s*재|승\s*인|서\s*명|\(인\)|교\s*장|교\s*감|부\s*장|담\s*임|위원(?:장)?|작성자|작성일|개별화교육지원팀)(?:.{0,14})$")
NAME_LINE = re.compile(r"(?:학생\s*명|성\s*명|이\s*름|학생)\s*[:：]?\s*([가-힣]{2,4})(?![가-힣])")
NOT_NAME = {"정보", "이름", "성명", "특성", "설정", "현황", "학년", "학생", "관찰", "평가", "지원", "교육", "목표", "수준", "실태"}


def _hwp_text(path):
    """옛 한글(.hwp) 파일의 본문 글자를 읽는다. 암호가 걸린 파일은 읽지 못한다."""
    return _hwp_read(path)[0]


def _hwp_read(path):
    """옛 한글(.hwp) 파일의 (본문 글자, [(그림 이름, 그림 데이터)])."""
    import struct
    import zlib
    data = Path(path).read_bytes()
    if data[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise ValueError("한글 파일이 아니에요.")
    size = 1 << struct.unpack_from("<H", data, 30)[0]
    mini_size = 1 << struct.unpack_from("<H", data, 32)[0]
    dir_start, _, cutoff, minifat_start, _, difat_start, _ = struct.unpack_from("<IIIIIII", data, 48)

    def sector(n):
        return data[512 + n * size: 512 + (n + 1) * size]

    difat = [x for x in struct.unpack_from("<109I", data, 76) if x < 0xFFFFFFFA]
    nxt, guard = difat_start, 0
    while nxt < 0xFFFFFFFA and guard < 10000:
        block = struct.unpack("<%dI" % (size // 4), sector(nxt))
        difat += [x for x in block[:-1] if x < 0xFFFFFFFA]
        nxt, guard = block[-1], guard + 1
    fat = []
    for n in difat:
        block = sector(n)
        fat += struct.unpack("<%dI" % (len(block) // 4), block)

    def chain(start, table, read, limit=None):
        out, n, seen = [], start, 0
        while n < 0xFFFFFFFA and n < len(table) and seen <= len(table):
            out.append(read(n))
            n, seen = table[n], seen + 1
        raw = b"".join(out)
        return raw if limit is None else raw[:limit]

    directory = chain(dir_start, fat, sector)
    entries = []
    for i in range(0, len(directory) - 127, 128):
        e = directory[i:i + 128]
        length = struct.unpack_from("<H", e, 64)[0]
        if e[66] in (1, 2, 5) and 2 <= length <= 64:
            entries.append((e[:length - 2].decode("utf-16-le", "replace"), e[66], struct.unpack_from("<I", e, 116)[0],
                            struct.unpack_from("<Q", e, 120)[0]))
    root = next((e for e in entries if e[1] == 5), None)
    mini = chain(root[2], fat, sector, root[3]) if root else b""
    raw_minifat = chain(minifat_start, fat, sector)
    minifat = struct.unpack("<%dI" % (len(raw_minifat) // 4), raw_minifat)

    def stream(entry):
        if entry[3] < cutoff:
            return chain(entry[2], minifat, lambda n: mini[n * mini_size:(n + 1) * mini_size], entry[3])
        return chain(entry[2], fat, sector, entry[3])

    header = next((e for e in entries if e[0] == "FileHeader"), None)
    flags = struct.unpack_from("<I", stream(header), 36)[0] if header else 1
    if flags & 2:
        raise ValueError("암호가 걸린 한글 파일은 읽을 수 없어요.")
    sections = sorted((e for e in entries if e[1] == 2 and re.fullmatch(r"Section\d+", e[0])), key=lambda e: int(e[0][7:]))
    lines, done = [], set()
    for entry in sections:
        if entry[0] in done:      # 배포용 문서의 ViewText와 이름이 겹칠 때 한 번만
            continue
        done.add(entry[0])
        body = stream(entry)
        if flags & 1:
            try:
                body = zlib.decompress(body, -15)
            except zlib.error:
                continue
        pos = 0
        while pos + 4 <= len(body):
            head = struct.unpack_from("<I", body, pos)[0]
            pos += 4
            tag, length = head & 0x3FF, head >> 20
            if length == 0xFFF:
                length = struct.unpack_from("<I", body, pos)[0]
                pos += 4
            if tag == 67:
                chars = struct.unpack_from("<%dH" % (length // 2), body, pos)
                out, i = [], 0
                while i < len(chars):
                    c = chars[i]
                    if c >= 32:
                        out.append(chr(c))
                    elif c == 9:
                        out.append(" ")
                        i += 7
                    elif c in (10, 13):
                        out.append("\n")
                    elif c in (1, 2, 3, 4, 5, 6, 7, 8, 11, 12, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23):
                        i += 7
                    i += 1
                lines.append("".join(out).encode("utf-16", "surrogatepass").decode("utf-16", "replace"))
            pos += length
    pics = []
    for entry in entries:
        if entry[1] == 2 and re.fullmatch(r"BIN[0-9A-Fa-f]{4}\.\w+", entry[0]) and entry[0].lower().endswith(IMAGE_EXT):
            raw = stream(entry)
            try:
                raw = zlib.decompress(raw, -15)
            except zlib.error:
                pass
            pics.append((entry[0], raw))
    return "\n".join(x.strip() for x in "\n".join(lines).split("\n") if x.strip()), pics


def student_file_text(path):
    """학생 자료(개별화교육계획·평가자료 등) 파일의 글자를 읽는다."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".txt":
        raw = path.read_bytes()
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return raw.decode("cp949", "replace")
    if ext == ".hwp":
        return _hwp_text(path)
    if ext in (".hwpx", ".docx"):
        pattern = r"Contents/section\d+\.xml" if ext == ".hwpx" else r"word/document\.xml"
        with zipfile.ZipFile(path) as z:
            names = sorted((n for n in z.namelist() if re.fullmatch(pattern, n)), key=lambda n: [int(x) for x in re.findall(r"\d+", n)])
            return "\n".join(_xml_text(z.read(n)) for n in names)
    raise ValueError("한글(HWP·HWPX), 워드(DOCX), 글(TXT) 파일만 가져올 수 있어요.")


def clean_admin(text):
    """승인·결재·서명 줄처럼 수업에 쓰이지 않는 행정 문구를 뺀다. (남긴 글, 뺀 줄 목록)"""
    keep, cut = [], []
    for line in text.split("\n"):
        (cut if ADMIN_LINE.match(line.strip()) and len(line.strip()) <= 30 else keep).append(line)
    return "\n".join(keep), [c.strip() for c in cut if c.strip()]


def student_from_text(text, fallback_name=""):
    """자료 글에서 학생 한 명의 (이름, 장애 특성, 관찰 글, 줄였는지)를 뽑는다. 개인 연락처·보호자 줄은 넣지 않는다."""
    name = ""
    for m in NAME_LINE.finditer(text):
        if m.group(1) not in NOT_NAME:
            name = m.group(1)
            break
    if not name:
        m = re.search(r"[가-힣]{2,4}", fallback_name)
        name = m.group(0) if m and m.group(0) not in NOT_NAME and len(fallback_name) <= 12 else ""
    squeezed = re.sub(r"\s+", "", text)
    kind = next((k for k in KINDS if k.replace(" ", "") in squeezed), "")
    if not kind:
        kind = next((k for k, words in (("자폐성 장애", ("자폐",)), ("지적장애", ("지적",)), ("지체장애", ("지체", "뇌병변")),
                                        ("청각장애", ("청각",)), ("시각장애", ("시각장애",)), ("발달장애", ("발달지체", "발달장애")))
                     if any(w in squeezed for w in words)), "")
    lines, seen = [], set()
    for line in text.split("\n"):
        line = re.sub(r"[ \t]+", " ", line).strip()
        if len(line) < 2 or line in seen or PRIVATE_LINE.search(line):
            continue
        seen.add(line)
        lines.append(line)
    body = "\n".join(lines)
    cut = len(body) > IMPORT_MAX
    if cut:
        body = body[:IMPORT_MAX].rsplit("\n", 1)[0]
    return name, kind, body, cut


def lesson_preferences(activities, supports, custom_activity, custom_support):
    lines = []
    acts = activities or [AUTO_ACTIVITY]
    sups = supports or [AUTO_SUPPORT]
    lines.append("수업에 넣고 싶은 활동: " + " / ".join("%s · %s" % (k, PRESETS[k]) for k in acts if k in PRESETS))
    if custom_activity:
        lines.append("교사가 직접 적은 활동: " + custom_activity)
    lines.append("학생에게 맞는 조작·안내: " + " / ".join("%s · %s" % (k, SUPPORTS[k]) for k in sups if k in SUPPORTS))
    if custom_support:
        lines.append("교사가 직접 적은 조작·안내: " + custom_support)
    lines.append("선택한 내용을 활동안과 최종 수업에 반영한다. 활동 수가 많으면 한 장면 안에 자연스럽게 결합한다. "
                 "자료나 목표상 적용하기 어려운 선택은 활동안에 이유와 대안을 적는다.")
    return "\n".join(lines)


# ---------------------------------------------------------------- AI 연결 도구

def find_claude():
    home = Path.home()
    local = Path(os.getenv("LOCALAPPDATA") or home / "AppData/Local")
    roaming = Path(os.getenv("APPDATA") or home / "AppData/Roaming")
    native = [home / ".local/bin/claude.exe", local / "Microsoft/WinGet/Links/claude.exe",
              Path(os.getenv("ProgramFiles") or "C:/Program Files") / "WinGet/Links/claude.exe"]
    for path in native:
        if path.is_file():
            return [str(path)]
    packages = local / "Microsoft/WinGet/Packages"
    if packages.is_dir():
        for path in packages.glob("Anthropic.ClaudeCode_*/**/claude.exe"):
            return [str(path)]
    package = roaming / "npm/node_modules/@anthropic-ai/claude-code"
    if (package / "bin/claude.exe").is_file():
        return [str(package / "bin/claude.exe")]
    node = shutil.which("node")
    if node and (package / "cli.js").is_file():
        return [node, str(package / "cli.js")]
    found = shutil.which("claude")
    if found:
        return ["cmd", "/c", found] if found.lower().endswith((".cmd", ".bat")) else [found]
    return None


def find_node():
    """(node 실행 파일, npm-cli.js) 위치. 수업공방이 내려받은 것을 먼저 찾는다."""
    for node in sorted((ROOT / "node").glob("*/node.exe"), reverse=True):
        return str(node), node.parent / "node_modules/npm/bin/npm-cli.js"
    found = shutil.which("node")
    if found:
        return found, Path(found).parent / "node_modules/npm/bin/npm-cli.js"
    for base in (os.getenv("ProgramFiles"), os.getenv("LOCALAPPDATA") and os.path.join(os.getenv("LOCALAPPDATA"), "Programs")):
        node = Path(base or "x") / "nodejs/node.exe"
        if node.is_file():
            return str(node), node.parent / "node_modules/npm/bin/npm-cli.js"
    return None, None


def find_codex():
    script = ROOT / "codex/node_modules/@openai/codex/bin/codex.js"
    node = find_node()[0]
    if node and script.is_file():
        return [node, str(script)]
    found = shutil.which("codex")
    if found:
        return ["cmd", "/c", found] if found.lower().endswith((".cmd", ".bat")) else [found]
    return None


def install_node(log=lambda msg: None):
    """관리자 권한 없이 Node.js LTS(압축판)를 수업공방 폴더에 내려받는다. 안 되면 winget으로 설치한다."""
    import urllib.request
    try:
        log("Node.js를 내려받는 중… (ChatGPT 연결에 필요, 처음 한 번)")
        with urllib.request.urlopen("https://nodejs.org/dist/index.json", timeout=40) as r:
            version = next(v["version"] for v in json.load(r) if v.get("lts") and "win-x64-zip" in v.get("files", []))
        url = "https://nodejs.org/dist/%s/node-%s-win-x64.zip" % (version, version)
        target = ROOT / "node"
        target.mkdir(parents=True, exist_ok=True)
        archive = target / "node.zip"
        with urllib.request.urlopen(url, timeout=120) as r, open(archive, "wb") as f:
            shutil.copyfileobj(r, f)
        with zipfile.ZipFile(archive) as z:
            z.extractall(target)
        archive.unlink()
    except Exception:
        if shutil.which("winget"):
            log("Node.js를 Windows 패키지 관리자로 설치하는 중…")
            try:
                run_quiet(["winget", "install", "--id", "OpenJS.NodeJS.LTS", "--exact", "--source", "winget", "--accept-source-agreements",
                           "--accept-package-agreements", "--disable-interactivity"], timeout=900)
            except (OSError, subprocess.TimeoutExpired):
                pass
    if not find_node()[0]:
        raise RuntimeError("Node.js를 설치하지 못했어요. 인터넷 연결과 학교 PC의 보안 설정을 확인하거나 https://nodejs.org/ 에서 LTS를 설치한 뒤 다시 눌러 주세요.")


def install_codex(log=lambda msg: None):
    node, npm = find_node()
    if not node:
        install_node(log)
        node, npm = find_node()
    if not Path(npm).is_file():
        raise RuntimeError("Node.js에 npm이 없어요. https://nodejs.org/ 에서 LTS를 다시 설치해 주세요.")
    log("ChatGPT 연결 도구(Codex)를 설치하는 중…")
    env = os.environ.copy()
    env["PATH"] = str(Path(node).parent) + os.pathsep + env.get("PATH", "")
    (ROOT / "codex").mkdir(parents=True, exist_ok=True)
    try:
        result = run_quiet([node, str(npm), "install", "--prefix", str(ROOT / "codex"), "@openai/codex"], env=env, timeout=900)
    except (OSError, subprocess.TimeoutExpired):
        result = None
    cli = find_codex()
    if result is None or not cli:
        raise RuntimeError("AI 연결 도구 설치 실패. 인터넷 연결과 학교 PC의 설치 권한을 확인해 주세요.")
    return cli


def codex_env():
    env = os.environ.copy()
    for key in ("OPENAI_API_KEY", "CODEX_API_KEY"):
        env.pop(key, None)
    node = find_node()[0]
    if node:
        env["PATH"] = str(Path(node).parent) + os.pathsep + env.get("PATH", "")
    return env


def codex_logged_in(cli):
    try:
        return run_quiet(cli + ["login", "status"], env=codex_env(), timeout=40).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def claude_env():
    env = os.environ.copy()
    for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK",
                "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY", "CLAUDE_CODE_EFFORT_LEVEL", "ANTHROPIC_MODEL"):
        env.pop(key, None)
    account = ROOT / "claude-account"
    account.mkdir(parents=True, exist_ok=True)
    env["CLAUDE_CONFIG_DIR"] = str(account)
    return env


def claude_logged_in(cli):
    try:
        result = run_quiet(cli + ["auth", "status"], env=claude_env(), timeout=40)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return bool(re.search(r'"loggedIn"\s*:\s*true', result.stdout or ""))


def claude_account(cli):
    """연결된 Claude 계정을 한 줄로(이메일·조직). 이 PC 화면에만 보여 준다."""
    try:
        data = json.loads(run_quiet(cli + ["auth", "status"], env=claude_env(), timeout=40).stdout or "{}")
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return ""
    if not isinstance(data, dict) or not data.get("loggedIn"):
        return ""
    who = " · ".join(str(data[k]) for k in ("email", "orgName") if data.get(k))[:60]
    plan = str(data.get("subscriptionType") or data.get("subscription_type") or data.get("plan") or "").lower()
    if "free" in plan:
        who += " · 무료 요금제"
    return who


def logout_account(name):
    """선택한 AI 계정에서 로그아웃한다. 아직 연결돼 있으면 False."""
    if name == "Claude":
        cli = find_claude()
        if cli:
            try:
                run_quiet(cli + ["auth", "logout"], env=claude_env(), timeout=60)
            except (OSError, subprocess.TimeoutExpired):
                pass
        for leftover in (".credentials.json",):     # 수업공방 전용 폴더라 지워도 다른 프로그램에 영향이 없다
            try:
                (ROOT / "claude-account" / leftover).unlink()
            except OSError:
                pass
        return not (cli and claude_logged_in(cli))
    if name == "ChatGPT":
        cli = find_codex()
        if not cli:
            return True
        try:
            run_quiet(cli + ["logout"], env=codex_env(), timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            pass
        return not codex_logged_in(cli)
    cli = find_agy()
    if not cli:
        return True
    for args in (["logout"], ["auth", "logout"]):
        try:
            run_quiet(list(cli) + args, env=agy_env(), timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return not gemini_models(cli)


def install_claude():
    args = ["winget", "install", "--id", "Anthropic.ClaudeCode", "--exact", "--source", "winget",
            "--accept-source-agreements", "--accept-package-agreements", "--disable-interactivity"]
    try:
        result = run_quiet(args, timeout=900)
    except (OSError, subprocess.TimeoutExpired):
        result = None
    if result is None or (result.returncode and not find_claude()):
        raise RuntimeError("Windows 패키지 설치에 실패했어요. 학교 PC의 설치 권한과 인터넷 연결을 확인하세요.")
    cli = find_claude()
    if not cli:
        raise RuntimeError("설치 후 실행 위치를 찾지 못했어요. 수업공방을 다시 열어 연결해 주세요.")
    return cli


GEMINI_ID = re.compile(r"(?i)\bgemini-[0-9]+(?:[.][0-9]+)*-[a-z0-9-]+")
GEMINI_LABEL = re.compile(r"Gemini [0-9]+(?:[.][0-9]+)* (?:Flash|Pro)(?: \((?:Low|Medium|High)\))?")


GEMINI_STEPS = ("검은 창이 열리면 아래 순서대로 합니다. 처음 한 번만 하면 됩니다.\n\n"
                "① ‘Select login method’가 나오면 1번 ‘Google OAuth’에 표시(>)가 있는 그대로 Enter를 누릅니다. (2번은 쓰지 않습니다.)\n"
                "② ‘Choose your color scheme’이 나오면 검은 창의 색만 고르는 것이니 아무거나 둔 채 Enter를 누릅니다. [Next]가 보이면 Enter를 한 번 더 누릅니다.\n"
                "③ 인터넷 브라우저가 열리면 Google 계정으로 로그인하고 ‘허용’을 누릅니다.\n"
                "④ 긴 코드가 나오면 그 아래 ‘Copy to clipboard’(복사) 단추를 누릅니다.\n"
                "⑤ 검은 창을 마우스로 한 번 누릅니다. ‘authorization code...’라고 흐리게 적힌 줄이 붙여 넣는 곳입니다.\n"
                "⑥ 그 창에서 마우스 오른쪽 단추를 한 번 누르거나 Ctrl+V를 눌러 코드를 붙여 넣고 Enter를 누릅니다.\n"
                "⑦ 로그인이 끝났다는 화면으로 바뀌면 검은 창을 닫습니다(오른쪽 위 ×). 그러면 수업공방이 연결을 확인합니다.\n\n"
                "화면이 나오는 순서는 조금 다를 수 있습니다. 나오지 않는 단계는 건너뛰면 됩니다.\n"
                "교육청(senedu) 계정은 Gemini 로그인이 막혀 있으니 개인 Google 계정으로 로그인하세요.")


def find_agy():
    home = Path.home()
    local = Path(os.getenv("LOCALAPPDATA") or home / "AppData/Local")
    for path in (local / "agy/bin/agy.exe", home / ".local/bin/agy.exe", local / "Programs/Antigravity CLI/agy.exe",
                 local / "Microsoft/WinGet/Links/agy.exe"):
        if path.is_file():
            return [str(path)]
    found = shutil.which("agy")
    if found:
        return ["cmd", "/c", found] if found.lower().endswith((".cmd", ".bat")) else [found]
    return None


def agy_env():
    env = os.environ.copy()
    for key in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTIGRAVITY_API_KEY", "GOOGLE_APPLICATION_CREDENTIALS", "GOOGLE_GENAI_USE_VERTEXAI"):
        env.pop(key, None)
    return env


def install_agy(log=lambda msg: None):
    """Google Antigravity CLI(agy)를 설치한다. winget이 안 되면 공식 설치 스크립트를 쓴다."""
    log("Gemini 연결 도구(Antigravity CLI)를 설치하는 중…")
    if shutil.which("winget"):
        try:
            run_quiet(["winget", "install", "--id", "Google.AntigravityCLI", "--exact", "--source", "winget", "--accept-source-agreements",
                       "--accept-package-agreements", "--disable-interactivity"], timeout=900)
        except (OSError, subprocess.TimeoutExpired):
            pass
    if not find_agy():
        try:
            run_quiet(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                       "irm https://antigravity.google/cli/install.ps1 | iex"], timeout=900)
        except (OSError, subprocess.TimeoutExpired):
            pass
    cli = find_agy()
    if not cli:
        raise RuntimeError("Google Antigravity CLI를 설치하지 못했어요. 아래 주소에서 설치한 뒤 다시 눌러 주세요.\n"
                           "https://antigravity.google/docs/install?tab=cli")
    return cli


def gemini_models(cli=None):
    """agy models 출력에서 Gemini 모델 이름을 읽는다. 로그인하지 않았으면 빈 목록."""
    cli = cli or find_agy()
    if not cli:
        return []
    try:
        result = run_quiet(cli + ["models"], env=agy_env(), timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return []
    plain = re.sub(r"\x1b\[[0-9;]*m", "", (result.stdout or "") + "\n" + (result.stderr or ""))
    found = GEMINI_ID.findall(plain) or GEMINI_LABEL.findall(plain)
    return list(dict.fromkeys(found))


def gemini_pick(models, want_pro):
    """모델 목록에서 단계에 맞는 것을 고른다. 빠른 단계는 Flash, 꼼꼼한 단계는 Pro."""
    key = "pro" if want_pro else "flash"
    for m in models:
        if key in m.lower():
            return m
    return models[0] if models else ""


def gemini_response(stdout):
    last = None
    for line in (stdout or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            if isinstance(obj.get("event"), dict):
                obj = obj["event"]
            if "status" in obj or "response" in obj:
                last = obj
    if last is None:
        try:
            last = json.loads(stdout)
        except ValueError:
            last = None
    if not isinstance(last, dict) or last.get("status") not in (None, "SUCCESS") or not str(last.get("response") or "").strip():
        raise RuntimeError("Gemini에서 완성된 응답을 받지 못했어요. 로그인, 사용 한도, 자료 접근 상태를 확인하세요."
                           + ("\n" + str(last.get("error"))[:300] if isinstance(last, dict) and last.get("error") else ""))
    return str(last["response"])


def ask_gemini(system, text, images, model, effort, progress=None, cancel=None, total_limit=900, idle_limit=300):
    """Gemini(Google Antigravity CLI). 지시문과 그림을 작업 폴더에 두고 읽게 한다. 응답은 끝난 뒤에 한꺼번에 받는다."""
    cli = find_agy()
    if not cli:
        raise RuntimeError("Gemini 연결 도구가 필요합니다. 오른쪽 위의 ‘계정 연결’을 누르면 설치할 수 있어요.")
    with tempfile.TemporaryDirectory() as tmp:
        lines = [system, "", text]
        if images:
            lines.append("\n아래 작업 폴더의 로컬 그림 파일을 이미지 열람 도구로 각각 열어 실제 장면을 확인한다. 파일명만으로 추측하지 않는다. "
                         "읽을 수 없는 자료가 핵심이면 오류로 알린다.")
            for im in images:
                name = "image%03d%s" % (im["n"], ".jpg" if im["mime"] == "image/jpeg" else ".png")
                (Path(tmp) / name).write_bytes(im["data"])
                lines.append("그림 %d = %s (파일 %s)" % (im["n"], im["label"], name))
        (Path(tmp) / "request.md").write_text("\n".join(lines), encoding="utf-8")
        ask = "작업 폴더의 request.md 파일을 끝까지 읽고 그 안의 지시를 그대로 수행한다. 파일을 만들거나 고치지 말고, 요청된 형식의 답만 출력한다."
        optional = [["--model", model] if model else [], ["--effort", effort] if effort else [], ["--mode", "plan"]]
        for _ in range(len(optional) + 1):
            cmd = cli + [x for part in optional for x in part] + ["--print-timeout", "%ds" % int(total_limit), "--output-format", "json", "-p", ask]
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=tmp, env=agy_env(),
                                    encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
            out, errs = queue.Queue(), queue.Queue()
            threading.Thread(target=_pump, args=(proc.stdout, out), daemon=True).start()
            threading.Thread(target=_pump, args=(proc.stderr, errs), daemon=True).start()
            got = []
            if progress:
                progress("start", "", 0)

            def on_line(line):
                got.append(line)
                if progress:
                    progress("think", "", 0)
            _watch(proc, out, cancel, total_limit + 30, total_limit + 30, on_line)
            stderr = ""
            while True:
                try:
                    item = errs.get(timeout=0.2)
                except queue.Empty:
                    break
                if item is None:
                    break
                stderr += item
            stdout = "".join(got)
            bad = re.search(r"(?i)(?:unknown|invalid|unrecognized)[^\n]{0,40}?(--[a-z-]+)", stderr + stdout)
            if bad and '"response"' not in stdout:
                before = sum(len(p) for p in optional)
                optional = [p for p in optional if not p or p[0] != bad.group(1)]
                if sum(len(p) for p in optional) < before:
                    continue
            return gemini_response(stdout)
    raise RuntimeError("Gemini 연결 도구를 확인해 주세요.")


def _pump(stream, sink):
    try:
        for line in stream:
            sink.put(line)
    except (OSError, ValueError):
        pass
    sink.put(None)


def _watch(proc, lines, cancel, total_limit, idle_limit, on_line):
    """출력 줄을 읽으며 취소·시간 초과를 살핀다. idle_limit은 아무 출력이 없는 시간 한도."""
    start = last = time.time()
    try:
        while True:
            try:
                line = lines.get(timeout=0.4)
            except queue.Empty:
                line = ""
            now = time.time()
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            if now - start > total_limit:
                raise TimeoutError("AI 응답이 %d분 안에 끝나지 않았어요. ‘설정’에서 대기 시간을 늘리거나 자료 쪽수를 줄여 주세요."
                                   % round(total_limit / 60))
            if now - last > idle_limit:
                raise TimeoutError("AI가 %d분 동안 아무 응답도 보내지 않았어요. 인터넷 연결과 계정 사용 한도를 확인해 주세요."
                                   % round(idle_limit / 60))
            if line is None:
                break
            if line:
                last = now
                on_line(line)
    except BaseException:
        try:
            proc.kill()
        except OSError:
            pass
        raise
    proc.wait(timeout=30)


def ask_claude(system, text, images, model, effort, progress=None, cancel=None, total_limit=900, idle_limit=300):
    """claude -p 를 스트리밍으로 호출해 응답 글을 돌려준다."""
    cli = find_claude()
    if not cli:
        raise RuntimeError("Claude 연결 도구가 필요합니다. 오른쪽 위의 ‘계정 연결’을 누르면 설치할 수 있어요.")
    content = [{"type": "text", "text": text}]
    for im in images or []:
        content.append({"type": "text", "text": "그림 %d = %s" % (im["n"], im["label"])})
        content.append({"type": "image", "source": {"type": "base64", "media_type": im["mime"],
                                                    "data": base64.b64encode(im["data"]).decode("ascii")}})
    payload = json.dumps({"type": "user", "message": {"role": "user", "content": content}}, ensure_ascii=False) + "\n"
    optional = [["--model", model] if model else [], ["--effort", effort] if effort else [],
                ["--disable-slash-commands"], ["--strict-mcp-config"], ["--include-partial-messages"]]
    with tempfile.TemporaryDirectory() as tmp:
        sysfile = Path(tmp) / "system.txt"
        sysfile.write_text(system, encoding="utf-8")
        for _ in range(len(optional) + 1):
            cmd = cli + ["-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--tools", "",
                         "--no-session-persistence", "--system-prompt-file", str(sysfile)] + [x for part in optional for x in part]
            state = {"parts": [], "whole": [], "result": None, "error": False, "chars": 0}
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=tmp, env=claude_env(),
                                    encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
            lines, errors = queue.Queue(), queue.Queue()
            threading.Thread(target=_pump, args=(proc.stdout, lines), daemon=True).start()
            threading.Thread(target=_pump, args=(proc.stderr, errors), daemon=True).start()

            def feed():
                try:
                    proc.stdin.write(payload)
                    proc.stdin.close()
                except (OSError, ValueError):
                    pass
            threading.Thread(target=feed, daemon=True).start()

            def on_line(line):
                try:
                    obj = json.loads(line)
                except ValueError:
                    return
                kind = obj.get("type")
                if kind == "stream_event":
                    delta = (obj.get("event") or {}).get("delta") or {}
                    if delta.get("type") == "text_delta":
                        state["parts"].append(delta.get("text", ""))
                        state["chars"] += len(delta.get("text", ""))
                        if progress:
                            progress("text", "".join(state["parts"][-60:]), state["chars"])
                    elif delta.get("type") == "thinking_delta" and progress:
                        progress("think", "", state["chars"])
                elif kind == "assistant":
                    for block in (obj.get("message") or {}).get("content") or []:
                        if block.get("type") == "text":
                            state["whole"].append(block.get("text", ""))
                elif kind == "system" and obj.get("subtype") == "api_retry" and progress:
                    progress("retry", str(obj.get("error") or ""), state["chars"])
                elif kind == "system" and obj.get("subtype") == "init" and progress:
                    progress("start", str(obj.get("model") or ""), 0)
                elif kind == "result":
                    state["result"] = obj.get("result")
                    state["error"] = bool(obj.get("is_error"))

            _watch(proc, lines, cancel, total_limit, idle_limit, on_line)
            stderr = ""
            while True:
                try:
                    item = errors.get(timeout=0.2)
                except queue.Empty:
                    break
                if item is None:
                    break
                stderr += item
            unknown = re.search(r"unknown option '?(--[\w-]+)", stderr)
            if unknown and state["result"] is None:
                # 설치된 Claude Code가 오래되어 모르는 옵션이면 그 옵션만 빼고 다시 시도한다
                before = sum(len(p) for p in optional)
                optional = [p for p in optional if not p or p[0] != unknown.group(1)]
                if sum(len(p) for p in optional) < before:
                    continue
            answer = state["result"] if isinstance(state["result"], str) and state["result"].strip() else \
                ("".join(state["parts"]) or "".join(state["whole"]))
            if state["error"] or not answer.strip():
                detail = (answer or stderr).strip().splitlines()[-1:] or [""]
                raise RuntimeError("Claude 생성 실패. 로그인 상태, 첨부 크기와 사용 한도를 확인해 주세요.\n" + detail[0][:300])
            return answer
    raise RuntimeError("Claude 연결 도구를 확인해 주세요.")


def ask_codex(system, text, images, model, effort, progress=None, cancel=None, total_limit=900, idle_limit=300):
    """ChatGPT(Codex CLI). 응답 전체가 끝난 뒤에 결과를 받는다."""
    cli = find_codex()
    if not cli:
        raise RuntimeError("ChatGPT 연결 도구가 필요합니다. 오른쪽 위의 ‘계정 연결’을 누르면 설치할 수 있어요.")
    with tempfile.TemporaryDirectory() as tmp:
        cmd = cli + ["exec", "--skip-git-repo-check", "--sandbox", "read-only", "-c", 'forced_login_method="chatgpt"']
        if model:
            cmd += ["-m", model]
        if effort:
            cmd += ["-c", 'model_reasoning_effort="%s"' % effort]
        labels = []
        for im in images or []:
            path = Path(tmp) / ("image%03d%s" % (im["n"], ".jpg" if im["mime"] == "image/jpeg" else ".png"))
            path.write_bytes(im["data"])
            cmd += ["-i", str(path)]
            labels.append("그림 %d = %s" % (im["n"], im["label"]))
        answer = Path(tmp) / "answer.txt"
        cmd += ["-o", str(answer), "-"]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=tmp, env=codex_env(),
                                encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
        lines = queue.Queue()
        threading.Thread(target=_pump, args=(proc.stdout, lines), daemon=True).start()
        prompt = system + "\n\n" + text + ("\n첨부 순서: " + ", ".join(labels) if labels else "")

        def feed():
            try:
                proc.stdin.write(prompt)
                proc.stdin.close()
            except (OSError, ValueError):
                pass
        threading.Thread(target=feed, daemon=True).start()
        seen = [0]
        tail = []

        def on_line(line):
            seen[0] += len(line)
            tail.append(line.strip())
            del tail[:-30]
            if progress:
                progress("think", "", seen[0])
        _watch(proc, lines, cancel, total_limit, max(idle_limit, total_limit), on_line)
        text_out = answer.read_text(encoding="utf-8", errors="replace") if answer.is_file() else ""
        if proc.returncode or not text_out.strip():
            said = " ".join(tail).lower()
            LAST_FAIL["text"] = " ".join(x for x in tail if x)[-400:]
            if model and ("model" in said and any(w in said for w in ("not supported", "not found", "does not exist", "unsupported", "not available", "invalid"))):
                raise RuntimeError("선택한 ChatGPT 모델(%s)을 이 계정에서 쓸 수 없어요. ‘설정’에서 모델을 ‘자동’이나 다른 모델로 바꿔 주세요." % model)
            raise RuntimeError("AI 생성 실패. 계정 사용 한도 또는 연결을 확인해 주세요."
                               + (" 선택한 모델(%s)을 이 계정에서 쓸 수 없는 경우에도 이렇게 됩니다. ‘설정’에서 ‘자동’으로 바꿔 보세요." % model if model else ""))
        return text_out


# ---------------------------------------------------------------- 수업 만들기

class Job:
    """한 차시를 만드는 데 필요한 것들을 묶는다. ask: (stage, text, images) -> 응답 글"""

    def __init__(self, ask, grade="", request="", profiles=None, preferences="", notes="", pictures=None, flags=None, log=None,
                 must="", worksheet=False, writing=True, subject="", video="", roster=None):
        self.roster = roster or []      # 이 수업을 만들 때의 학생 명단. 나중에 학생을 더하거나 지워도 학생N이 다른 학생으로 바뀌지 않게 한다
        self.writing, self.subject, self.video = writing, subject, video
        self.ask, self.grade, self.request = ask, grade, request
        self.must, self.worksheet = must, worksheet
        self.profiles, self.preferences, self.notes = profiles or [], preferences, notes
        self.pictures, self.flags = pictures or [], flags or {}
        self.unit = self.period = self.content = ""
        self.log = log or (lambda msg: None)
        self.report, self.times = [], {}

    def timed(self, key, stage, text, images):
        start = time.time()
        try:
            return self.ask(stage, text, images)
        finally:
            self.times[key] = self.times.get(key, 0) + time.time() - start

    def labels(self, pictures):
        return ["그림 %d(%s)" % (p["n"], p["label"]) for p in pictures]

    def plan(self, history=None):
        self.log("수업 활동안을 설계하는 중…")
        images = images_for_ai(self.pictures)
        text = core.plan_prompt(self.grade, self.request, self.profiles, history, self.preferences, self.notes, self.labels(self.pictures),
                                self.must, self.worksheet, self.writing, self.subject)
        last = None
        for attempt in range(2):
            raw = self.timed("활동안", "plan", text if attempt == 0 else text + "\n직전 응답은 형식이 맞지 않았다(%s). JSON 하나만 출력한다." % last,
                             images)
            try:
                plan = core.normalize_plan(core.parse_json_loose(raw))
            except ValueError as exc:
                last = str(exc)
                continue
            if plan.get("error"):
                raise RuntimeError("자료가 더 필요합니다: " + str(plan["error"]))
            return self.widen(plan, text, images)
        raise RuntimeError("AI가 보낸 활동안을 읽지 못했습니다(약속한 형식과 다르게 답했어요).\n"
                           "한 번 더 눌러 다시 만들어 주세요. 계속 그러면 ‘설정’에서 빠르기를 ‘균형’으로 올리거나 다른 AI로 바꿔 보세요.\n\n"
                           "(자세한 내용: %s)" % last)

    def auto_mode(self):
        """교사가 활동을 따로 고르거나 적지 않았는가(자동 추천)."""
        prefs = self.preferences or ""
        picked = prefs and ("수업에 넣고 싶은 활동: %s ·" % AUTO_ACTIVITY not in prefs or " / " in prefs.split("\n")[0]
                            or "교사가 직접 적은 활동" in prefs)
        return not (picked or self.must or self.worksheet)

    def widen(self, plan, text, images):
        """자동 추천인데 활동안이 단조롭거나 과목과 맞지 않으면 한 번만 다시 짜게 한다. 다시 짠 것이 더 나을 때만 바꾼다."""
        if not self.auto_mode():
            return plan
        source = "%s\n%s" % (self.request or "", self.notes or "")
        issues = core.activity_mix.variety_issues(plan, self.subject, source, self.writing)
        if not issues:
            return plan
        self.log("활동이 더 다양해지게 활동안을 한 번 다듬는 중…")
        try:
            raw = self.timed("활동안", "plan", text + "\n직전에 낸 활동안: " + json.dumps({"activities": plan["activities"]}, ensure_ascii=False)
                             + "\n이 활동안은 다음이 부족하다: " + "; ".join(issues) + ". 부족한 점을 고친 활동안을 같은 형식의 JSON 하나로 다시 출력한다.", images)
            again = core.normalize_plan(core.parse_json_loose(raw))
        except (ValueError, RuntimeError, TimeoutError):
            return plan
        if again.get("error") or len(core.activity_mix.variety_issues(again, self.subject, source, self.writing)) >= len(issues):
            return plan
        self.report.append("활동안을 더 다양하게 한 번 다듬음")
        return again

    def chosen(self, plan):
        """수업 제작 단계에 보낼 그림: 활동안이 고른 것만. 없으면 앞에서부터 몇 장."""
        numbers = {p["n"] for p in self.pictures}
        want = [n for n in plan.get("images") or [] if n in numbers][:BUILD_IMAGES]
        if not want:
            want = sorted(numbers)[:BUILD_IMAGES]
        return [p for p in self.pictures if p["n"] in want]

    def build(self, plan, feedback="", free=""):
        """(수업 JSON, 대표 활동 JS, CSS)를 돌려준다. 오류는 해당 부분만 다시 요청한다.

        free: 교사가 활동안을 지우고 적은 요청. 있으면 기본 수업 짜임 없이 그 요청대로만 만든다.
        """
        chosen = self.pictures[:BUILD_IMAGES] if free else self.chosen(plan)
        numbers = [p["n"] for p in chosen]
        if len(chosen) < len(self.pictures):
            self.report.append("그림 %d장 중 %s %d장만 AI에 보냄" % (len(self.pictures), "앞의" if free else "활동안에서 고른", len(chosen)))
        self.log("적으신 요청대로 수업을 만드는 중…" if free else "수업 내용을 만드는 중…")
        if free:
            raw = self.timed("수업 제작", "free", core.free_prompt(self.grade, free, self.profiles, self.notes, self.labels(chosen), feedback),
                             images_for_ai(chosen))
        else:
            raw = self.timed("수업 제작", "build", core.build_prompt(self.grade, self.request, self.profiles, self.preferences, self.notes,
                                                                 plan, feedback, self.labels(chosen), self.must, self.worksheet, self.writing, self.subject),
                             images_for_ai(chosen))
        parts = core.split_sections(raw)
        try:
            lesson = core.parse_json_loose(parts["LESSON_JSON"])
        except ValueError as exc:
            self.log("JSON 문법 오류만 다시 고치는 중…")
            self.report.append("JSON 문법 오류 → 그 부분만 다시 요청")
            fixed = self.timed("부분 보정", "fix", core.repair_json_prompt(parts["LESSON_JSON"], exc), None)
            try:
                lesson = core.parse_json_loose(fixed)
            except ValueError:
                raise RuntimeError("AI가 보낸 수업 내용이 중간에 끊겼거나 형식이 맞지 않아 읽지 못했습니다.\n"
                                   "한 번 더 눌러 다시 만들어 주세요. 계속 그러면 ‘설정’에서 빠르기를 ‘균형’으로 올리거나 자료를 한 차시 분량으로 줄여 보세요.")
        fixes, bad, missing = core.validate_lesson(lesson, numbers, free=bool(free))
        if bad or missing:
            self.log("형식이 맞지 않는 단계 %d개만 다시 만드는 중…" % (len(bad) + len(missing)))
            self.report.append("형식 오류 단계 %d개 → 그 단계만 다시 요청" % (len(bad) + len(missing)))
            try:
                patch = core.parse_json_loose(self.timed("부분 보정", "fix", core.repair_steps_prompt(lesson, bad, missing, numbers), None))
                core.apply_repair(lesson, patch)
            except (ValueError, RuntimeError) as exc:
                self.report.append("단계 보정 응답을 읽지 못함: %s" % exc)
            more, bad, missing = core.validate_lesson(lesson, numbers, free=bool(free))
            fixes += [f for f in more if f not in fixes]
            if bad:
                titles = [lesson["steps"][i].get("title") or "?" for i, _ in bad]
                core.drop_steps(lesson, [i for i, _ in bad])
                self.report.append("끝내 고치지 못한 단계 제외: " + ", ".join(titles))
        if len(lesson["steps"]) < (1 if free else 3):
            raise RuntimeError("AI가 만든 수업에서 쓸 수 있는 단계가 너무 적어 수업을 완성하지 못했습니다.\n"
                               "‘이 내용으로 수업 완성’을 한 번 더 눌러 주세요. 계속 그러면 ‘설정’에서 빠르기를 ‘균형’으로 올려 보세요.")
        self.report += fixes
        js, css = {}, parts["SIGNATURE_CSS"]
        codes = core.custom_codes(parts)
        for custom in [s for s in lesson["steps"] if s.get("engine") == "custom"]:
            n, name = custom["code"], custom.get("title") or "새 활동"
            body = codes.get(n, "")
            errors = core.check_js(body)
            if errors:
                self.log("‘%s’ 활동 코드만 다시 만드는 중…" % name)
                self.report.append("‘%s’ 코드 문제(%s) → 코드만 다시 요청" % (name, ", ".join(errors)))
                try:
                    body = core.clean_js_body(self.timed("부분 보정", "fix", core.repair_js_prompt(custom, errors, body), None))
                except RuntimeError:
                    body = ""
                if core.check_js(body):
                    body = ""
                    self.report.append("‘%s’ 코드를 쓰지 못해 교사와 함께 하는 활동으로 대체" % name)
            if body:
                js[n] = body
        lesson["steps"] = [s for s in lesson["steps"] if s.get("engine") != "video"]
        if free:
            lesson["free"] = True
        else:
            core.order_steps(lesson)
            if self.video and core.add_video(lesson, self.video):
                self.report.append("교사가 넣은 영상 주소를 도입 다음에 넣음(인터넷 필요)")
            note = core.ensure_source_image(lesson, numbers, plan.get("images") or [])
            if note:
                self.report.append(note)
        if self.flags.get("contrast"):
            lesson["contrast"] = True
        if self.flags.get("silent"):
            lesson["startSilent"] = True
        rule = core.grade_rule(self.grade)              # 학년에 맞는 화면 모양과 처음 수준(AI가 정하지 않는다)
        if rule["band"]:
            lesson["band"] = rule["band"]
        if self.flags.get("level") or rule["level"]:
            lesson["level"] = self.flags.get("level") or rule["level"]
        return lesson, js, css

    def html(self, lesson, js, css):
        used = core.prune_arts(lesson)
        paths = {p["n"]: p["path"] for p in self.pictures}
        images, quality_notes = {}, []
        for n in used:
            if n not in paths:
                continue
            path = paths[n]
            dim = image_size(path)
            # 아주 작은 사진에만 같은 자료 내 고해상도 후보를 검색한다. 총 추가 AI 호출 0.
            chosen = exact_larger_source(path, list(paths.values())) if dim and max(dim)<VERY_LOW_IMAGE_EDGE else path
            chosen_dim = image_size(chosen)
            if chosen != path:
                quality_notes.append("그림 %d번: 같은 원본 고해상도 복제본 활용" % n)
            if chosen_dim:
                # 원본뿐 아니라 단서 잘라 쓰기의 실제 픽셀도 확인한다.
                focus_sizes = [chosen_dim]
                for art in (lesson.get("arts") or {}).values():
                    if art.get("img") == n and isinstance(art.get("crop"), list) and len(art["crop"]) == 4:
                        crop = art["crop"]
                        focus_sizes.append((round(chosen_dim[0]*crop[2]), round(chosen_dim[1]*crop[3])))
                if any(max(w,h)<LOW_IMAGE_EDGE for w,h in focus_sizes):
                    quality_notes.append("그림 %d번: 원본/단서 픽셀이 작아 확대 시 흐릴 수 있음(고해상도 동일 원본으로 교체 권장)" % n)
            images[n] = data_uri(chosen)
        if quality_notes:
            # 교사용 제작 결과에만 표시하고 학생 화면에는 넣지 않는다.
            line = "사진 품질: " + " / ".join(quality_notes[:3]) + (" 외 %d건" % (len(quality_notes)-3) if len(quality_notes)>3 else "")
            if line not in self.report:
                self.report.insert(0,line)
                self.log(line)
        return core.build_html(resource("lesson_template.html").read_text(encoding="utf-8"), lesson, images, js, css)


class Task:
    """만들고 있는 수업 하나. 입력은 시작할 때 복사해 두므로, 만드는 동안 화면의 자료·주제·학생을 바꿔도 다른 수업과 섞이지 않는다.

    state: wait(줄 서서 기다림) · run(만드는 중) · plan(활동안 준비됨) · done(완성) · fail(만들지 못함) · stop(그만둠)
    kind: one(활동안을 확인하고 완성하는 수업 하나) · many(여러 차시를 이어서 만들기)
    """

    def __init__(self, no, title, kind="one"):
        self.no, self.title, self.kind = no, title, kind
        self.state, self.label, self.note, self.detail, self.usual, self.error = "wait", "", "", "", "", ""
        self.cancel = threading.Event()
        self.since = self.work = self.after = self.sig = None
        self.provider, self.opts, self.models = "", {}, {}
        self.job = self.plan = self.result = None
        self.shown, self.text, self.wishes, self.typed, self.ready_at, self.folder = "", None, set(), "", "", ""
        self.built = self.saved = self.stopping = self.limit = False


def limit_hit(message):
    """오류 글이 AI 계정의 사용량 한도 때문으로 보이는가. (늘 붙는 ‘한도를 확인해 주세요’ 안내 문장은 빼고 본다)"""
    text = re.sub(r"[^\n.]*한도[^\n.]*확인해 주세요\.?", " ", str(message or "")).lower()
    return bool(re.search(r"usage limit|rate.?limit|limit reached|limit exceeded|hit your [\w ]{0,20}limit|exceeded your|quota|\b429\b|"
                          r"too many requests|resource.?exhausted|한도에 도달|한도를 (넘|초과)|사용량.{0,6}초과", text))


def example_html():
    data = json.loads(resource("example_lesson.json").read_text(encoding="utf-8"))
    core.validate_lesson(data["lesson"], [])
    return core.build_html(resource("lesson_template.html").read_text(encoding="utf-8"), data["lesson"], {}, data["js"], data["css"])


def load_history():
    try:
        data = json.loads((ROOT / "recent-actions.json").read_text(encoding="utf8"))
        return data[-5:] if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save_history(plan):
    data = load_history() + [{"도입": plan.get("intro", ""), "대표 활동": plan.get("signature", "")}]
    try:
        (ROOT / "recent-actions.json").write_text(json.dumps(data[-5:], ensure_ascii=False), encoding="utf8")
    except OSError:
        pass


def log_timing(provider, speed, times, pictures, sent):
    line = "%s\t%s\t%s\t그림 %d→%d장\t%s\n" % (time.strftime("%Y-%m-%d %H:%M"), provider, speed, pictures, sent,
                                             "\t".join("%s %d초" % (k, round(v)) for k, v in times.items()))
    try:
        with open(ROOT / "timing.log", "a", encoding="utf-8") as f:
            f.write(line)
    except OSError:
        pass


PLAN_LABELS = (("꼭 반영할 내용", "must"), ("목표", "goal"), ("도입", "intro"), ("대표 활동", "signature"), ("정리", "review"),
               ("퀴즈", "quiz"), ("참여 지원", "supports"), ("자료", "sources"))
PLAN_EDIT_NOTE = ("교사가 활동안을 직접 고쳤다. 위 ‘교사가 확인한 활동안’이 교사가 고친 최종본이다. "
                  "전개 활동의 수·순서·내용, 목표·도입·정리·퀴즈를 그 활동안 그대로 만든다. 교사가 뺀 활동을 되살리지 않는다.")


def plan_from_text(text, plan):
    """교사가 화면에서 고친 활동안 글을 다시 활동안으로 바꾼다. 읽을 수 없으면 쉬운 말의 ValueError.

    글 모양은 core.plan_text가 만든 것: ‘목표: …’, ‘전개’ 아래 ‘1. (대상) 활동 [종류]’와 ‘↳ 맞춤 설명’, ‘정리: …’ 들.
    줄을 지우면 그 활동이 빠지고, 순서를 바꾸거나 새 줄을 적으면 그대로 반영된다.
    """
    labels = dict(PLAN_LABELS)
    engines = {v: k for k, v in core.ENGINE_NAMES.items()}
    old = {a.get("do", ""): a for a in plan.get("activities") or []}
    new = {k: "" for k in labels.values()}
    acts, where = [], None
    has_head = bool(re.search(r"(?m)^\s*전개\s*:?\s*$", text))
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if re.match(r"^전개\s*:?$", line):
            where = "acts"
            continue
        if line.startswith("수업에 쓸 그림"):
            where = None
            continue
        m = re.match(r"^([가-힣 ]{2,8}?)\s*[:：]\s*(.*)$", line)
        if m and m.group(1).strip() in labels:
            where = labels[m.group(1).strip()]
            new[where] = m.group(2).strip()
            continue
        m = re.match(r"^(\d{1,2})\s*[.)]\s*(.+)$", line)
        if m and (where == "acts" or not has_head):
            body, who, tag = m.group(2).strip(), "", ""
            t = re.search(r"\s*\[([^\[\]]+)\]\s*$", body)
            if t and t.group(1).strip() in engines:
                tag, body = engines[t.group(1).strip()], body[:t.start()].strip()
            w = re.match(r"^\(([^()]{1,60})\)\s*(.+)$", body)
            if w:
                who, body = w.group(1).strip(), w.group(2).strip()
            if body:
                base = old.get(body, {})
                acts.append({"engine": tag or base.get("engine", ""), "do": body, "for": who, "role": base.get("role", ""), "fit": ""})
                where = "acts"
            continue
        if line.startswith("↳") and where == "acts" and acts:
            acts[-1]["fit"] = line.lstrip("↳ ").strip()
        elif where == "acts" and acts:
            acts[-1]["do"] += " " + line
        elif where in new:
            new[where] = (new[where] + " " + line).strip()
    if len(acts) < 3:
        raise ValueError("전개 활동이 3개 이상 있어야 합니다. 활동은 ‘1. 활동 내용’처럼 번호로 시작하는 줄로 적어 주세요.")
    if len(acts) > core.MAX_ACTS:
        raise ValueError("전개 활동은 %d개까지 넣을 수 있습니다. 지금 %d개예요. 몇 개를 지워 주세요." % (core.MAX_ACTS, len(acts)))
    if not new["goal"]:
        raise ValueError("‘목표: …’ 줄이 필요합니다.")
    out = dict(plan)
    out.update(new)
    out["activities"] = acts
    return out


def archive_dir():
    return ROOT / "lessons"


def archive_add(html, guide, name, keep=15):
    """만든 수업을 보관함에 넣는다(최근 keep개). 저장 창을 닫았거나 파일을 잃어버려도 다시 꺼낼 수 있게."""
    try:
        folder = archive_dir()
        folder.mkdir(parents=True, exist_ok=True)
        stem = time.strftime("%Y%m%d-%H%M%S") + "_" + (re.sub(r'[\\/:*?"<>|\r\n]+', " ", name or "수업").strip()[:80] or "수업")
        n, base = 2, stem
        while (folder / (stem + ".html")).exists():
            stem, n = "%s (%d)" % (base, n), n + 1
        (folder / (stem + ".html")).write_text(html, encoding="utf-8")
        if guide:
            (folder / (stem + ".txt")).write_text(guide, encoding="utf-8")
        for old in sorted(folder.glob("*.html"), reverse=True)[keep:]:
            old.unlink(missing_ok=True)
            old.with_suffix(".txt").unlink(missing_ok=True)
    except OSError:
        pass


def archive_list():
    """[(보여 줄 글, 수업 이름, html 경로)] 최신이 위."""
    out = []
    try:
        for f in sorted(archive_dir().glob("*.html"), reverse=True):
            m = re.match(r"^(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)\d\d_(.*)$", f.stem)
            if m:
                out.append(("%s월 %s일 %s:%s  ·  %s" % (m.group(2).lstrip("0"), m.group(3).lstrip("0"), m.group(4), m.group(5), m.group(6)),
                            m.group(6), f))
    except OSError:
        pass
    return out


def restart_app():
    """수업공방을 새로 띄운다(받아 둔 새 버전을 바로 쓰려고). 띄웠으면 True."""
    bundled = os.getenv("LESSONSTUDIO_BUNDLED") or ""
    run = Path(bundled) / "run.pyw"
    if not bundled or not run.is_file():
        return False
    try:
        subprocess.Popen([sys.executable, "-s", str(run)], cwd=str(run.parent.parent), close_fds=True)
        return True
    except OSError:
        return False


def open_folder(path):
    try:
        os.startfile(str(path))
    except (AttributeError, OSError):
        webbrowser.open(Path(path).as_uri())


def usual_time(provider, speed, key):
    """이 AI·빠르기로 지난 몇 번 이 단계(활동안/수업 제작)에 걸린 시간의 평균(초). 기록이 없으면 0."""
    found = []
    try:
        for row in (ROOT / "timing.log").read_text(encoding="utf-8").splitlines()[-40:]:
            cells = row.split("\t")
            if len(cells) > 4 and cells[1] == provider and cells[2] == speed:
                for c in cells[4:]:
                    m = re.match(r"^(.+) (\d+)초$", c)
                    if m and m.group(1) == key:
                        found.append(int(m.group(2)))
    except OSError:
        pass
    found = found[-3:]
    return sum(found) / len(found) if found else 0


def clock(seconds):
    seconds = int(seconds)
    return "%d분 %02d초" % divmod(seconds, 60) if seconds >= 60 else "%d초" % seconds


# ---------------------------------------------------------------- 화면

def enable_drop(widget, callback):
    """Windows에서 파일 끌어다 놓기를 받는다. 실패하면 조용히 False."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32, shell32 = ctypes.windll.user32, ctypes.windll.shell32
        proc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        set_long = getattr(user32, "SetWindowLongPtrW", None) or user32.SetWindowLongW
        set_long.restype = ctypes.c_void_p
        set_long.argtypes = [wintypes.HWND, ctypes.c_int, proc_type]
        user32.CallWindowProcW.restype = ctypes.c_ssize_t
        user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        shell32.DragQueryFileW.restype = wintypes.UINT
        shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_wchar_p, wintypes.UINT]
        shell32.DragFinish.argtypes = [ctypes.c_void_p]
        shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
        hwnd = widget.winfo_id()
        old = [None]

        def proc(h, msg, wp, lp):
            if msg == 0x233:  # WM_DROPFILES
                files = []
                try:
                    count = shell32.DragQueryFileW(wp, 0xFFFFFFFF, None, 0)
                    for i in range(count):
                        size = shell32.DragQueryFileW(wp, i, None, 0) + 1
                        buf = ctypes.create_unicode_buffer(size)
                        shell32.DragQueryFileW(wp, i, buf, size)
                        files.append(buf.value)
                    shell32.DragFinish(wp)
                    widget.after(10, callback, files)
                except Exception:
                    pass
                return 0
            return user32.CallWindowProcW(old[0], h, msg, wp, lp)

        hook = proc_type(proc)
        old[0] = set_long(hwnd, -4, hook)
        shell32.DragAcceptFiles(hwnd, True)
        widget._drop_hook = (hook, old)   # 가비지 수집 방지
        return True
    except Exception:
        return False


THEME = {"bg": "#f3f6f3", "card": "#ffffff", "line": "#dbe4dd", "ink": "#1b2a24", "muted": "#64746c", "accent": "#1c7758",
         "accent_hover": "#155f46", "accent_off": "#a9cbbd", "soft": "#e7f2ec", "soft_hover": "#d5e8de", "soft_off": "#f1f4f1",
         "head": "#1c6b51", "head_soft": "#2f8166", "head_hover": "#3d9277", "head_ink": "#d3eadf", "field": "#f8faf8",
         "warn": "#b0652a", "grip": "#c3d0c7"}


def apply_theme(win, tk, ttk):
    """밝고 정돈된 테마. 그림을 전혀 쓰지 않고 ttk의 색·글꼴·여백·테두리만으로 꾸민다.

    (둥근 모서리를 그림으로 그리면 Windows에서 창을 움직일 때 버벅였다. 여기에 그림·Canvas 꾸밈을 넣지 말 것.)
    """
    T, font = THEME, "맑은 고딕"
    style = ttk.Style(win)
    style.theme_use("clam")
    win.configure(background=T["bg"])
    win.option_add("*TCombobox*Listbox.font", (font, 11))
    for key, value in (("background", "white"), ("foreground", T["ink"]), ("selectBackground", T["soft_hover"]),
                       ("selectForeground", T["ink"]), ("borderWidth", 0)):
        win.option_add("*TCombobox*Listbox." + key, value)
    for kind in ("Text", "Listbox"):     # 글 상자·목록: 검은 테두리 대신 옅은 선, 고르면 강조색 선
        for key, value in (("relief", "flat"), ("highlightThickness", 1), ("highlightBackground", T["line"]),
                           ("highlightColor", T["accent"]), ("selectBackground", T["soft_hover"]), ("selectForeground", T["ink"]),
                           ("foreground", T["ink"])):
            win.option_add("*%s.%s" % (kind, key), value, "widgetDefault")
    win.option_add("*Text.insertBackground", T["accent"], "widgetDefault")
    style.configure(".", font=(font, 11), background=T["bg"], foreground=T["ink"], bordercolor=T["line"], focuscolor=T["accent"])
    for name, back in (("", "bg"), ("Card.", "card")):
        style.configure(name + "TLabel", background=T[back], foreground=T["ink"])
        style.configure(name + "Small.TLabel", background=T[back], foreground=T["muted"], font=(font, 9))
        style.configure(name + "TFrame", background=T[back])
        for box in ("TCheckbutton", "TRadiobutton"):   # 표시 칸: 고르면 강조색으로 채워진다
            style.configure(name + box, background=T[back], indicatorbackground="white", indicatorforeground="white",
                            upperbordercolor="#9fb0a5", lowerbordercolor="#9fb0a5", indicatormargin=(2, 2, 7, 2), indicatorsize=13,
                            padding=(2, 3))
            style.map(name + box, background=[("active", T[back])], foreground=[("disabled", "#8a968f")],
                      indicatorbackground=[("selected", T["accent"]), ("active", T["soft"])],
                      indicatorforeground=[("selected", "white")],
                      upperbordercolor=[("selected", T["accent"]), ("active", T["accent"])],
                      lowerbordercolor=[("selected", T["accent"]), ("active", T["accent"])])
    # 맨 위 띠(프로그램 이름, AI 고르기)
    style.configure("Head.TFrame", background=T["head"])
    style.configure("Title.TLabel", font=(font, 20, "bold"), foreground="white", background=T["head"])
    style.configure("HeadSub.TLabel", font=(font, 10), foreground=T["head_ink"], background=T["head"])
    style.configure("Sub.TLabel", font=(font, 10), foreground=T["muted"])
    style.configure("Head.Card.TLabel", background=T["card"], font=(font, 13, "bold"))
    style.configure("Step.Card.TLabel", background=T["soft"], foreground=T["accent"], font=(font, 11, "bold"), padding=(9, 2),
                    anchor="center")
    style.configure("On.TLabel", foreground=T["accent"], font=(font, 9, "bold"))
    style.configure("Off.TLabel", foreground=T["warn"], font=(font, 9, "bold"))
    style.configure("Big.TLabel", font=(font, 15, "bold"))
    style.configure("Clock.TLabel", font=(font, 13, "bold"), foreground=T["accent"])
    for name in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(name, fieldbackground="white", bordercolor=T["line"], lightcolor="white", darkcolor="white", padding=6,
                        arrowcolor=T["muted"], background="white", selectbackground=T["soft_hover"], selectforeground=T["ink"],
                        insertcolor=T["accent"], arrowsize=13)
        style.map(name, bordercolor=[("focus", T["accent"])], lightcolor=[("focus", "white")], fieldbackground=[("readonly", "white")],
                  arrowcolor=[("active", T["accent"])], background=[("active", T["soft"])])
    for name in ("Thin.Horizontal.TProgressbar", "Horizontal.TProgressbar"):
        style.configure(name, troughcolor=T["line"], background=T["accent"], bordercolor=T["line"], lightcolor=T["accent"],
                        darkcolor=T["accent"], thickness=6, arrowsize=5, borderwidth=0)   # clam은 arrowsize가 막대 굵기
    for name in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):   # 얇고 평평한 굴림 막대
        style.configure(name, background=T["grip"], troughcolor=T["bg"], bordercolor=T["bg"], lightcolor=T["grip"], darkcolor=T["grip"],
                        arrowcolor=T["muted"], arrowsize=12, gripcount=0, relief="flat")
        style.map(name, background=[("pressed", T["muted"]), ("active", "#a9b9ae")],
                  lightcolor=[("pressed", T["muted"]), ("active", "#a9b9ae")], darkcolor=[("pressed", T["muted"]), ("active", "#a9b9ae")])
    style.configure("TSeparator", background=T["line"])
    style.configure("TLabelframe", background=T["bg"])
    style.configure("TLabelframe.Label", background=T["bg"], foreground=T["ink"], font=(font, 11, "bold"))

    def flat(name, fg, bg, hover, off, bold=False, pad=(14, 7), size=11, edge=None, off_fg="#8a968f"):
        """평평한 단추. edge를 주면 옅은 테두리 한 줄을 두른다."""
        edge = edge or bg
        style.configure(name, background=bg, foreground=fg, borderwidth=1, relief="raised", padding=pad, anchor="center",
                        bordercolor=edge, lightcolor=bg, darkcolor=bg, font=(font, size, "bold" if bold else "normal"))
        style.map(name, background=[("disabled", off), ("pressed", hover), ("active", hover)],
                  lightcolor=[("disabled", off), ("pressed", hover), ("active", hover)],
                  darkcolor=[("disabled", off), ("pressed", hover), ("active", hover)],
                  bordercolor=[("disabled", off if edge == bg else T["line"]), ("pressed", T["accent"] if edge != bg else hover),
                               ("active", T["accent"] if edge != bg else hover)],
                  foreground=[("disabled", off_fg)])

    for name, pad in (("TButton", (13, 5)), ("Card.TButton", (13, 5)), ("Wide.Card.TButton", (14, 7))):
        flat(name, T["ink"], "white", T["soft"], T["soft_off"], pad=pad, edge=T["grip"])
    flat("Primary.TButton", "white", T["accent"], T["accent_hover"], T["accent_off"], True, (18, 11), 13, off_fg="white")
    flat("Accent.TButton", "white", T["accent"], T["accent_hover"], T["accent_off"], True, (13, 5), off_fg="white")   # 창의 ‘완료’
    flat("Head.TButton", "white", T["head_soft"], T["head_hover"], T["head"], pad=(12, 5), off_fg="#8fbfad")
    style.configure("Card.TFrame", background=T["card"], relief="solid", borderwidth=1, bordercolor=T["line"])
    for name in ("Seg.TRadiobutton", "Head.Seg.TRadiobutton"):
        try:  # 탭·AI 선택 단추: 동그라미 표시 없이 색으로 선택을 보여 준다
            style.layout(name, [("Radiobutton.padding", {"sticky": "nsew", "children": [("Radiobutton.label", {"sticky": "nsew"})]})])
        except Exception:
            pass
    style.configure("Seg.TRadiobutton", padding=(16, 7), background=T["soft"], foreground=T["ink"], anchor="center", relief="flat",
                    font=(font, 11, "bold"))
    style.map("Seg.TRadiobutton", background=[("selected", T["accent"]), ("disabled", T["soft_off"]), ("active", T["soft_hover"])],
              foreground=[("disabled", "#8a968f"), ("selected", "white")])
    style.configure("Head.Seg.TRadiobutton", padding=(13, 5), background=T["head_soft"], foreground="white", anchor="center", relief="flat")
    style.map("Head.Seg.TRadiobutton", background=[("selected", "white"), ("active", T["head_hover"])],
              foreground=[("disabled", "#8fbfad"), ("selected", T["head"])])
    return style


def set_icon(win, tk):
    """창과 작업 표시줄의 아이콘. ico를 못 읽는 환경이면 그 안의 PNG 그림으로 대신한다."""
    path = resource("icon.ico")
    try:
        win.iconbitmap(default=str(path))  # 나중에 뜨는 창에도 같은 아이콘
        return
    except Exception:
        pass
    try:
        data = path.read_bytes()
        start = data.rfind(b"\x89PNG")
        if start >= 0:
            win._icon = tk.PhotoImage(data=data[start:])
            win.iconphoto(True, win._icon)
    except Exception:
        pass


def main():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    settings = load_settings()
    learn_gpt_names(((settings.get("models") or {}).get("ChatGPT") or {}).get("labels"))
    if sys.platform == "win32":
        try:  # 고해상도 화면에서 글자가 흐려지지 않게 한다
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        try:  # 작업 표시줄이 Python 그림이 아니라 수업공방 아이콘을 쓰게 한다
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LessonStudio.Studio")
        except Exception:
            pass
    win = tk.Tk()
    win.title(APP)
    set_icon(win, tk)
    zoom = max(1.0, min(2.5, win.winfo_fpixels("1i") / 96.0))
    width = min(int((1140 if studio_look and settings.get("look") != "classic" else 980) * zoom), win.winfo_screenwidth() - 40)
    height = min(int(960 * zoom), win.winfo_screenheight() - 90)
    win.geometry("%dx%d" % (width, height))
    win.minsize(min(width, int(520 * zoom)), min(height, int(420 * zoom)))
    saved = str(settings.get("geometry") or "")
    m = re.match(r"^(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$", saved)
    if m:  # 지난번 창 크기와 위치를 되살린다(화면 밖이면 무시)
        gw, gh, gx, gy = (int(v) for v in m.groups())
        if not settings.get("fit_960") and gh < height:   # 새 모양은 카드가 조금 더 크다: 예전에 기억한 창 높이를 한 번만 키운다
            gh, gy = height, max(0, min(gy, win.winfo_screenheight() - 90 - height))
            saved = "%dx%d+%d+%d" % (gw, gh, gx, gy)
        if gw >= 400 and gh >= 300 and -20 <= gx < win.winfo_screenwidth() - 100 and -20 <= gy < win.winfo_screenheight() - 100:
            win.geometry(saved)
    settings["fit_960"] = True
    if settings.get("zoomed"):
        try:
            win.state("zoomed")
        except tk.TclError:
            pass
    LOOK = None      # 아기자기한 모양(그림은 여기서 한 번만 만든다). 설정에서 ‘단순한 모양’을 고르면 None
    if studio_look and settings.get("look") != "classic":
        classic = dict(THEME)
        try:
            THEME.update(studio_look.PALETTE)
            LOOK = studio_look.apply(win, tk, ttk, zoom, HERE, ROOT)
        except Exception:
            THEME.update(classic)
            LOOK = None
    if not LOOK:
        apply_theme(win, tk, ttk)
    BG = THEME["bg"]

    def icon(name, bg=None):
        return LOOK.icon(name, bg or THEME["card"]) if LOOK else ""

    def button_icon(b, name, sun=False):
        """단추 글 앞에 작은 그림을 붙인다(아기자기한 모양일 때만)."""
        if LOOK:
            S = studio_look.SUN
            img = (LOOK.icon_states(name, S["face"], disabled=S["off"], pressed=S["press"], active=S["hover"]) if sun
                   else LOOK.icon_states(name, "#ffffff", disabled="#f2f4f8", pressed="#e2e9f7", active="#f0f3fa"))
            if img:
                b.configure(image=img, compound="left")
        return b

    files, events = [], queue.Queue()
    chosen_activities, chosen_supports = [], []
    custom = {"activity": "", "support": ""}
    cancel = threading.Event()
    busy_since = [None]
    widgets = []

    side = ttk.Frame(win, style="Side.TFrame", padding=(LOOK.px(12), LOOK.px(16))) if LOOK else None
    side_on = [False]
    workspace = ttk.Frame(win) if LOOK else win
    if LOOK:
        workspace.pack(side="left", fill="both", expand=True)
    top = ttk.Frame(workspace, style="Head.TFrame", padding=(22, 10, 22, 10))     # 맨 위 색 띠
    top.pack(fill="x")
    body = ttk.Frame(workspace, padding=(22, 10, 22, 12) if LOOK else (22, 8, 22, 14))
    body.pack(fill="both", expand=True)
    brand = ttk.Frame(top, style="Head.TFrame")
    brand.pack(side="left")
    brand_icon = None
    if icon("logo"):
        brand_icon = ttk.Label(brand, image=icon("logo", THEME["head"]), style="Title.TLabel")
        brand_icon.pack(side="left", padx=(0, 8))
    brand_title = ttk.Label(brand, text="수업공방", style="Title.TLabel")
    brand_title.pack(side="left")
    brand_note = ttk.Label(brand, text="우리 반 맞춤 수업 만들기", style="HeadSub.TLabel")
    brand_note.pack(side="left", padx=(10, 0), pady=(8, 0))
    hour = time.localtime().tm_hour
    hello = "좋은 아침이에요" if 5 <= hour < 11 else ("안녕하세요" if hour < 17 else "오늘도 수고 많으셨어요")
    status = tk.StringVar(value=hello + ", 선생님! 자료를 넣고 ‘활동안 미리 보기’를 눌러 주세요. 자료 없이 누르면 예시 수업을 만들어요.")

    def card(parent, step, title, color="mint", art="", **grid):
        """번호와 제목이 붙은 흰 카드. 안쪽 프레임을 돌려준다. (아기자기한 모양에서는 카드마다 머리띠 색과 작은 그림이 다르다)"""
        if not LOOK:
            outer = ttk.Frame(parent, style="Card.TFrame", padding=(18, 13, 18, 15))
            outer.pack(**grid)
            line = tk.Frame(outer, background=THEME["card"])
            line.pack(fill="x", pady=(0, 8))
            ttk.Label(line, text=step, style="Step.Card.TLabel").pack(side="left")
            ttk.Label(line, text=title, style="Head.Card.TLabel").pack(side="left", padx=(8, 0))
        else:
            face = LOOK.band(color)
            outer = ttk.Frame(parent, style="Pastel.Card.TFrame", padding=(LOOK.px(13), LOOK.px(11), LOOK.px(13), LOOK.px(12)))
            outer.pack(**grid)
            line = tk.Frame(outer, background=THEME["card"])
            line.pack(fill="x", pady=(0, LOOK.px(7)))
            chip = tk.Label(line, image=LOOK.cache[("chip", color)], background=THEME["card"], bd=0, highlightthickness=0)
            chip.pack(side="left", padx=(0, LOOK.px(9)))
            if icon(art, face):
                tk.Label(chip, image=icon(art, face), background=face, bd=0, highlightthickness=0).place(relx=.5, rely=.45, anchor="center")
            heading = tk.Frame(line, background=THEME["card"])
            heading.pack(side="left", fill="x", expand=True)
            ttk.Label(heading, text=title, style="CardTitle.TLabel").pack(anchor="w")
            ttk.Label(heading, text="STEP %02d" % int(step), style="CardStep.TLabel").pack(anchor="w")
        inner = tk.Frame(outer, background=THEME["card"])
        inner.pack(fill="both", expand=True)
        return inner

    def rounded(parent, kind):
        """글 상자·목록을 넣는 둥근 테두리 틀(단순한 모양에서는 그냥 틀). (바깥 틀, 안에 넣는 것의 테두리 설정)"""
        if LOOK:
            pad = LOOK.px(8)
            return ttk.Frame(parent, style=kind + ".TFrame", padding=(pad, pad, pad, pad + (LOOK.px(2) if kind == "Paper" else 0))), {
                "highlightthickness": 0}
        return ttk.Frame(parent, style="Card.TFrame" if kind in ("Well", "Note") else "TFrame"), {}

    # --- AI 계정
    provider = tk.StringVar(value=settings["provider"] if settings["provider"] in ("Claude", "ChatGPT", "Gemini") else "Claude")
    gemini_cache = []
    connected = tk.StringVar(value="")

    def button(parent, text, command, **kw):
        b = ttk.Button(parent, text=text, command=command, **kw)
        widgets.append(b)
        return b

    # --- 작업 실행
    def busy(work, done, label):
        """계정 연결·로그아웃처럼 끝날 때까지 화면을 잠그는 일. (수업 만들기는 아래 submit으로 따로 돌린다)"""
        cancel.clear()
        busy_since[0] = time.time()
        for w in widgets:
            w.state(["disabled"])
        cancel_button.state(["!disabled"])
        bar.configure(mode="indeterminate")
        bar.start(12)
        status.set(label)
        if "설치 중" in label:
            wait_window("연결 도구를 설치하고 있어요", "처음 한 번만 하는 설치입니다. 보통 2~10분 걸리고, 인터넷이 느리면 더 걸릴 수 있어요.\n"
                        "설치가 끝나면 로그인 창(브라우저)이 자동으로 열립니다. 이 창은 끝나면 저절로 닫혀요.", 0)
        elif "연결 확인" in label:
            wait_window("계정을 연결하고 있어요", "브라우저나 새 창이 열리면 거기서 로그인해 주세요. 로그인을 마치면 이 창은 저절로 닫혀요.\n"
                        "보통 1~3분 걸립니다.", 3000)

        def run():
            try:
                events.put(("done", done, work()))
            except Cancelled:
                events.put(("cancel", None, None))
            except (RuntimeError, ValueError, TimeoutError) as exc:  # 교사에게 보여 줄 말로 만든 오류
                events.put(("error", None, str(exc) or "작업을 마치지 못했습니다."))
            except Exception as exc:  # 뜻밖의 오류: 자세한 내용은 파일에 남긴다
                note_error()
                events.put(("error", None, "예상하지 못한 문제로 작업을 마치지 못했습니다. 한 번 더 시도해 주세요.\n\n"
                                           "계속 그러면 아래 내용과 함께 알려 주세요.\n%s: %s\n(자세한 기록: %s)"
                                           % (type(exc).__name__, str(exc)[:300], ROOT / "error.log")))
        threading.Thread(target=run, daemon=True).start()

    def note_error():
        import traceback
        try:
            with open(ROOT / "error.log", "a", encoding="utf-8") as f:
                f.write("\n[%s] 버전 %s\n%s" % (time.strftime("%Y-%m-%d %H:%M:%S"), VERSION, traceback.format_exc()))
        except OSError:
            pass

    def tk_error(*_):
        note_error()
        try:
            status.set("화면 처리 중 문제가 생겼습니다. 다시 눌러 보시고, 계속 그러면 수업공방을 닫았다가 열어 주세요.")
        except Exception:
            pass
    win.report_callback_exception = tk_error

    waiting = {}

    def wait_window(title, message, delay, top=False):
        """오래 걸리는 일을 눈에 띄는 창으로 알린다: 무엇을 하는지, 얼마나 걸리는지, 지금까지 지난 시간."""
        started = busy_since[0]

        def tick():
            box = waiting.get("win")
            if not box or busy_since[0] != started:
                return
            sec = int(time.time() - started)
            waiting["clock"].set("지난 시간  %d분 %02d초" % (sec // 60, sec % 60))
            box.after(1000, tick)

        def open_it():
            if busy_since[0] != started or waiting.get("win"):
                return
            box = tk.Toplevel(win)
            box.title(APP)
            box.configure(background=BG, padx=22, pady=18)
            box.transient(win)
            box.resizable(False, False)
            head = ttk.Frame(box)
            head.pack(anchor="w")
            if icon("grow1", BG):
                waiting["icon"] = ttk.Label(head, image=icon("grow1", BG))
                waiting["icon"].pack(side="left", padx=(0, 8))
            ttk.Label(head, text=title, style="Big.TLabel").pack(side="left")
            ttk.Label(box, text=message, justify="left", wraplength=int(460 * zoom)).pack(anchor="w", pady=(8, 10))
            waiting["clock"] = tk.StringVar()
            ttk.Label(box, textvariable=waiting["clock"], style="Clock.TLabel").pack(anchor="w")
            ttk.Label(box, textvariable=status, style="Small.TLabel", wraplength=int(460 * zoom), justify="left").pack(anchor="w", pady=(6, 8))
            pb = ttk.Progressbar(box, mode="indeterminate", length=int(460 * zoom))
            pb.pack(fill="x")
            pb.start(14)
            ttk.Label(box, text="이 창을 닫아도 작업은 계속됩니다.", style="Small.TLabel").pack(anchor="w", pady=(8, 0))
            box.protocol("WM_DELETE_WINDOW", close_wait)
            waiting["win"] = box
            box.update_idletasks()
            x = win.winfo_rootx() + max(0, (win.winfo_width() - box.winfo_reqwidth()) // 2)
            y = win.winfo_rooty() + max(0, (win.winfo_height() - box.winfo_reqheight()) // 3)
            box.geometry("+%d+%d" % (x, y))
            box.lift()
            if top:      # 로그인용 검은 창이나 브라우저에 가려지지 않게
                try:
                    box.attributes("-topmost", True)
                    box.geometry("+%d+%d" % (max(0, win.winfo_screenwidth() - box.winfo_reqwidth() - 30), 30))
                except tk.TclError:
                    pass
            tick()
        if delay:
            win.after(delay, open_it)
        else:
            open_it()

    def close_wait():
        box = waiting.pop("win", None)
        waiting.pop("icon", None)
        if box:
            try:
                box.destroy()
            except tk.TclError:
                pass

    grown = [0]

    def grow():
        """기다리는 동안 말풍선의 병아리 자리에 새싹이 꽃으로 자란다(0.7초마다 그림 한 장만 바꾼다)."""
        if not tip_icon:
            return
        since = busy_since[0] or min([t.since for t in tasks if t.state == "run" and t.since] or [0])
        step = 1 + int((time.time() - since) / 0.7) % 4 if since else 0
        if step != grown[0]:
            grown[0] = step
            img = icon("grow%d" % step if step else "chick", studio_look.TIP[0])
            if img:
                tip_icon.configure(image=img)
            mark = waiting.get("icon")
            if mark and step:
                try:
                    mark.configure(image=icon("grow%d" % step, BG))
                except tk.TclError:
                    pass

    def idle():
        close_wait()
        busy_since[0] = None
        grow()
        bar.stop()
        bar.configure(mode="determinate", value=0)
        detail.set("")
        elapsed.set("")
        usual_note[0] = ""
        for w in widgets:
            w.state(["!disabled"])
        cancel_button.state(["disabled"])
        if not archive_list():
            last_button.state(["disabled"])
        bar_on[0] = False
        draw_tasks()
        sync_view()

    # --- 수업 만들기 작업: 여러 수업을 함께 만든다(정한 수까지 함께, 나머지는 줄 서서 기다린다)
    tasks, rows, popups = [], {}, []
    task_no, hold, showing, bar_on, panel_on = [0], [False], [False], [False], [False]
    source_lock, file_lock = threading.Lock(), threading.Lock()

    def run_limit():
        try:
            return max(1, min(3, int(settings.get("parallel") or 2)))
        except (TypeError, ValueError):
            return 2

    def active_tasks():
        return [t for t in tasks if t.state in ("run", "wait")]

    def popup(func):
        """알림·저장 창은 하나씩 차례로 띄운다. 창이 떠 있는 동안에도 다른 수업의 진행 표시는 계속 움직인다."""
        popups.append(func)
        win.after(10, drain)

    def drain():
        if showing[0]:
            return
        showing[0] = True
        try:
            while popups:
                popups.pop(0)()
        finally:
            showing[0] = False

    def asker(t):
        """이 수업만의 AI 호출·진행 알림. 시작할 때 복사해 둔 AI·설정(t.provider, t.opts)을 쓴다."""
        def tlog(msg):
            events.put(("tlog", t, msg))

        def progress(kind, tail, chars):
            if kind == "start":
                text = "AI가 자료를 읽는 중…"
            elif kind == "think":
                text = "AI가 생각하는 중…" + (" (%d자 작성)" % chars if chars else "")
            elif kind == "retry":
                text = "AI 서버가 바빠 다시 시도하는 중…"
            else:
                titles = re.findall(r'"title"\s*:\s*"([^"]{1,30})"', tail)
                text = "쓰는 중 · %d자%s" % (chars, (" · " + titles[-1]) if titles else "")
            events.put(("tdetail", t, text))

        def ask(stage, text, images):
            if t.cancel.is_set():
                raise Cancelled()
            who, opts = t.provider, t.opts
            model, effort = stage_model(opts, "plan" if stage == "plan" else "build")
            if stage == "fix":      # 고치는 일은 수업을 만든 모델에게 맡기되 빨리 끝나게 한다
                effort = stage_model(opts, "plan")[1]
            limit = max(3, int(opts.get("timeout_min") or 15)) * 60
            func = {"Claude": ask_claude, "ChatGPT": ask_codex, "Gemini": ask_gemini}[who]
            system = core.FREE_SYSTEM if stage == "free" else resource("teaching.txt").read_text(encoding="utf-8-sig")
            if who == "ChatGPT":
                model = opts.get("gpt_model") or ""
            if who == "Claude":
                asked = opts.get("claude_model") or model
                model = usable_model(opts, "Claude", asked)
                if model != asked:
                    tlog("이 계정에는 Claude %s 모델이 없어 %s 모델로 만듭니다." % (asked.capitalize(), model.capitalize()))
            if who == "Gemini":
                if not gemini_cache:
                    gemini_cache[:] = gemini_models()
                if not gemini_cache:
                    raise RuntimeError("Gemini 모델 목록을 읽지 못했어요. 계정 연결에서 Google 로그인을 완료한 뒤 다시 시도하세요.")
                chosen = opts.get("gemini_model") or ""
                model = chosen if chosen in gemini_cache else gemini_pick(gemini_cache, gemini_wants_pro(model, "build" if stage in ("build", "free") else "plan", opts["speed"]))
            key = {"plan": "활동안", "fix": "부분 보정"}.get(stage, "수업 제작")
            t.models[key] = "%s %s · 생각 깊이 %s" % (who, model or "계정 기본 모델", EFFORT_KO.get(effort, effort))
            usual = usual_time(who, opts["speed"], key) if stage != "fix" else 0
            events.put(("tusual", t, ("%s 단계는 지난번에 약 %s 걸렸어요" % (key, clock(max(usual, 5)))) if usual else ""))
            return func(system, text, images, model, effort, progress, t.cancel, limit, min(limit, 300))
        return ask, tlog

    def submit(t, work, after, label):
        """수업 하나의 한 단계(활동안 만들기 또는 수업 완성)를 줄에 세운다. 자리가 있으면 바로 시작한다."""
        t.work, t.after, t.label = work, after, label
        t.provider, t.opts = provider.get(), json.loads(json.dumps(settings))    # 지금 고른 AI와 설정을 복사해 둔다
        t.cancel = threading.Event()
        t.state, t.note, t.detail, t.usual, t.error, t.stopping, t.since = "wait", label, "", "", "", False, None
        if t not in tasks:
            tasks.append(t)
            tidy_tasks()
        hold[0] = False
        pump()
        act = active_tasks()
        if t.state == "wait":
            status.set("지금 수업 %d개를 만들고 있어서 ‘%s’은(는) 줄 서서 기다립니다. 앞 수업이 끝나면 저절로 시작해요."
                       % (len([x for x in act if x.state == "run"]), t.title))
        elif len(act) > 1:
            status.set("수업 %d개를 함께 만드는 중이에요. 진행은 아래 ‘만들고 있는 수업’ 줄에서 볼 수 있어요." % len(act))
        sync_view()

    def pump():
        """자리가 나면 줄 서 있던 수업을 차례로 시작한다."""
        if not hold[0]:
            for t in tasks:
                if t.state == "wait" and len([x for x in tasks if x.state == "run"]) < run_limit():
                    launch(t)
        draw_tasks()

    def launch(t):
        t.state, t.since = "run", time.time()
        work = t.work

        def run():
            try:
                events.put(("tdone", t, work()))
            except Cancelled:
                events.put(("tcancel", t, None))
            except (RuntimeError, ValueError, TimeoutError) as exc:  # 교사에게 보여 줄 말로 만든 오류
                events.put(("terror", t, str(exc) or "작업을 마치지 못했습니다."))
            except Exception as exc:  # 뜻밖의 오류: 자세한 내용은 파일에 남긴다
                note_error()
                events.put(("terror", t, "예상하지 못한 문제로 작업을 마치지 못했습니다. 한 번 더 시도해 주세요.\n\n"
                                         "계속 그러면 아래 내용과 함께 알려 주세요.\n%s: %s\n(자세한 기록: %s)"
                                         % (type(exc).__name__, str(exc)[:300], ROOT / "error.log")))
        threading.Thread(target=run, daemon=True).start()

    def stop_task(t):
        if t.state == "wait":
            stopped(t)
        elif t.state == "run" and not t.stopping:
            t.cancel.set()
            t.stopping = True
            draw_tasks()

    def stopped(t):
        t.state, t.since, t.stopping = ("done" if t.result else ("plan" if t.plan else "stop")), None, False
        status.set("취소했습니다. 넣은 자료와 활동안은 그대로 남아 있어요." if len(tasks) < 2 else
                   "‘%s’ 만들기를 그만두었습니다. %s" % (t.title, "활동안은 그대로 남아 있어요." if t.plan else "‘다시 시도’를 누르면 다시 만들 수 있어요."))
        pump()
        sync_view()

    def failed(t, message):
        t.state, t.since, t.stopping = "fail", None, False
        extra = ""
        t.limit = limit_hit(message + ((" " + LAST_FAIL["text"]) if t.provider == "ChatGPT" else ""))
        if t.limit:
            extra = ("\n\nAI 계정의 사용량 한도에 닿은 것으로 보입니다. 여러 수업을 함께 만들면 한도에 더 빨리 닿아요.\n"
                     "한도가 풀린 뒤 이 수업 줄의 ‘다시 시도’를 눌러 주세요.")
            queued = [x for x in tasks if x.state == "wait"]
            if queued:
                hold[0] = True
                extra += "\n줄 서 있던 수업 %d개는 시작하지 않고 멈춰 두었습니다. 그 줄의 ‘지금 시작’을 누르면 이어서 만듭니다." % len(queued)
        t.error = message + extra
        head = ("‘%s’ 수업을 만들지 못했습니다.\n\n" % t.title) if len(tasks) > 1 else ""
        status.set("작업을 마치지 못했습니다." if not head else "‘%s’ 수업을 만들지 못했습니다. 그 줄의 ‘다시 시도’를 누르면 다시 만들 수 있어요." % t.title)
        popup(lambda: messagebox.showerror(APP, head + t.error))
        pump()
        sync_view()

    def retry(t):
        if t.work and t.state in ("fail", "stop"):
            submit(t, t.work, t.after, t.label)

    def start_now():
        hold[0] = False
        pump()

    def drop_task(t, ask=True):
        if t not in tasks or t.state in ("run", "wait"):
            return
        if ask and t.state == "plan" and not t.built and not messagebox.askyesno(
                APP, "‘%s’은(는) 아직 수업으로 완성하지 않은 활동안입니다.\n목록에서 지우면 활동안이 사라져요. 지울까요?" % t.title):
            return
        if ask and t.state == "done" and t.kind == "one" and not t.saved:
            status.set("목록에서 지웠습니다. 저장하지 않은 수업은 ‘만든 수업 보관함’에 남아 있어요.")
        tasks.remove(t)
        if current.get("task") is t:
            clear_view()
        draw_tasks()

    def tidy_tasks():
        """목록이 길어지지 않게, 끝난 지 오래된 줄(저장한 수업·그만둔 것·못 만든 것)부터 지운다."""
        old = [t for t in tasks[:-1] if t is not current.get("task") and (
            t.state in ("stop", "fail") or (t.state == "done" and (t.saved or t.kind == "many")))]
        while len(tasks) > 4 and old:
            drop_task(old.pop(0), False)

    def cancel_all():
        if busy_since[0]:
            cancel.set()
            return
        act = active_tasks()
        if len(act) > 1 and not messagebox.askyesno(APP, "만들고 있는 수업 %d개를 모두 그만둘까요?\n\n"
                                                    "하나만 그만두려면 [아니요]를 누르고 그 수업 줄의 ‘그만두기’를 눌러 주세요." % len(act)):
            return
        for t in act:
            stop_task(t)

    def save_task(t):
        if t.result:
            html, summary, guide, name = t.result
            if save_html(html, summary, guide, name):
                t.saved = True
            draw_tasks()

    def task_line(t):
        if t.state == "wait":
            return "줄 서서 기다리는 중 · " + ("사용량 한도 때문에 멈춰 두었어요 (‘지금 시작’을 누르면 시작)" if hold[0] else "앞 수업이 끝나면 저절로 시작해요")
        if t.state == "run":
            if t.stopping:
                return "그만두는 중…"
            return " · ".join(x for x in (t.note, t.detail, clock(time.time() - t.since) + " 지남", t.usual) if x)
        if t.state == "plan":
            return "활동안 준비됨 (%s) · ‘활동안 보기’에서 확인하고 수업을 완성해 주세요" % t.ready_at
        if t.state == "done":
            return t.note if t.kind == "many" else ("수업 완성 · " + ("저장했어요" if t.saved else "아직 저장하지 않았어요 (‘저장’을 눌러 주세요)"))
        if t.state == "fail":
            return "만들지 못했어요 · " + ("AI 사용량 한도에 닿은 것 같아요 (한도가 풀린 뒤 ‘다시 시도’를 눌러 주세요)" if t.limit
                                      else (t.error.strip().splitlines() or [""])[0][:70])
        return "그만두었어요"

    def task_buttons(t):
        if t.state == "wait":
            return ([("지금 시작", start_now)] if hold[0] else []) + [("그만두기", lambda: stop_task(t))]
        if t.state == "run":
            return [] if t.stopping else [("그만두기", lambda: stop_task(t))]
        out = []
        if t.state == "done" and t.kind == "one":
            out.append(("저장", lambda: save_task(t)))
        if t.state == "done" and t.kind == "many" and t.folder:
            out.append(("폴더 열기", lambda: open_folder(t.folder)))
        if t.state in ("fail", "stop"):
            out.append(("다시 시도", lambda: retry(t)))
        if t.state == "fail":
            out.append(("까닭 보기", lambda: messagebox.showinfo(APP, t.error)))
        if t.plan and t.kind == "one":
            out.append(("활동안 보기", lambda: view(t)))
        out.append(("지우기", lambda: drop_task(t)))
        return out

    def draw_tasks():
        """‘만들고 있는 수업’ 줄을 지금 상태에 맞춘다. 글이나 단추가 달라진 줄만 고친다(화면이 느려지지 않게)."""
        for t in [t for t in rows if t not in tasks]:
            rows.pop(t)["frame"].destroy()
        if bool(tasks) != panel_on[0]:
            panel_on[0] = bool(tasks)
            if tasks:
                task_panel.pack(fill="x", pady=(0, 6), before=progress_row)
            else:
                task_panel.pack_forget()
        for t in tasks:
            r = rows.get(t)
            if not r:
                frame = ttk.Frame(task_rows)
                frame.pack(fill="x", pady=1)
                side = ttk.Frame(frame)
                side.pack(side="right")
                ttk.Label(frame, text="%d. %s" % (t.no, t.title if len(t.title) <= 26 else t.title[:25] + "…")).pack(side="left")
                label = ttk.Label(frame, style="Small.TLabel")
                label.pack(side="left", padx=(10, 6), fill="x", expand=True)
                r = rows[t] = {"frame": frame, "side": side, "label": label, "text": None, "key": None}
            text = task_line(t)
            if text != r["text"]:
                r["text"] = text
                r["label"].configure(text=text)
            key = (t.state, t.stopping, hold[0] and t.state == "wait", bool(t.plan), t.saved)
            if key != r["key"]:
                r["key"] = key
                for old in r["side"].winfo_children():
                    old.destroy()
                for words, command in task_buttons(t):
                    ttk.Button(r["side"], text=words, command=command, style="Row.TButton", width=0).pack(side="left", padx=(4, 0))
        act = active_tasks()
        going = any(t.state == "run" for t in tasks)
        if not busy_since[0]:
            if going != bar_on[0]:
                bar_on[0] = going
                if going:
                    bar.configure(mode="indeterminate")
                    bar.start(12)
                else:
                    bar.stop()
                    bar.configure(mode="determinate", value=0)
                    grow()
            cancel_button.state(["!disabled"] if act else ["disabled"])
            words = "모두 취소" if len(act) > 1 else "취소"
            if cancel_button.cget("text") != words:
                cancel_button.configure(text=words)
        note = "만드는 중에도 다른 수업을 또 만들 수 있어요 · " + ("한 번에 %d개까지 함께 만들고, 더 넣으면 줄 서서 기다려요" % run_limit() if run_limit() > 1
                                                   else "하나씩 차례로 만들고, 더 넣으면 줄 서서 기다려요")
        if task_note.get() != note:
            task_note.set(note)

    def poll():
        dirty = False
        try:
            while True:
                kind, func, value = events.get_nowait()
                if kind == "log":
                    status.set(value)
                elif kind == "detail":
                    detail.set(value)
                elif kind == "usual":
                    usual_note[0] = value
                elif kind == "conn":
                    if value[0] == provider.get():
                        connected.set(("● 연결됨" + (" · " + value[2] if len(value) > 2 and value[2] else "")) if value[1] else "○ 계정 연결 필요")
                        try:
                            logout_button.state(["!disabled"] if value[1] else ["disabled"])
                        except NameError:
                            pass
                        conn_label.configure(style="On.TLabel" if value[1] else "Off.TLabel")
                        free = value[0] == "Claude" and len(value) > 2 and "무료 요금제" in (value[2] or "")
                        if free:
                            conn_label.configure(style="Off.TLabel")
                            if free_told.get("who") != value[2]:
                                free_told["who"] = value[2]
                                messagebox.showinfo(APP, "이 Claude 계정은 무료 요금제로 연결되었습니다.\n\n"
                                                    "무료 요금제로는 수업공방이 쓰는 연결 방식(Claude Code)으로 수업을 만들 수 없습니다.\n\n"
                                                    "· 학교(교육청) 계정이라면: 학교·교육청의 Claude 조직에 가입 승인이 되어야 유료 기능이 열립니다. "
                                                    "담당자에게 조직 가입(초대) 승인을 요청해 주세요.\n"
                                                    "· 로그인할 때 조직을 고르는 화면이 나오면 ‘개인’이 아니라 학교 조직을 골라 주세요.\n"
                                                    "· 그때까지는 ‘로그아웃’ 후 유료 개인 계정이나 ChatGPT·Gemini로 연결해 쓰실 수 있습니다.")
                        elif value[1] and value[0] in ("Claude", "ChatGPT"):
                            learn_models(value[0], value[2] if len(value) > 2 else "")
                elif kind == "guide":
                    close_wait()
                    wait_window(value[0], value[1], 0, True)
                elif kind == "models":
                    name, who, found, why = value
                    probing.discard(name)
                    if found:
                        settings.setdefault("models", {})[name] = {"who": who, "list": found, "why": why}
                        if name == "ChatGPT":
                            settings["models"][name]["labels"] = {v: k for k, v in GPT_MODELS.items() if v in found}
                        save_settings(settings)
                        labels = [k.split(" (")[0] for k, v in (CLAUDE_MODELS if name == "Claude" else GPT_MODELS).items() if v in found]
                        if not busy_since[0]:
                            status.set("이 계정으로 쓸 수 있는 %s 모델: %s  (설정에서 고를 수 있어요)" % (name, ", ".join(labels)))
                elif kind == "update":
                    value = value or {}
                    if value.get("ready"):
                        update_note.set("새 버전 %s 받음 · 수업공방을 다시 열면 적용됩니다." % value["ready"])
                        restart_button.pack(side="right", padx=(0, 10))
                        if not busy_since[0]:
                            status.set("새 버전을 받았습니다. 수업공방을 닫았다가 다시 열면 적용됩니다."
                                       + ((" 바뀐 점: " + value["notes"]) if value.get("notes") else ""))
                    if value.get("notice"):
                        messagebox.showinfo(APP, value["notice"])
                    if func == "manual":        # 설정에서 직접 확인했을 때만 결과를 창으로 알린다
                        if value.get("ready"):
                            messagebox.showinfo(APP, "새 버전 %s을(를) 받았습니다.\n아래쪽 ‘지금 다시 열어 새 버전 쓰기’를 누르거나 수업공방을 닫았다가 열면 적용됩니다.%s"
                                                % (value["ready"], ("\n\n바뀐 점: " + value["notes"]) if value.get("notes") else ""))
                        elif value.get("busy"):
                            messagebox.showinfo(APP, "다른 곳에서 새 버전을 받는 중입니다. 잠시 뒤 다시 확인해 주세요.")
                        elif value.get("failed"):
                            messagebox.showinfo(APP, "새 버전을 확인하지 못했습니다. 인터넷 연결을 확인하고 잠시 뒤 다시 해 주세요.\n"
                                                     "(학교 인터넷이 github 주소를 막고 있으면 확인할 수 없습니다)")
                        elif not value.get("notice"):
                            messagebox.showinfo(APP, "지금 쓰는 버전(%s)이 가장 새 버전입니다." % VERSION)
                elif kind == "tlog":
                    func.note = value
                    act = active_tasks()
                    if len(act) == 1 and act[0] is func:
                        status.set(value)
                    dirty = True
                elif kind == "tdetail":
                    func.detail = value
                    dirty = True
                elif kind == "tusual":
                    func.usual = value
                    dirty = True
                elif kind == "tdone":
                    func.state, func.since, func.stopping = "done", None, False
                    func.after(value)
                    pump()
                    sync_view()
                elif kind == "tcancel":
                    stopped(func)
                elif kind == "terror":
                    failed(func, value)
                elif kind == "done":
                    idle()
                    func(value)
                elif kind == "cancel":
                    idle()
                    status.set("취소했습니다. 넣은 자료와 활동안은 그대로 남아 있어요.")
                elif kind == "error":
                    idle()
                    status.set("작업을 마치지 못했습니다.")
                    messagebox.showerror(APP, value)
        except queue.Empty:
            pass
        if busy_since[0]:
            elapsed.set(clock(time.time() - busy_since[0]) + " 지남" + ((" · " + usual_note[0]) if usual_note[0] else ""))
            grow()
        elif dirty or any(t.state == "run" for t in tasks):
            grow()
            draw_tasks()
        win.after(150, poll)

    def log(msg):
        events.put(("log", None, msg))

    probing = set()
    free_told = {}
    usual_note = [""]

    def learn_models(name, who, force=False):
        """로그인한 계정으로 쓸 수 있는 모델을 한 번 알아 둔다(계정이 바뀌면 다시)."""
        saved = (settings.get("models") or {}).get(name) or {}
        table = CLAUDE_MODELS if name == "Claude" else GPT_MODELS
        unchecked = [m for m in table.values() if m and m not in (saved.get("list") or []) and m not in (saved.get("why") or {})]
        if name in probing or (not force and saved.get("list") and saved.get("who") == who and not unchecked):
            return
        probing.add(name)
        if not busy_since[0]:
            status.set("이 계정으로 쓸 수 있는 %s 모델을 확인하는 중… (몇 분 걸립니다. 그동안 다른 일을 해도 됩니다)" % name)
        def run():
            why = {}
            events.put(("models", None, (name, who, probe_models(name, why=why), why)))
        threading.Thread(target=run, daemon=True).start()

    def check_connection(*_):
        name = provider.get()
        connected.set("")

        def run():
            try:
                tool = {"Claude": find_claude, "ChatGPT": find_codex, "Gemini": find_agy}[name]()
                if name == "Gemini":
                    models = gemini_models(tool) if tool else []
                    gemini_cache[:] = models
                    ok = bool(models)
                else:
                    ok = bool(tool) and (claude_logged_in(tool) if name == "Claude" else codex_logged_in(tool))
                who = claude_account(tool) if ok and name == "Claude" else ""
            except Exception:
                ok, who = False, ""
            events.put(("conn", None, (name, ok, who)))
        threading.Thread(target=run, daemon=True).start()

    # --- 계정 연결
    def account_free():
        if active_tasks():
            messagebox.showinfo(APP, "수업을 만드는 중에는 계정을 다시 연결하거나 바꿀 수 없어요.\n만들던 수업이 끝난 뒤(또는 그만둔 뒤)에 눌러 주세요.")
            return False
        return True

    def login():
        if not account_free():
            return
        if provider.get() == "Gemini":
            have_agy = find_agy()
            if not have_agy and not messagebox.askyesno("Gemini 연결", "Gemini 계정 연결에 필요한 Google Antigravity CLI를 설치하고 로그인할까요?"):
                return

            def work_gem():
                tool = have_agy or install_agy(log)
                models = gemini_models(tool)
                if not models:
                    log("새 창에서 Google 계정으로 로그인하세요. 로그인이 끝나면 그 창을 닫아 주세요.")
                    events.put(("guide", None, ("Gemini 로그인 순서", GEMINI_STEPS)))
                    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
                    try:
                        subprocess.Popen(tool, env=agy_env(), creationflags=flags).wait(timeout=600)
                    except subprocess.TimeoutExpired:
                        pass
                    models = gemini_models(tool)
                gemini_cache[:] = models
                return bool(models)

            def done_gem(ok):
                status.set("Gemini 계정이 연결되었습니다. 쓸 수 있는 모델 %d개" % len(gemini_cache) if ok else "로그인이 완료되지 않았습니다.")
                check_connection()
            busy(work_gem, done_gem, "AI 계정 연결 확인 중…" if have_agy else "Gemini 연결 도구 설치 중… 완료되면 로그인을 시작합니다.")
            return
        if provider.get() != "Claude":
            have = find_codex()
            if not have and not messagebox.askyesno("ChatGPT 연결", "ChatGPT 계정 연결에 필요한 도구(Node.js, Codex)를 내려받아 설치하고 로그인할까요?\n"
                                                                  "수업공방 전용 폴더에 설치하며 관리자 권한이 필요하지 않습니다."):
                return

            def work_gpt():
                tool = have or install_codex(log)
                if codex_logged_in(tool):
                    return True
                log("브라우저가 열리면 ChatGPT 계정으로 로그인하세요.")
                flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
                subprocess.Popen(tool + ["login"], env=codex_env(), creationflags=flags).wait(timeout=600)
                return codex_logged_in(tool)

            def done_gpt(ok):
                status.set("ChatGPT 계정이 연결되었습니다." if ok else "로그인이 완료되지 않았습니다.")
                check_connection()
            busy(work_gpt, done_gpt, "AI 계정 연결 확인 중…" if have else "ChatGPT 연결 도구 설치 중… 완료되면 로그인을 시작합니다.")
            return
        cli = find_claude()
        if not cli:
            if not shutil.which("winget"):
                if messagebox.askyesno("Claude 연결", "이 PC에서 Windows 패키지 관리자를 찾지 못했어요. Anthropic 공식 설치 페이지를 열까요?"):
                    webbrowser.open("https://code.claude.com/docs/en/setup")
                return
            if not messagebox.askyesno("Claude 연결", "Claude 계정 연결에 필요한 Claude Code를 Windows 패키지 관리자로 설치하고 로그인할까요?"):
                return

        def work():
            tool = cli or install_claude()
            if claude_logged_in(tool):
                return True
            log("브라우저가 열리면 Claude 계정으로 로그인하세요.")
            flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
            subprocess.Popen(tool + ["auth", "login"], env=claude_env(), creationflags=flags).wait(timeout=600)
            return claude_logged_in(tool)

        def done(ok):
            status.set("Claude 계정이 연결되었습니다." if ok else "로그인이 완료되지 않았습니다.")
            check_connection()
        busy(work, done, "AI 계정 연결 확인 중…" if cli else "Claude Code 설치 중… 완료되면 로그인을 시작합니다.")


    def speed_dialog():
        d = tk.Toplevel(win)
        d.title("설정")
        d.configure(background=BG, padx=20, pady=16)
        d.transient(win)
        d.grab_set()
        ttk.Label(d, text="제작 빠르기").grid(row=0, column=0, sticky="w")
        speed = tk.StringVar(value=settings["speed"])
        ttk.Combobox(d, textvariable=speed, values=list(SPEEDS), state="readonly", width=18).grid(row=0, column=1, padx=8, pady=4)
        info = tk.StringVar()
        AUTO = "자동 (빠르기에 맞춰 Flash·Pro)"
        gem = tk.StringVar(value=settings.get("gemini_model") or AUTO)
        gpt = tk.StringVar(value=gpt_label(settings.get("gpt_model") or ""))
        known = lambda name: ((settings.get("models") or {}).get(name) or {}).get("list") or []
        cla = tk.StringVar(value=next((k for k, v in CLAUDE_MODELS.items() if v == (settings.get("claude_model") or "")), CLAUDE_AUTO))

        def show(*_):
            info.set(speed_text(provider.get(), speed.get(), settings, gem.get() if gem.get() != AUTO else "",
                                GPT_MODELS.get(gpt.get(), gpt.get())))
        speed.trace_add("write", show)
        show()
        ttk.Label(d, textvariable=info, style="Small.TLabel", justify="left").grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 8))
        ttk.Label(d, text="AI 응답을 기다리는 최대 시간(분)").grid(row=2, column=0, sticky="w")
        minutes = tk.StringVar(value=str(settings.get("timeout_min", 15)))
        ttk.Spinbox(d, from_=3, to=60, textvariable=minutes, width=6).grid(row=2, column=1, sticky="w", padx=8)
        ttk.Label(d, text="결과가 아쉬우면 ‘균형’이나 ‘꼼꼼하게’로 올려 보세요. 꼼꼼할수록 시간이 더 걸립니다.\n"
                          "위 설명은 지금 선택한 AI(%s) 기준입니다." % provider.get(),
                  style="Small.TLabel", justify="left").grid(row=3, column=0, columnspan=2, sticky="w", pady=8)
        def model_note(name):
            ok = known(name)
            who = ((settings.get("models") or {}).get(name) or {}).get("who") or ""
            return ("지금 로그인한 계정%s으로 쓸 수 있는 모델만 보여 줍니다." % ((" (" + who + ")") if who else "") if ok
                    else "이 계정으로 쓸 수 있는 모델을 아직 확인하지 못해 전체 목록을 보여 줍니다.")

        def reasons(name):
            why = ((settings.get("models") or {}).get(name) or {}).get("why") or {}
            table = CLAUDE_MODELS if name == "Claude" else GPT_MODELS
            head = ""
            if name == "ChatGPT":
                cat = codex_catalog()
                head = ("연결 도구가 받아 둔 이 계정의 모델 목록(%d개): %s\n\n" % (len(cat), ", ".join(list(cat)[:14]))) if cat else "연결 도구가 받아 둔 계정 모델 목록 파일은 찾지 못했습니다.\n\n"
            if not why:
                messagebox.showinfo(APP, head + "안 되는 모델이 없거나 아직 확인하지 않았습니다.", parent=d)
                return
            messagebox.showinfo(APP, head + "이 계정에서 안 된 모델과, 연결 도구가 남긴 말입니다.\n(이 화면을 캡처해 보내 주시면 원인을 찾는 데 도움이 됩니다)\n\n" + "\n\n".join(
                "■ %s\n%s" % (next((k for k, v in table.items() if v == m), m).split(" (")[0], t) for m, t in why.items()), parent=d)

        def recheck(name):
            learn_models(name, ((settings.get("models") or {}).get(name) or {}).get("who") or "", True)
            messagebox.showinfo(APP, "모델을 다시 확인하고 있습니다. 몇 분 뒤 설정을 다시 열면 바뀐 목록이 나옵니다.", parent=d)
        if provider.get() == "ChatGPT":
            ttk.Label(d, text="ChatGPT 모델").grid(row=4, column=0, sticky="w")
            ttk.Combobox(d, textvariable=gpt, values=[k for k, v in GPT_MODELS.items() if not v or not known("ChatGPT") or v in known("ChatGPT")],
                         state="readonly", width=30).grid(row=4, column=1, padx=8, pady=4, sticky="w")
            gpt.trace_add("write", show)
            ttk.Label(d, text=model_note("ChatGPT") + "\nAstra는 결과가 가장 좋지만 시간이 더 걸립니다.",
                      style="Small.TLabel", justify="left").grid(row=5, column=0, columnspan=2, sticky="w", pady=(0, 8))
            fr = ttk.Frame(d)
            fr.grid(row=6, column=0, sticky="w")
            ttk.Button(fr, text="모델 다시 확인", command=lambda: recheck("ChatGPT")).pack(side="left")
            ttk.Button(fr, text="안 되는 이유 보기", command=lambda: reasons("ChatGPT")).pack(side="left", padx=6)
        if provider.get() == "Claude":
            ttk.Label(d, text="Claude 모델").grid(row=4, column=0, sticky="w")
            ttk.Combobox(d, textvariable=cla, values=[k for k, v in CLAUDE_MODELS.items() if not v or not known("Claude") or v in known("Claude")],
                         state="readonly", width=30).grid(row=4, column=1, padx=8, pady=4, sticky="w")
            ttk.Label(d, text=model_note("Claude") + "\n‘자동’은 빠르기에 맞춰 고르고, 계정에 없는 모델은 가장 가까운 모델로 바꿔 씁니다.\n"
                              "모델을 직접 고르면 활동안과 수업 제작에 모두 그 모델을 씁니다.",
                      style="Small.TLabel", justify="left").grid(row=5, column=0, columnspan=2, sticky="w", pady=(0, 8))
            fr = ttk.Frame(d)
            fr.grid(row=6, column=0, sticky="w")
            ttk.Button(fr, text="모델 다시 확인", command=lambda: recheck("Claude")).pack(side="left")
            ttk.Button(fr, text="안 되는 이유 보기", command=lambda: reasons("Claude")).pack(side="left", padx=6)
        if provider.get() == "Gemini":
            ttk.Label(d, text="Gemini 모델").grid(row=4, column=0, sticky="w")
            gem_box = ttk.Combobox(d, textvariable=gem, values=[AUTO] + list(gemini_cache), state="readonly", width=30)
            gem_box.grid(row=4, column=1, padx=8, pady=4, sticky="w")
            gem.trace_add("write", show)

            def read_models():
                found = gemini_models()
                if found:
                    gemini_cache[:] = found
                    gem_box.configure(values=[AUTO] + found)
                else:
                    messagebox.showinfo(APP, "Gemini 모델 목록을 읽지 못했어요. 계정 연결에서 Google 로그인을 완료한 뒤 다시 시도하세요.", parent=d)
            ttk.Button(d, text="Gemini 모델 목록 읽기", command=read_models).grid(row=5, column=1, sticky="w", padx=8, pady=(0, 8))

        def ok():
            settings["speed"] = speed.get()
            settings["gemini_model"] = "" if gem.get() == AUTO else gem.get()
            settings["gpt_model"] = GPT_MODELS.get(gpt.get(), gpt.get())
            settings["claude_model"] = CLAUDE_MODELS.get(cla.get(), "")
            try:
                settings["timeout_min"] = min(60, max(3, int(minutes.get())))
            except ValueError:
                settings["timeout_min"] = 15
            settings["auto_update"] = bool(auto.get())
            settings["parallel"] = PARALLEL.index(together.get()) + 1 if together.get() in PARALLEL else 2
            was = settings.get("look") == "classic"
            settings["look"] = "classic" if plain.get() else "cute"
            save_settings(settings)
            d.destroy()
            pump()       # 함께 만드는 수를 늘렸으면 줄 서 있던 수업을 바로 시작한다
            if was != bool(plain.get()):
                status.set("창 모양을 바꿨어요. 수업공방을 닫았다가 다시 열면 " + ("단순한 모양" if plain.get() else "아기자기한 모양") + "으로 보여요.")
        auto = tk.BooleanVar(value=bool(settings.get("auto_update", True)))
        ttk.Separator(d, orient="horizontal").grid(row=7, column=0, columnspan=2, sticky="we", pady=(12, 8))
        ttk.Checkbutton(d, text="새 버전이 나오면 자동으로 받기 (지금 버전 %s)" % VERSION, variable=auto).grid(row=8, column=0, columnspan=2, sticky="w")
        plain = tk.BooleanVar(value=settings.get("look") == "classic")
        ttk.Checkbutton(d, text="단순한 모양으로 보기 (창이 느리게 움직일 때 켜세요 · 다시 열면 바뀝니다)", variable=plain).grid(
            row=9, column=0, columnspan=2, sticky="w", pady=(4, 0))
        PARALLEL = ["1개씩 차례로", "2개 (권장)", "3개"]
        together = tk.StringVar(value=PARALLEL[run_limit() - 1])
        ttk.Separator(d, orient="horizontal").grid(row=10, column=0, columnspan=2, sticky="we", pady=(12, 8))
        ttk.Label(d, text="함께 만드는 수업 수").grid(row=11, column=0, sticky="w")
        ttk.Combobox(d, textvariable=together, values=PARALLEL, state="readonly", width=18).grid(row=11, column=1, padx=8, pady=4, sticky="w")
        ttk.Label(d, text="수업을 만드는 중에도 다른 수업을 또 만들 수 있어요. 이 수만큼 함께 만들고, 더 넣으면 줄 서서 기다립니다.\n"
                          "많이 함께 만들수록 AI 사용량 한도에 빨리 닿고, 수업 하나하나는 조금 느려질 수 있어요.",
                  style="Small.TLabel", justify="left").grid(row=12, column=0, columnspan=2, sticky="w")
        fr = ttk.Frame(d)
        fr.grid(row=13, column=0, columnspan=2, sticky="we", pady=(8, 0))

        def check_now():
            status.set("새 버전이 있는지 확인하는 중…")
            check_button.configure(text="확인하는 중… (곧 알려 드려요)")
            check_button.state(["disabled"])
            threading.Thread(target=check_update, args=("manual",), daemon=True).start()
        check_button = ttk.Button(fr, text="새 버전 확인", command=check_now)
        check_button.pack(side="left")
        ttk.Button(fr, text="문제 기록 폴더 열기", command=lambda: open_folder(ROOT)).pack(side="left", padx=6)
        ttk.Button(fr, text="완료", command=ok, style="Accent.TButton").pack(side="right")
        adapt(d, 1)

    settings_button = button(top, "⚙ 설정", speed_dialog, width=0, style="Head.TButton")
    settings_button.pack(side="right")
    def logout():
        if not account_free():
            return
        name = provider.get()
        if not messagebox.askyesno(APP, "%s 계정에서 로그아웃할까요?\n\n로그아웃한 뒤 ‘계정 연결’을 누르면 다른 계정으로 로그인할 수 있습니다.\n"
                                   "만든 수업 파일과 학생 설정은 지워지지 않습니다." % name
                                   + ("\n\n※ ChatGPT는 이 PC의 Codex 프로그램 로그인도 함께 풀립니다." if name == "ChatGPT" else "")):
            return

        def done(ok):
            check_connection()
            if not ok:
                status.set("로그아웃하지 못했습니다.")
                messagebox.showinfo(APP, "로그아웃이 되지 않았습니다." + ("\n‘계정 연결’로 열리는 창 안에서 /logout 을 입력해 보세요." if name == "Gemini" else ""))
                return
            (settings.get("models") or {}).pop(name, None)
            save_settings(settings)
            status.set("%s 계정에서 로그아웃했습니다." % name)
            if messagebox.askyesno(APP, "로그아웃했습니다. 지금 다른 계정으로 로그인할까요?\n\n"
                                   "※ 로그인 창은 인터넷 브라우저로 열립니다. 브라우저에 예전 계정이 로그인돼 있으면 그 계정으로 다시 연결되니,\n"
                                   "   먼저 브라우저에서 %s 사이트를 로그아웃하거나, 로그인 화면에서 다른 계정을 골라 주세요."
                                   % {"Claude": "claude.ai", "ChatGPT": "chatgpt.com", "Gemini": "Google"}[name]):
                login()
        busy(lambda: logout_account(name), done, "로그아웃하는 중…")

    logout_button = button(top, "로그아웃", logout, width=0, style="Head.TButton")
    logout_button.pack(side="right", padx=(0, 6))
    button(top, "계정 연결", login, width=0, style="Head.TButton").pack(side="right", padx=6)
    for name in ("Gemini", "ChatGPT", "Claude"):
        ttk.Radiobutton(top, text=name, value=name, variable=provider, style="Head.Seg.TRadiobutton", command=check_connection).pack(side="right", padx=1)
    tip_icon = None  # 새 작업 상태 띠에는 움직이는 아이콘이 없다
    if LOOK:         # 작업 상태는 부드러운 파란 띠에 남긴다
        tip = ttk.Frame(body, style="Tip.TFrame", padding=(LOOK.px(12), LOOK.px(7), LOOK.px(14), LOOK.px(9)))
        tip.pack(fill="x", pady=(0, 7))
        status_label = ttk.Label(tip, textvariable=status, style="Tip.TLabel", wraplength=800, justify="left")
        status_label.pack(side="left", fill="x", expand=True)
    else:
        status_label = ttk.Label(body, textvariable=status, style="Sub.TLabel", wraplength=880, justify="left")
        status_label.pack(anchor="w", fill="x", pady=(2, 8))
    wrap_now = [880]
    wrap_labels = [status_label]

    note_shown = [True, False, False]
    theme_style = ttk.Style(win)

    def rewrap(e):
        if e.widget is not body:
            return
        roomy = not side_on[0] and e.width >= 860 * zoom        # 좁은 창에서는 부제목을 숨겨 AI 고르기 단추가 밀려나지 않게 한다
        if roomy != note_shown[0]:
            note_shown[0] = roomy
            if roomy:
                brand_note.pack(side="left", padx=(10, 0), pady=(8, 0))
            else:
                brand_note.pack_forget()
        tight = e.width < 700 * zoom         # 더 좁으면 윗줄 단추의 여백도 줄인다
        if tight != note_shown[1]:
            note_shown[1] = tight
            theme_style.configure("Head.TButton", padding=LOOK.head_pad(tight) if LOOK else ((6, 5) if tight else (12, 5)))
            theme_style.configure("Head.Seg.TRadiobutton", padding=LOOK.seg_pad(tight) if LOOK else ((7, 5) if tight else (13, 5)))
            settings_button.configure(text="⚙" if tight else "⚙ 설정")
        narrow = e.width < 640 * zoom        # 아주 좁으면 카드를 한 줄로 세운다(오른쪽 카드가 아래로)
        if narrow != note_shown[2]:
            note_shown[2] = narrow
            try:
                left.grid_configure(columnspan=2 if narrow else 1, padx=0 if narrow else (0, 7))
                right.grid_configure(row=card_row + (1 if narrow else 0), column=0 if narrow else 1, columnspan=2 if narrow else 1,
                                     padx=0 if narrow else (7, 0), pady=(12, 0) if narrow else 0)
            except NameError:
                note_shown[2] = not narrow
        want = max(240, e.width - 60)
        if abs(want - wrap_now[0]) > 24:   # 크기가 눈에 띄게 바뀔 때만 다시 줄바꿈
            wrap_now[0] = want
            for w in wrap_labels:
                w.configure(wraplength=want - (LOOK.px(70) if LOOK and w is status_label else 0))
    body.bind("<Configure>", rewrap)

    # --- 화면 전환(탭): 수업 만들기 / 활동안
    page = tk.StringVar(value="main")
    tabs = ttk.Frame(body)
    tabs.pack(fill="x", pady=(0, 8))
    ttk.Radiobutton(tabs, text="① 수업 만들기", value="main", variable=page, style="Seg.TRadiobutton",
                    command=lambda: show_page()).pack(side="left", padx=(0, 4))
    tab_plan = ttk.Radiobutton(tabs, text="② 활동안", value="plan", variable=page, style="Seg.TRadiobutton", command=lambda: show_page())
    tab_plan.pack(side="left")
    tab_plan.state(["disabled"])
    nav_plan = None
    tab_note = tk.StringVar(value="활동안은 미리 보기를 누르면 여기에 생겨요.")
    ttk.Label(tabs, textvariable=tab_note, style="Small.TLabel").pack(side="left", padx=10)
    conn_label = ttk.Label(tabs, textvariable=connected, style="On.TLabel")
    conn_label.pack(side="right", padx=(4, 2))

    foot = ttk.Frame(body)
    foot.pack(side="bottom", fill="x", pady=(4, 0))
    pages = ttk.Frame(body)
    pages.pack(fill="both", expand=True)

    def scroll_area(parent):
        """보통은 그냥 틀에 놓고, 창이 내용보다 작을 때만 세로로 굴려 보게 바꾼다. (바깥 틀, 안쪽 틀)

        항상 캔버스에 넣어 두면 Windows에서 창을 움직이거나 크기를 바꿀 때 버벅이므로 필요할 때만 쓴다.
        """
        outer = ttk.Frame(parent)
        canvas = tk.Canvas(outer, background=BG, highlightthickness=0, borderwidth=0)
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        inner = ttk.Frame(parent)          # outer의 형제로 만들어 두 곳 어디에나 놓을 수 있게 한다
        state = {"scroll": None, "wid": None, "job": None, "size": None}

        def apply():
            state["job"] = None
            if not outer.winfo_ismapped():
                return
            need, h, w = inner.winfo_reqheight(), outer.winfo_height(), outer.winfo_width()
            if w < 2 or h < 2:
                return
            want = need > h + (4 if state["scroll"] else 16)
            if want != state["scroll"]:
                state["scroll"] = want
                if want:
                    inner.pack_forget()
                    sb.pack(side="right", fill="y")
                    canvas.pack(side="left", fill="both", expand=True)
                    state["wid"] = canvas.create_window(0, 0, window=inner, anchor="nw")
                    canvas.yview_moveto(0)
                else:
                    if state["wid"] is not None:
                        canvas.delete(state["wid"])
                        state["wid"] = None
                    canvas.pack_forget()
                    sb.pack_forget()
                    inner.pack(in_=outer, fill="both", expand=True)
                state["size"] = None
                inner.lift()
                outer.after_idle(apply)
                return
            if want:
                cw = max(50, w - sb.winfo_reqwidth())
                if state["size"] != (cw, need):
                    state["size"] = (cw, need)
                    canvas.itemconfigure(state["wid"], width=cw, height=need)
                    canvas.configure(scrollregion=(0, 0, cw, need))

        def later(event=None):
            if event is not None and event.widget not in (outer, inner):
                return
            if state["job"] is None:
                state["job"] = outer.after(60, apply)
        outer.bind("<Configure>", later)
        outer.bind("<Map>", later)
        inner.bind("<Configure>", later)

        def wheel(e):
            if not state["scroll"] or not outer.winfo_ismapped():
                return
            if isinstance(e.widget, (tk.Text, tk.Listbox)) or str(e.widget).startswith(".!toplevel"):
                return
            canvas.yview_scroll(-1 if (getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4) else 1, "units")
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            win.bind_all(seq, wheel, add="+")
        inner.pack(in_=outer, fill="both", expand=True)
        state["scroll"] = False
        return outer, inner

    main_page, cols = scroll_area(pages)
    plan_page = ttk.Frame(pages)
    primary_holder = []
    breadcrumb = tk.StringVar(value="작업 공간  /  새 수업") if LOOK else None

    def show_page(name=None):
        if name:
            page.set(name)
        main_page.pack_forget()
        plan_page.pack_forget()
        (plan_page if page.get() == "plan" else main_page).pack(fill="both", expand=True)
        if breadcrumb is not None:
            breadcrumb.set("작업 공간  /  활동안" if page.get() == "plan" else "작업 공간  /  새 수업")
        for b in primary_holder:  # 활동안 화면에서는 ‘미리 보기’ 대신 ‘수업 완성’ 단추를 쓴다
            if page.get() == "plan":
                b.pack_forget()
            elif LOOK:
                b.pack(side="right", fill="y")
            else:
                b.pack(side="left", fill="x", expand=True)

    show_page()

    # --- 알림: 소리, 작업 표시줄 깜빡임, 다른 일을 하고 있으면 화면 구석에 작은 알림
    def notify(title, msg):
        try:
            win.bell()
        except tk.TclError:
            pass
        focused = True
        try:
            focused = win.focus_displayof() is not None and win.state() != "iconic"
        except (KeyError, tk.TclError):
            pass
        if sys.platform == "win32":
            try:
                import ctypes

                class FLASHWINFO(ctypes.Structure):
                    _fields_ = [("cbSize", ctypes.c_uint), ("hwnd", ctypes.c_void_p), ("dwFlags", ctypes.c_uint),
                                ("uCount", ctypes.c_uint), ("dwTimeout", ctypes.c_uint)]
                hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
                info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 3 | 12, 0, 0)   # 창을 볼 때까지 깜빡임
                ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
            except Exception:
                pass
        if focused:
            return
        try:
            t = tk.Toplevel(win)
            t.overrideredirect(True)
            t.attributes("-topmost", True)
            frame = tk.Frame(t, background=THEME["accent"], padx=18, pady=12)
            frame.pack()
            parts = [tk.Label(frame, text="수업공방 · " + title, background=THEME["accent"], foreground="white", font=("맑은 고딕", 12, "bold")),
                     tk.Label(frame, text=msg + "\n여기를 누르면 열려요.", background=THEME["accent"], foreground="white",
                              font=("맑은 고딕", 10), justify="left")]
            for w in parts:
                w.pack(anchor="w")
            t.update_idletasks()
            t.geometry("+%d+%d" % (t.winfo_screenwidth() - t.winfo_reqwidth() - 24, t.winfo_screenheight() - t.winfo_reqheight() - 80))

            def open_app(_=None):
                if t.winfo_exists():
                    t.destroy()
                win.deiconify()
                win.lift()
                win.focus_force()
            for w in [t, frame] + parts:
                w.bind("<Button-1>", open_app)
            t.after(12000, lambda: t.winfo_exists() and t.destroy())
        except tk.TclError:
            pass
    card_row = 2 if LOOK else 0
    cols.columnconfigure(0, weight=1, uniform="c")
    cols.columnconfigure(1, weight=1, uniform="c")
    cols.rowconfigure(card_row, weight=1)
    if LOOK:
        hero = ttk.Frame(cols)
        hero.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, LOOK.px(11)))
        button(hero, "자료 없이 예시 수업 만들기", lambda: save_html(
            example_html(), "내장 예시 수업입니다. AI를 쓰지 않고 바로 만들었어요.", name="예시_교실분리배출"),
            style="TButton").pack(side="right", padx=(8, 0), pady=3)
        ttk.Label(hero, text="새 수업 만들기", style="Workspace.Title.TLabel").pack(anchor="w")
        ttk.Label(hero, text="자료를 넣고 우리 반에 맞는 활동안을 준비하세요.", style="Small.TLabel").pack(anchor="w")
        flow = ttk.Frame(cols)
        flow.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, LOOK.px(12)))
        for idx, label in enumerate(("자료", "대상·주제", "맞춤 설정", "학생")):
            flow.columnconfigure(idx, weight=1, uniform="flow")
            ttk.Label(flow, text="%02d   %s" % (idx + 1, label), style="First.Flow.TLabel" if not idx else "Flow.TLabel").grid(
                row=0, column=idx, sticky="ew", padx=(0, 6 if idx < 3 else 0))
    left, right = ttk.Frame(cols), ttk.Frame(cols)
    left.grid(row=card_row, column=0, sticky="nsew", padx=(0, 7))
    right.grid(row=card_row, column=1, sticky="nsew", padx=(7, 0))

    # --- 수업 자료
    box = card(left, "1", "수업 자료", "sky", "folder", fill="both", expand=True)
    hint = ttk.Label(box, text="교과서·PPT·활동지를 넣어 주세요. 한 차시 분량만 넣으면 더 빨라요.\n"
                               "PDF · PPTX · DOCX · 한글(HWP·HWPX) · 그림 · TXT", style="Card.Small.TLabel", justify="left")
    hint.pack(anchor="w")
    well, edge = rounded(box, "Well")
    well.pack(fill="both", expand=True, pady=8)
    listbox = tk.Listbox(well, height=3, font=("맑은 고딕", 11), selectmode="extended", background=THEME["field"], relief="flat",
                         **dict(dict(borderwidth=2 if LOOK else 8, highlightthickness=1, highlightbackground=THEME["line"], highlightcolor=THEME["accent"]), **edge),
                         selectbackground=THEME["soft_hover"], selectforeground=THEME["ink"], activestyle="none")
    listbox.pack(fill="both", expand=True)
    # 파일 놓는 곳은 작게 둔다(사용자 요청). 넣을 수 있는 파일 종류는 위의 작은 글로 옮겼다.
    empty = tk.Label(listbox, text="  여기에 파일을 놓거나 ‘자료 추가’를 눌러 주세요\n  캡처한 그림은 Ctrl+V로 바로 넣어요", background=THEME["field"],
                     image=icon("folder", THEME["field"]), compound="left", foreground=THEME["muted"], font=("맑은 고딕", 10), justify="left")
    empty.place(relx=0.5, rely=0.5, anchor="center")

    def add_files(paths):
        rejected = []
        for p in paths:
            p = Path(p)
            if p.suffix.lower() in (".txt", ".pdf", ".pptx", ".docx", ".hwpx", ".hwp") + IMAGE_EXT and p.is_file():
                if p not in files:
                    files.append(p)
                    listbox.insert("end", p.name)
            else:
                rejected.append(p.name)
        status.set("수업 자료 %d개" % len(files) + (" · 추가할 수 없는 파일: " + ", ".join(rejected) if rejected else ""))
        if files:
            empty.place_forget()
        if rejected:
            old = [n for n in rejected if n.lower().endswith((".ppt", ".doc", ".xls", ".xlsx", ".show", ".cell"))]
            messagebox.showinfo(APP, "넣을 수 없는 파일이 있습니다.\n\n" + "\n".join("· " + n for n in rejected[:8]) + "\n\n"
                                + ("옛 형식(.ppt, .doc) 파일은 그 프로그램에서 ‘다른 이름으로 저장’으로 PPTX·DOCX 또는 PDF로 바꿔 넣어 주세요.\n" if old else "")
                                + "넣을 수 있는 파일: PDF, PPTX, DOCX, HWP, HWPX, TXT, 그림(PNG·JPG 등)\n"
                                  "그 밖의 파일은 PDF로 저장하거나 화면을 캡처(Win+Shift+S)한 뒤 Ctrl+V로 넣으면 됩니다.")

    paste_dir = Path(tempfile.gettempdir()) / "lessonstudio-paste"

    def paste_files(event=None):
        """Ctrl+V: 캡처한 그림이나 복사한 파일을 수업 자료에 넣는다."""
        if event is not None and event.widget.winfo_class() in ("TEntry", "Entry", "Text", "TCombobox", "TSpinbox"):
            return None                      # 글을 쓰는 칸에서는 평소처럼 글 붙여넣기
        if page.get() != "main" or busy_since[0] or (event is not None and event.widget.winfo_toplevel() is not win):
            return None
        try:
            from PIL import ImageGrab
            got = ImageGrab.grabclipboard()
        except Exception:
            got = None
        if isinstance(got, list):            # 탐색기에서 복사한 파일
            add_files([p for p in got if isinstance(p, str)])
            return "break"
        if got is None:
            status.set("붙여넣을 그림이 없습니다. 화면을 캡처(Win+Shift+S)하거나 그림을 복사한 뒤 Ctrl+V를 눌러 주세요.")
            return "break"
        try:
            paste_dir.mkdir(parents=True, exist_ok=True)
            n = 1
            while (paste_dir / ("캡처_%s_%d.png" % (time.strftime("%m%d_%H%M%S"), n))).exists():
                n += 1
            target = paste_dir / ("캡처_%s_%d.png" % (time.strftime("%m%d_%H%M%S"), n))
            got.convert("RGB").save(target, "PNG")
            add_files([target])
            status.set("캡처한 그림을 수업 자료에 넣었습니다. (수업 자료 %d개)" % len(files))
        except Exception as exc:
            status.set("그림을 붙여넣지 못했습니다: %s" % exc)
        return "break"
    for seq in ("<Control-v>", "<Control-V>"):
        win.bind_all(seq, paste_files, add="+")
    listbox.bind("<Button-1>", lambda e: listbox.focus_set(), add="+")
    empty.bind("<Button-1>", lambda e: listbox.focus_set())

    def pick_files():
        add_files(filedialog.askopenfilenames(title="수업 자료", filetypes=[
            ("수업 자료", "*.pdf *.pptx *.docx *.hwpx *.hwp *.txt *.png *.jpg *.jpeg *.gif *.webp *.bmp"), ("모든 파일", "*.*")]))

    def remove_files():
        for i in reversed(listbox.curselection()):
            listbox.delete(i)
            del files[i]
        if not files:
            empty.place(relx=0.5, rely=0.5, anchor="center")

    def clear_files():
        if files and (len(files) < 3 or messagebox.askyesno(APP, "넣어 둔 자료 %d개를 목록에서 모두 뺄까요?\n(원래 파일은 지워지지 않습니다)" % len(files))):
            listbox.delete(0, "end")
            del files[:]
            empty.place(relx=0.5, rely=0.5, anchor="center")
            status.set("자료 목록을 비웠습니다. 다음 수업의 자료를 넣어 주세요.")
    listbox.bind("<Delete>", lambda e: remove_files())

    row = tk.Frame(box, background=THEME["card"])
    row.pack(fill="x")
    button(row, "＋ 자료 추가", pick_files, style="Card.TButton").pack(side="left")
    button(row, "선택 삭제", remove_files, style="Card.TButton").pack(side="left", padx=8)
    button(row, "모두 비우기", clear_files, style="Card.TButton").pack(side="left")

    # --- 대상·요청
    row = card(left, "2", "대상과 주제", "mint", "target", fill="x", pady=(12, 0))
    row.columnconfigure(1, weight=1)
    ttk.Label(row, text="과목 · 학년", style="Card.TLabel").grid(row=0, column=0, sticky="w")
    line = tk.Frame(row, background=THEME["card"])      # 과목과 학년을 한 줄에 둬서 카드가 화면에 다 들어오게 한다
    line.grid(row=0, column=1, sticky="we", padx=(10, 0))
    subject = tk.StringVar(value=settings.get("subject") or core.SUBJECT_AUTO)
    grade = tk.StringVar(value=core.grade_name(settings.get("grade")) or "초6")
    if grade.get() not in GRADES:
        grade.set("초6")
    # 학년은 두 단계로 고른다: 누르면 초등·중학교·고등학교·전공과만 나오고, 하나를 가리키면 옆에 학년이 나온다
    grade_menu = tk.Menu(win, tearoff=0, font=("맑은 고딕", 12))
    grade_btn = button(line, "", lambda: grade_menu.tk_popup(grade_btn.winfo_rootx(), grade_btn.winfo_rooty() + grade_btn.winfo_height()),
                       style="Card.TButton", width=8)
    for group, names in core.GRADE_GROUPS:
        sub = tk.Menu(grade_menu, tearoff=0, font=("맑은 고딕", 12))
        for name in names:
            sub.add_radiobutton(label="%s학년" % name[-1], value=name, variable=grade)
        grade_menu.add_cascade(label=group, menu=sub)
    grade.trace_add("write", lambda *a: grade_btn.configure(text=grade.get() + " ▾"))
    grade.set(grade.get())
    grade_btn.pack(side="right", padx=(6, 0))
    ttk.Combobox(line, textvariable=subject, values=[core.SUBJECT_AUTO] + list(core.SUBJECTS), width=8, style="Card.TCombobox").pack(
        side="left", fill="x", expand=True)
    ttk.Label(row, text="단원 · 차시", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=(8, 0))
    line = tk.Frame(row, background=THEME["card"])
    line.grid(row=2, column=1, sticky="w", padx=(10, 0), pady=(8, 0))
    unit, period = tk.StringVar(value=settings.get("unit") or ""), tk.StringVar()
    ttk.Entry(line, textvariable=unit, width=4, style="Card.TEntry").pack(side="left", padx=(0, 2))
    ttk.Label(line, text="단원", style="Card.TLabel").pack(side="left")
    ttk.Entry(line, textvariable=period, width=5, style="Card.TEntry").pack(side="left", padx=(8, 2))
    ttk.Label(line, text="차시", style="Card.TLabel").pack(side="left")
    name_hint = tk.StringVar()

    def show_name(*_):
        many = core.period_list(period.get())
        if many:
            name_hint.set("여러 차시: %s차시를 따로 %d개 파일로 한 번에 만들 수 있어요(자료를 넣고 만들기를 누르면 물어봅니다)."
                          % (", ".join(map(str, many)), len(many)))
        else:
            name_hint.set("파일 이름: " + core.lesson_filename(subject.get(), unit.get(), period.get(), request.get() or "내용")
                          + ".html   · 차시에 5-7처럼 적으면 여러 차시를 한 번에 만들어요")
    ttk.Label(row, text="주제·내용 (선택)", style="Card.TLabel").grid(row=3, column=0, sticky="w", pady=(8, 0))
    request = tk.StringVar()
    ttk.Entry(row, textvariable=request, style="Card.TEntry").grid(row=3, column=1, sticky="we", padx=(10, 0), pady=(8, 0))
    ttk.Label(row, text="영상 주소 (선택)", style="Card.TLabel").grid(row=4, column=0, sticky="w", pady=(8, 0))
    video = tk.StringVar()
    ttk.Entry(row, textvariable=video, style="Card.TEntry").grid(row=4, column=1, sticky="we", padx=(10, 0), pady=(8, 0))
    hints = [ttk.Label(row, text="https 주소를 넣으면 ‘영상 보기’ 단계가 생겨요(인터넷 필요).", style="Card.Small.TLabel", justify="left"),
             ttk.Label(row, textvariable=name_hint, style="Card.Small.TLabel", justify="left")]
    for i, h in enumerate(hints):
        h.grid(row=5 + i, column=0, columnspan=2, sticky="w", pady=(2, 0))
    hint_wrap = [0]

    def wrap_hints(e, row=row):
        if e.widget is row and abs(e.width - hint_wrap[0]) > 12:
            hint_wrap[0] = e.width
            for h in hints:
                h.configure(wraplength=max(160, e.width - 4))
    row.bind("<Configure>", wrap_hints)
    for v in (subject, unit, period, request):
        v.trace_add("write", show_name)
    show_name()

    def choose(title, table, auto, selected, key):
        d = tk.Toplevel(win)
        d.title(title)
        d.configure(background=BG, padx=18, pady=16)
        d.transient(win)
        d.grab_set()
        ttk.Label(d, text="여러 개 선택할 수 있어요. 비워 두면 교과서와 학생 특성에 맞춰 구성해요.", style="Small.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))
        marks = {}
        for i, name in enumerate(k for k in table if k != auto):
            marks[name] = tk.BooleanVar(value=name in selected)
            ttk.Checkbutton(d, text=name, variable=marks[name]).grid(row=1 + i // 3, column=i % 3, sticky="w", padx=6, pady=3)
        base = 2 + len(table) // 3
        ttk.Label(d, text="직접 작성 (선택)").grid(row=base, column=0, sticky="w", pady=(10, 0))
        text = tk.StringVar(value=custom[key])
        ttk.Entry(d, textvariable=text, width=60).grid(row=base + 1, column=0, columnspan=3, sticky="we")

        def reset():
            for v in marks.values():
                v.set(False)
            text.set("")

        def ok():
            selected[:] = [k for k, v in marks.items() if v.get()]
            custom[key] = text.get().strip()
            refresh()
            d.destroy()
        ttk.Button(d, text="선택 초기화", command=reset).grid(row=base + 2, column=0, sticky="w", pady=10)
        ttk.Button(d, text="완료", command=ok, style="Accent.TButton").grid(row=base + 2, column=2, sticky="e", pady=10)
        adapt(d, 0, 1, 2)

    row = card(right, "3", "수업 맞춤 (선택)", "lemon", "palette", fill="both", expand=True)
    act_button = button(row, "", lambda: choose("수업에 넣고 싶은 활동", PRESETS, AUTO_ACTIVITY, chosen_activities, "activity"),
                        style="Wide.Card.TButton")
    act_button.pack(fill="x")
    sup_button = button(row, "", lambda: choose("학생에게 맞는 조작·안내", SUPPORTS, AUTO_SUPPORT, chosen_supports, "support"),
                        style="Wide.Card.TButton")
    sup_button.pack(fill="x", pady=(6, 0))
    ttk.Label(row, text="꼭 넣고 싶은 내용 (직접 작성 · 가장 먼저 반영)", style="Card.TLabel").pack(anchor="w", pady=(8, 2))
    note, edge = rounded(row, "Note")
    note.pack(fill="both", expand=True)      # 줄어든 파일 놓는 곳 대신 이 칸이 남는 자리를 쓴다
    must_box = tk.Text(note, height=2, font=("맑은 고딕", 11), wrap="word", borderwidth=0, padx=4 if LOOK else 8, pady=2 if LOOK else 6, undo=True, **edge)
    must_box.pack(fill="both", expand=True)
    worksheet = tk.BooleanVar(value=False)
    ttk.Checkbutton(row, text="넣은 활동지를 그대로 화면으로 옮기기", variable=worksheet, style="Card.TCheckbutton").pack(anchor="w", pady=(4, 0))
    writing = tk.BooleanVar(value=bool(settings.get("writing", True)))
    ttk.Checkbutton(row, text="글씨 쓰기(따라쓰기) 활동 넣기", variable=writing, style="Card.TCheckbutton").pack(anchor="w", pady=(2, 0))

    # --- 학생·지침
    row = card(right, "4", "우리 반 학생", "lilac", "kids", fill="x", pady=(12, 0))
    student_label = tk.StringVar()

    def refresh():
        def count(sel, text):
            n = len(sel) + (1 if text else 0)
            return "  ·  %d개 선택" % n if n else "  ·  자동"
        act_button.configure(text="넣고 싶은 활동" + count(chosen_activities, custom["activity"]))
        sup_button.configure(text="학생에게 맞는 조작·안내" + count(chosen_supports, custom["support"]))
        try:
            n = len(load_profiles())
            student_label.set("%d명 등록 · 수업마다 자동 적용" % n if n else "처음 한 번 등록하면 다음 수업에도 적용됩니다.")
        except sqlite3.Error:
            student_label.set("학생 설정을 열어 저장 상태를 확인하세요.")

    def student_dialog():
        d = tk.Toplevel(win)
        d.title("우리 반 학생 설정")
        fit(d, 1010, 560)
        d.configure(background=BG, padx=18, pady=16)
        d.transient(win)
        d.grab_set()
        ttk.Label(d, text="이 PC의 Windows 사용자 계정에 저장돼요. AI에는 장애 특성과 관찰 글을 그대로 보내지 않고, ‘큰 그림이 필요함’ 같은 수업 지원 정보만 보냅니다.\n"
                          "이름은 보내지 않습니다. 원문이 꼭 필요한 수업은 첫 화면에서 그때만 고를 수 있어요.\n"
                          "개별화교육계획·평가자료 파일을 이 창에 끌어다 놓거나 ‘자료에서 가져오기’를 누르면, 어느 학생의 자료인지 고른 뒤 저장합니다.",
                  style="Small.TLabel", justify="left").pack(anchor="w")
        pane = ttk.Frame(d)
        pane.pack(fill="both", expand=True, pady=8)
        names = tk.Listbox(pane, width=18, font=("맑은 고딕", 11), exportselection=False, activestyle="none", borderwidth=6)
        names.pack(side="left", fill="y")
        form = ttk.Frame(pane, padding=(12, 0))
        form.pack(side="left", fill="both", expand=True)
        ttk.Label(form, text="이름 (선택 · AI로 보내지 않음)").pack(anchor="w")
        name = tk.StringVar()
        ttk.Entry(form, textvariable=name).pack(fill="x")
        ttk.Label(form, text="장애 특성 (선택 또는 직접 입력)").pack(anchor="w", pady=(8, 0))
        kind = tk.StringVar()
        ttk.Combobox(form, textvariable=kind, values=KINDS).pack(fill="x")
        ttk.Label(form, text="관찰한 특성 · 도움이 되는 참여 방법").pack(anchor="w", pady=(8, 0))
        note = tk.Text(form, height=8, font=("맑은 고딕", 11), wrap="word", borderwidth=0, padx=8, pady=6)
        note.pack(fill="both", expand=True)
        rows = []
        current = [None]
        orig = [("", "", "")]

        def form():
            return name.get().strip(), kind.get().strip(), note.get("1.0", "end").strip()

        def keep_edits():
            """고친 내용을 저장하지 않고 다른 학생을 고르거나 창을 닫을 때 저장할지 묻는다. 저장했으면 True."""
            now = form()
            if now == orig[0] or not (now[1] or now[2]):
                return False
            orig[0] = now
            if not messagebox.askyesno("학생 설정", "고친 내용을 아직 저장하지 않았습니다. 저장할까요?", parent=d):
                return False
            write_profile(current[0], now[1], now[2], now[0])
            refresh()
            return True

        def reload(select=None):
            rows[:] = load_profiles()
            names.delete(0, "end")
            for i, p in enumerate(rows, 1):
                names.insert("end", "학생 %d · %s" % (i, p["name"] or p["kind"] or "미지정"))
            target = next((i for i, p in enumerate(rows) if p["id"] == select), None)
            if target is not None:
                names.selection_set(target)
            show()

        def show(*_):
            sel = names.curselection()
            if keep_edits():
                reload(rows[sel[0]]["id"] if sel else None)
                return
            p = rows[sel[0]] if sel else {"id": None, "name": "", "kind": "", "observation": ""}
            current[0] = p["id"]
            name.set(p["name"])
            kind.set(p["kind"])
            note.delete("1.0", "end")
            note.insert("1.0", p["observation"])
            orig[0] = form()

        def new():
            names.selection_clear(0, "end")
            show()

        def save():
            k, o = kind.get().strip(), note.get("1.0", "end").strip()
            if not k and not o:
                messagebox.showinfo(APP, "장애 특성 또는 관찰 내용을 한 가지 입력하세요.", parent=d)
                return
            orig[0] = form()
            reload(write_profile(current[0], k, o, name.get()))
            refresh()

        def delete():
            if current[0] is not None and messagebox.askyesno("학생 삭제", "선택한 학생의 저장된 특성을 삭제할까요?", parent=d):
                orig[0] = form()
                delete_profile(current[0])
                reload()
                refresh()

        def import_files(files):
            files = [str(f) for f in files or ()]
            if not files:
                return
            if keep_edits():
                reload(current[0])
            items, problems = [], []
            for f in files:
                try:
                    if Path(f).suffix.lower() not in IMPORT_EXT:
                        raise ValueError("한글(HWP·HWPX), 워드(DOCX), 글(TXT) 파일만 가져올 수 있어요.")
                    n, k, o, cut = student_from_text(student_file_text(f), Path(f).stem)
                    if not o.strip():
                        raise ValueError("읽을 수 있는 글이 없어요. (그림으로 된 문서일 수 있어요)")
                    items.append({"file": Path(f).name, "name": n, "kind": k, "notes": o, "cut": cut, "choice": None})
                except Exception as error:
                    problems.append("%s: %s" % (Path(f).name, str(error)[:120] or "읽지 못했어요."))
            if problems:
                messagebox.showinfo("자료에서 가져오기", "가져오지 못한 파일\n" + "\n".join(problems), parent=d)
            if items:
                choose_students(items)

        def choose_students(items):
            """읽은 자료마다 기존 학생에 더하기 / 새 학생 / 빼기를 교사가 고른다. 고르기 전에는 저장하지 않는다."""
            roster = load_profiles()
            w = tk.Toplevel(d)
            w.title("누구의 자료인지 고르기")
            fit(w, 860, 580)
            w.configure(background=BG, padx=18, pady=16)
            w.transient(d)
            w.grab_set()
            ttk.Label(w, text="자료마다 어떻게 할지 골라 주세요. 프로그램이 대신 짝짓지 않습니다.\n"
                              "전화번호·주소·보호자 줄은 뺐고, 긴 자료는 앞부분 %d자까지만 읽었어요." % IMPORT_MAX,
                      style="Small.TLabel", justify="left").pack(anchor="w")
            foot2 = ttk.Frame(w)
            foot2.pack(side="bottom", fill="x", pady=(8, 0))
            table = ttk.Treeview(w, columns=("file", "name", "todo"), show="headings", height=6, selectmode="browse")
            for key, title, width in (("file", "자료", 270), ("name", "자료 속 이름", 110), ("todo", "어떻게 할까요", 400)):
                table.heading(key, text=title)
                table.column(key, width=int(width * zoom))
            table.pack(fill="x", pady=8)
            hint = tk.StringVar()
            ttk.Label(w, textvariable=hint, style="Small.TLabel", justify="left").pack(anchor="w")
            how = tk.StringVar()
            opts = ttk.Frame(w)
            opts.pack(fill="x", pady=(4, 8))
            who = ttk.Combobox(opts, state="readonly", values=[
                "학생 %d · %s%s" % (i, p["name"] or "이름 없음", " · " + " ".join((p["kind"] + " " + p["observation"]).split())[:34])
                for i, p in enumerate(roster, 1)])
            link = ttk.Radiobutton(opts, text="이미 있는 학생에 더하기", variable=how, value="link")
            link.grid(row=0, column=0, sticky="w")
            who.grid(row=0, column=1, sticky="we", padx=(8, 0))
            ttk.Radiobutton(opts, text="새 학생으로 만들기", variable=how, value="new").grid(row=1, column=0, sticky="w", pady=2)
            ttk.Radiobutton(opts, text="가져오지 않기", variable=how, value="skip").grid(row=2, column=0, sticky="w")
            opts.columnconfigure(1, weight=1)
            if not roster:
                link.state(["disabled"])
                who.state(["disabled"])
            preview = tk.Text(w, height=6, font=("맑은 고딕", 10), wrap="word", borderwidth=0, padx=8, pady=6, state="disabled")
            preview.pack(fill="both", expand=True)
            at = [0]

            def todo(r):
                c = r["choice"]
                if isinstance(c, int):
                    i = next(i for i, p in enumerate(roster) if p["id"] == c)
                    return "학생 %d · %s에 더하기" % (i + 1, roster[i]["name"] or "이름 없음")
                return {"new": "새 학생으로 만들기", "skip": "가져오지 않기"}.get(c, "← 골라 주세요")

            def paint(i):
                r = items[i]
                table.item(str(i), values=(r["file"], r["name"] or "(못 찾음)", todo(r)))

            def pick(*_):
                at[0] = i = int(table.selection()[0])
                r, c = items[i], items[i]["choice"]
                how.set("link" if isinstance(c, int) else c or "")
                who.set("")
                if isinstance(c, int):
                    who.current(next(k for k, p in enumerate(roster) if p["id"] == c))
                same = [k for k, p in enumerate(roster, 1) if r["name"] and p["name"] == r["name"]]
                hint.set("참고: 이름이 같은 학생이 있어요 (%s). 같은 학생이 맞는지 확인하고 골라 주세요." % ", ".join("학생 %d" % k for k in same) if same
                         else "이름이 같은 학생은 없어요. 이름 없이 등록한 학생일 수도 있으니 확인하고 골라 주세요." if roster else "아직 등록한 학생이 없어요.")
                preview.configure(state="normal")
                preview.delete("1.0", "end")
                preview.insert("1.0", ("장애 특성: %s\n\n" % r["kind"] if r["kind"] else "") + r["notes"])
                preview.configure(state="disabled")

            def chosen(*_):
                r = items[at[0]]
                if how.get() == "link":
                    r["choice"] = roster[who.current()]["id"] if who.current() >= 0 else None
                else:
                    who.set("")
                    r["choice"] = how.get() or None
                paint(at[0])

            def chosen_who(*_):
                how.set("link")
                chosen()

            def finish():
                waiting = [i for i, r in enumerate(items) if r["choice"] is None]
                if waiting:
                    table.selection_set(str(waiting[0]))
                    table.see(str(waiting[0]))
                    messagebox.showinfo(APP, "아직 고르지 않은 자료가 %d개 있어요.\n자료마다 기존 학생 · 새 학생 · 가져오지 않기 중 하나를 골라 주세요." % len(waiting), parent=w)
                    return
                names_of = {p["id"]: p["name"] for p in roster}
                odd = ["· %s의 ‘%s’ → 등록된 ‘%s’" % (r["file"], r["name"], names_of[r["choice"]]) for r in items
                       if isinstance(r["choice"], int) and r["name"] and names_of[r["choice"]] and r["name"] != names_of[r["choice"]]]
                if odd and not messagebox.askyesno(APP, "이름이 서로 다른 학생에 더하려고 해요.\n\n" + "\n".join(odd) + "\n\n같은 학생이 맞나요?", parent=w):
                    return
                fresh = [r["name"] for r in items if r["choice"] == "new" and r["name"]]
                twice = sorted({n for n in fresh if fresh.count(n) > 1 or n in names_of.values()})
                if twice and not messagebox.askyesno(APP, "이름이 같은 학생이 따로 하나 더 생겨요: %s\n\n서로 다른 학생이 맞나요?" % ", ".join(twice), parent=w):
                    return
                try:
                    saved = apply_import(items)
                except (ValueError, sqlite3.Error) as exc:
                    messagebox.showerror(APP, "저장하지 못했어요. 바뀐 내용은 없습니다.\n\n%s" % exc, parent=w)
                    return
                leave()
                if saved:
                    reload(saved[-1])
                    refresh()
                    messagebox.showinfo("자료에서 가져오기", "학생 %d명의 자료를 저장했어요.\n수업과 관계없는 부분은 지운 뒤 ‘저장’을 눌러 주세요." % len(saved), parent=d)

            def leave():
                w.destroy()
                d.grab_set()
            for i in range(len(items)):
                table.insert("", "end", iid=str(i))
                paint(i)
            table.bind("<<TreeviewSelect>>", pick)
            who.bind("<<ComboboxSelected>>", chosen_who)
            how_boxes = [c for c in opts.winfo_children() if isinstance(c, ttk.Radiobutton)]
            for c in how_boxes:
                c.configure(command=chosen)
            table.selection_set("0")
            w.protocol("WM_DELETE_WINDOW", leave)
            ttk.Button(foot2, text="고른 대로 저장", command=finish, style="Accent.TButton").pack(side="right")
            ttk.Button(foot2, text="취소", command=leave).pack(side="right", padx=6)

        def pick_import():
            import_files(filedialog.askopenfilenames(parent=d, title="학생 자료 (개별화교육계획·평가자료)", filetypes=[
                ("학생 자료", "*.hwp *.hwpx *.docx *.txt"), ("모든 파일", "*.*")]))

        def tidy():
            if current[0] is None:
                messagebox.showinfo(APP, "먼저 왼쪽에서 학생을 고르세요.", parent=d)
                return
            kept, cut = clean_admin(note.get("1.0", "end").strip())
            if not cut:
                messagebox.showinfo("행정 문구 정리", "정리할 승인·결재 문구가 없어요.", parent=d)
                return
            if messagebox.askyesno("행정 문구 정리", "아래와 같은 승인 문장·직책 줄만 삭제할까요?\n\n" + "\n".join(cut[:12])
                                   + ("\n… 외 %d줄" % (len(cut) - 12) if len(cut) > 12 else ""), parent=d):
                note.delete("1.0", "end")
                note.insert("1.0", kept)
                save()
        names.bind("<<ListboxSelect>>", show)
        bar2 = ttk.Frame(d)
        bar2.pack(fill="x")
        ttk.Button(bar2, text="＋ 학생 추가", command=new).pack(side="left")
        ttk.Button(bar2, text="자료에서 가져오기", command=pick_import).pack(side="left", padx=(6, 0))
        ttk.Button(bar2, text="행정 문구 정리", command=tidy).pack(side="left", padx=(6, 0))
        ttk.Button(bar2, text="선택 학생 삭제", command=delete).pack(side="left", padx=6)
        d.update_idletasks()
        for target in (names, note):
            enable_drop(target, import_files)
        def close():
            keep_edits()
            d.destroy()
        d.protocol("WM_DELETE_WINDOW", close)
        ttk.Button(bar2, text="완료", command=close, style="Accent.TButton").pack(side="right")
        ttk.Button(bar2, text="저장", command=save).pack(side="right", padx=6)
        reload()

    send_raw = tk.BooleanVar(value=False)      # 설정에 저장하지 않는다. 수업을 만들 때마다 다시 골라야 한다

    def preview_students(payload, raw, ask_first=False, lessons=1):
        """AI에 보낼 학생 정보를 그대로 보여 준다. ask_first면 'raw'(보내기) / 'safe'(원문 빼기) / None(취소)을 돌려준다."""
        d = tk.Toplevel(win)
        d.title("AI에 보낼 학생 정보")
        fit(d, 700, 520)
        d.configure(background=BG, padx=18, pady=16)
        d.transient(win)
        d.grab_set()
        answer = [None]
        head = ("장애 특성과 관찰 글의 원문이 아래 그대로 AI에 전달됩니다.\n등록한 이름과 연락처는 가렸지만, 다른 사람 이름이나 학교 이름이 남아 있지 않은지 읽어 봐 주세요."
                if raw else "원문 대신 아래의 수업 지원 정보만 AI에 전달됩니다. 관찰 글에서 이 PC가 골라낸 것이에요.")
        ttk.Label(d, text=head + "\n활동안을 짤 때와 수업을 완성할 때 똑같이 이 내용만 보냅니다."
                  + (" (이번에 만드는 수업 %d개 모두)" % lessons if lessons > 1 else ""), style="Small.TLabel", justify="left").pack(anchor="w")

        def pick(value):
            answer[0] = value
            d.destroy()
        line = ttk.Frame(d)
        line.pack(side="bottom", fill="x", pady=(8, 0))
        if ask_first:
            ttk.Button(line, text="이 원문을 보내기", command=lambda: pick("raw")).pack(side="right")
            ttk.Button(line, text="원문 빼고 만들기", command=lambda: pick("safe"), style="Accent.TButton").pack(side="right", padx=6)
            ttk.Button(line, text="취소", command=d.destroy).pack(side="right")
        else:
            ttk.Button(line, text="닫기", command=d.destroy, style="Accent.TButton").pack(side="right")
        t = tk.Text(d, wrap="word", font=("맑은 고딕", 11), padx=12, pady=10, borderwidth=0, spacing1=2)
        t.pack(fill="both", expand=True, pady=(8, 0))
        t.insert("1.0", students_preview(payload))
        t.configure(state="disabled")
        win.wait_window(d)
        return answer[0]

    def students_to_send(profiles, lessons=1):
        """이번 수업에 쓸 학생 정보. 원문을 골랐으면 미리보기에서 한 번 더 확인한다. 취소하면 None."""
        safe = profiles_for_ai(profiles)
        if not send_raw.get() or not safe:
            return safe
        payload = profiles_for_ai(profiles, raw=True)
        answer = preview_students(payload, True, True, lessons)
        if answer is None:
            return None
        send_raw.set(False)      # 다음 수업은 다시 기본(지원 정보만)
        return payload if answer == "raw" else safe

    def show_students():
        try:
            preview_students(profiles_for_ai(load_profiles(), send_raw.get()), send_raw.get())
        except sqlite3.Error:
            messagebox.showinfo(APP, "학생 설정을 열어 저장 상태를 확인하세요.")

    def show_rules():
        d = tk.Toplevel(win)
        d.title("항상 적용되는 기본 제작 지침")
        fit(d, 720, 520)
        t = tk.Text(d, wrap="word", font=("맑은 고딕", 11), padx=16, pady=12, borderwidth=0, spacing1=2)
        t.pack(fill="both", expand=True)
        t.insert("1.0", resource("teaching.txt").read_text(encoding="utf-8-sig"))
        t.configure(state="disabled")

    ttk.Label(row, textvariable=student_label, style="Card.Small.TLabel").pack(anchor="w", pady=(0, 5))
    line = tk.Frame(row, background=THEME["card"])
    line.pack(fill="x")
    button(line, "학생 설정", student_dialog, style="Card.TButton").pack(side="left")
    button(line, "AI에 보낼 내용", show_students, style="Card.TButton").pack(side="left", padx=8)
    button(line, "기본 지침", show_rules, style="Card.TButton").pack(side="left")
    ttk.Checkbutton(row, text="이번 수업만 관찰 원문도 보내기 (미리보기 후)", variable=send_raw, style="Card.TCheckbutton").pack(anchor="w", pady=(6, 0))

    # --- 만들고 있는 수업(작업마다 한 줄: 진행·그만두기·활동안 보기·저장). 만드는 수업이 있을 때만 보인다
    task_panel = ttk.Frame(foot)
    line = ttk.Frame(task_panel)
    line.pack(fill="x")
    ttk.Label(line, text="만들고 있는 수업", font=("맑은 고딕", 11, "bold")).pack(side="left")
    task_note = tk.StringVar()
    ttk.Label(line, textvariable=task_note, style="Small.TLabel").pack(side="left", padx=10)
    task_rows = ttk.Frame(task_panel)
    task_rows.pack(fill="x")
    theme_style.configure("Row.TButton", padding=(9, 4), font=("맑은 고딕", 10))

    # --- 진행 표시
    row = progress_row = ttk.Frame(foot)
    row.pack(fill="x")
    detail = tk.StringVar()
    ttk.Label(row, textvariable=detail, style="Small.TLabel").pack(side="left")
    elapsed = tk.StringVar()
    ttk.Label(row, textvariable=elapsed, style="Small.TLabel").pack(side="right")
    bar = ttk.Progressbar(foot, mode="determinate", style="Thin.Horizontal.TProgressbar")
    bar.pack(fill="x", pady=(3, 8))
    row = ttk.Frame(foot, style="Footer.TFrame", padding=(LOOK.px(9), LOOK.px(5), LOOK.px(9), LOOK.px(6))) if LOOK else ttk.Frame(foot)
    row.pack(fill="x")
    cancel_button = ttk.Button(row, text="취소", command=lambda: cancel_all())
    cancel_button.pack(side="right", padx=(8, 0), fill="y")
    cancel_button.state(["disabled"])
    body_for_primary = row

    # --- 만들기
    def save_html(html, summary, guide="", name=""):
        folder = settings.get("save_dir") or ""
        path = filedialog.asksaveasfilename(title="수업 파일", defaultextension=".html", initialfile=(name or "수업") + ".html",
                                            filetypes=[("수업 파일", "*.html")], **({"initialdir": folder} if folder and os.path.isdir(folder) else {}))
        if not path:
            status.set("저장하지 않았습니다. 만든 수업은 보관해 두었으니 아래 ‘만든 수업 보관함’에서 언제든 다시 저장할 수 있어요.")
            return False
        try:
            Path(path).write_text(html, encoding="utf-8")
        except OSError as exc:
            messagebox.showerror(APP, "이 위치에 저장하지 못했습니다. 다른 폴더(예: 바탕 화면, 문서)를 골라 주세요.\n\n%s\n\n"
                                      "만든 수업은 보관해 두었으니 ‘만든 수업 보관함’에서 다시 저장할 수 있어요." % exc)
            status.set("저장하지 못했습니다. ‘만든 수업 보관함’에서 다른 곳에 저장해 주세요.")
            return False
        settings["save_dir"] = str(Path(path).parent)
        save_settings(settings)
        if guide:
            try:
                Path(path).with_name(Path(path).stem + "_교사용 안내.txt").write_text(
                    "활동별 맞춤 학생 (교사용 · 학생 화면에는 나오지 않습니다)\n"
                    "맞지 않는 학생은 '다음'으로 넘기거나 위쪽 '도움' 단계를 바꿔 주세요.\n\n" + guide + "\n", encoding="utf-8")
                summary += "\n\n활동별 맞춤 학생(같은 폴더의 ‘교사용 안내’ 파일에도 저장):\n" + guide
            except OSError:
                pass
        status.set("저장 완료 · 같은 파일을 태블릿에서도 열 수 있습니다. " + summary.split("\n")[0])
        if messagebox.askyesno(APP, "저장했습니다.\n%s\n\n지금 열어 볼까요?" % summary):
            webbrowser.open(Path(path).as_uri())
        return True

    def adapt(d, *columns):
        """격자로 짠 창: 창을 늘리면 내용도 따라 늘고, 내용이 가려질 만큼은 줄지 않게 한다."""
        for c in columns:
            d.columnconfigure(c, weight=1)
        d.update_idletasks()
        sw, sh = d.winfo_screenwidth(), d.winfo_screenheight()
        w, h = min(d.winfo_reqwidth(), sw - 40), min(d.winfo_reqheight(), sh - 110)
        d.minsize(min(w, 360), min(h, 240))
        d.geometry("%dx%d+%d+%d" % (w, h, max(0, (sw - w) // 2), max(0, (sh - 70 - h) // 2)))
        d.resizable(True, True)

    def fit(d, w, h):
        """창 크기를 화면 배율에 맞추고, 화면보다 크지 않게 해서 가운데 위쪽에 놓는다."""
        sw, sh = d.winfo_screenwidth(), d.winfo_screenheight()
        w, h = min(int(w * zoom), sw - 40), min(int(h * zoom), sh - 110)
        d.geometry("%dx%d+%d+%d" % (w, h, max(0, (sw - w) // 2), max(0, (sh - 70 - h) // 2)))
        d.minsize(min(w, 420), min(h, 300))
        d.resizable(True, True)

    LAST_HTML, LAST_GUIDE = ROOT / "last_lesson.html", ROOT / "last_guide.txt"

    LAST_NAME = ROOT / "last_name.txt"

    def keep_last(html, guide, name=""):
        """만든 수업을 보관한다. 저장 창을 실수로 닫아도 다시 만들 필요가 없게."""
        try:
            LAST_HTML.write_text(html, encoding="utf-8")
            LAST_GUIDE.write_text(guide or "", encoding="utf-8")
            LAST_NAME.write_text(name or "", encoding="utf-8")
        except OSError:
            pass
        archive_add(html, guide, name)

    def archive_dialog():
        """최근에 만든 수업 목록. 저장 창을 닫았거나 파일을 잃어버렸을 때 다시 꺼낸다."""
        items = archive_list()
        if not items:
            messagebox.showinfo(APP, "보관된 수업이 없습니다.\n수업을 만들면 최근 15개가 여기에 자동으로 보관됩니다.")
            return
        d = tk.Toplevel(win)
        d.title("만든 수업 보관함")
        fit(d, 680, 440)
        d.configure(background=BG, padx=18, pady=16)
        d.transient(win)
        d.grab_set()
        ttk.Label(d, text="최근에 만든 수업입니다(최대 15개, 이 PC에만 보관). 저장 창을 닫았거나 파일을 잃어버렸을 때 여기서 다시 꺼낼 수 있어요.",
                  style="Small.TLabel", justify="left", wraplength=int(640 * zoom)).pack(anchor="w")
        row = ttk.Frame(d)
        row.pack(side="bottom", fill="x", pady=(8, 0))
        lb = tk.Listbox(d, font=("맑은 고딕", 11), exportselection=False, activestyle="none", relief="flat", borderwidth=6,
                        highlightthickness=1, highlightbackground=THEME["line"], selectbackground=THEME["soft_hover"],
                        selectforeground=THEME["ink"])
        lb.pack(fill="both", expand=True, pady=(8, 0))

        def fill():
            items[:] = archive_list()
            lb.delete(0, "end")
            for text, _, _ in items:
                lb.insert("end", text)
            if items:
                lb.selection_set(0)

        def picked():
            sel = lb.curselection()
            return items[sel[0]] if sel else None

        def save():
            it = picked()
            if not it:
                return
            try:
                html = it[2].read_text(encoding="utf-8")
                guide = it[2].with_suffix(".txt").read_text(encoding="utf-8") if it[2].with_suffix(".txt").exists() else ""
            except OSError as exc:
                messagebox.showinfo(APP, "보관된 수업을 읽지 못했습니다.\n%s" % exc, parent=d)
                return
            d.destroy()
            save_html(html, "보관함에서 꺼낸 수업입니다.", guide, it[1])

        def view(*_):
            it = picked()
            if it:
                webbrowser.open(it[2].as_uri())

        def remove():
            it = picked()
            if it and messagebox.askyesno(APP, "보관함에서 이 수업을 지울까요?\n(따로 저장해 둔 수업 파일은 지워지지 않습니다)\n\n" + it[0], parent=d):
                for f in (it[2], it[2].with_suffix(".txt")):
                    try:
                        f.unlink()
                    except OSError:
                        pass
                fill()
                if not items:
                    last_button.state(["disabled"])
                    d.destroy()
        ttk.Button(row, text="다른 곳에 저장", command=save).pack(side="left")
        ttk.Button(row, text="열어 보기", command=view).pack(side="left", padx=6)
        ttk.Button(row, text="보관함에서 지우기", command=remove).pack(side="left")
        ttk.Button(row, text="닫기", command=d.destroy).pack(side="right")
        lb.bind("<Double-Button-1>", view)
        fill()

    if LAST_HTML.exists() and not archive_list():     # 예전 버전에서 보관해 둔 마지막 수업을 보관함으로 옮긴다
        try:
            archive_add(LAST_HTML.read_text(encoding="utf-8"), LAST_GUIDE.read_text(encoding="utf-8") if LAST_GUIDE.exists() else "",
                        LAST_NAME.read_text(encoding="utf-8").strip() if LAST_NAME.exists() else "")
        except OSError:
            pass

    # --- 활동안 화면(탭). 다른 탭으로 가도 내용이 남아 있다.
    current = {}         # 지금 활동안 화면에 보이는 수업: current["task"]
    plan_title = tk.StringVar()
    ttk.Label(plan_page, textvariable=plan_title, font=("맑은 고딕", 11, "bold")).pack(anchor="w")
    plan_hint = ttk.Label(plan_page, style="Small.TLabel", justify="left", wraplength=880,
                          text="완성 전 활동안입니다. 아래 글을 바로 고칠 수 있어요: 줄을 지우면 그 활동이 빠지고, 글을 고치거나 줄 순서를 바꾸면 그대로 반영됩니다. "
                               "‘① 수업 만들기’로 돌아가도 이 내용은 남아 있어요.\n"
                               "모두 지우고 원하는 수업을 자유롭게 적으면(예: 색칠하고, 티셔츠에 붙이고, 발표하기) 기본 짜임 없이 적은 그대로 만들어요.")
    plan_hint.pack(anchor="w")
    wrap_labels.append(plan_hint)
    lower = ttk.Frame(plan_page)
    lower.pack(side="bottom", fill="x")
    upper = ttk.Frame(plan_page)
    upper.pack(side="top", fill="both", expand=True, pady=(4, 0))
    paper, edge = rounded(upper, "Paper")
    paper.pack(fill="both", expand=True)
    plan_bar = ttk.Scrollbar(paper, orient="vertical")
    plan_bar.pack(side="right", fill="y")
    plan_box = tk.Text(paper, wrap="word", font=("맑은 고딕", 11), height=5, padx=12, pady=10, yscrollcommand=plan_bar.set,
                       borderwidth=0, background="white", undo=True, maxundo=200, **edge)
    plan_box.pack(side="left", fill="both", expand=True)
    plan_bar.configure(command=plan_box.yview)
    plan_box.configure(state="disabled")
    ttk.Label(lower, text="더 바라는 점 (여러 개 고를 수 있어요 · 아래 칸에 직접 적어도 됩니다)").pack(anchor="w", pady=(8, 2))
    picks = {}
    grid = ttk.Frame(lower)
    grid.pack(fill="x")
    for i, r in enumerate(REVISIONS[1:]):
        grid.columnconfigure(i % 2, weight=1)
        picks[r] = tk.BooleanVar(value=False)
        ttk.Checkbutton(grid, text=r, variable=picks[r]).grid(row=i // 2, column=i % 2, sticky="w", padx=4, pady=2)
    typed = tk.StringVar()
    ttk.Entry(lower, textvariable=typed).pack(fill="x", pady=6)

    def plan_edited():
        t = current.get("task")
        return bool(t) and plan_box.get("1.0", "end").strip() != (t.shown or "").strip()

    def keep_view():
        """활동안 화면에서 고친 글과 고른 것을 그 수업에 적어 둔다(다른 수업의 활동안을 보고 와도 남아 있게)."""
        t = current.get("task")
        if t and t in tasks and t.plan:
            t.text = plan_box.get("1.0", "end").rstrip("\n")
            t.wishes = {r for r, v in picks.items() if v.get()}
            t.typed = typed.get()

    def view(t, show=True):
        """수업 t의 활동안을 활동안 화면에 보여 준다."""
        if current.get("task") is not t:
            keep_view()
            current["task"] = t
            fill_plan(t.shown if t.text is None else t.text)
            for r, v in picks.items():
                v.set(r in t.wishes)
            typed.set(t.typed)
        tab_plan.state(["!disabled"])
        if nav_plan is not None:
            nav_plan.state(["!disabled"])
        tab_note.set("활동안 준비됨 · " + t.ready_at)
        sync_view()
        if show:
            show_page("plan")

    def clear_view():
        current["task"] = None
        fill_plan("")
        tab_plan.state(["disabled"])
        if nav_plan is not None:
            nav_plan.state(["disabled"])
        tab_note.set("활동안은 미리 보기를 누르면 여기에 생겨요.")
        sync_view()
        if page.get() == "plan":
            show_page("main")

    def sync_view():
        """활동안 화면의 제목·단추를 보고 있는 수업의 상태에 맞춘다. 만드는 중인 수업의 활동안은 고칠 수 없다."""
        t = current.get("task")
        making = bool(t) and t.state in ("run", "wait")
        words = ""
        if t:
            words = "%d. %s" % (t.no, t.title) + (" · 지금 이 수업을 만드는 중이에요 (그동안 ‘① 수업 만들기’에서 다른 수업을 만들 수 있어요)" if making
                                                   else (" · 수업 완성됨" if t.state == "done" else ""))
        if plan_title.get() != words:
            plan_title.set(words)
        go_button.state(["disabled"] if (making or not t or busy_since[0]) else ["!disabled"])
        plan_box.configure(state="disabled" if (making or not t) else "normal")

    def go():
        t = current.get("task")
        if not t or not t.plan or t.state in ("run", "wait"):
            return
        job, plan = t.job, t.plan
        known = {p["name"] for p in job.roster}      # 활동안을 받은 뒤 등록한 학생 이름도 가린다
        profiles = job.roster + [p for p in load_profiles() if p["name"] not in known]
        edited, free = plan_edited(), ""
        if edited and core.looks_free(plan_box.get("1.0", "end")):
            # 활동안을 지우고 요청만 적었으면, 기본 수업 짜임 없이 그 요청대로만 만든다
            if not messagebox.askyesno(APP, "활동안을 지우고 직접 적으신 내용이 있어요.\n\n기본 수업 짜임(도입·전개·정리·퀴즈) 없이, "
                                            "적으신 요청대로만 만들까요?\n\n‘아니요’를 누르면 돌아가서 고칠 수 있어요."):
                return
            free = mask_names(plan_box.get("1.0", "end").strip(), profiles)
        elif edited:    # 교사가 활동안 글을 직접 고쳤으면 그 글을 활동안으로 쓴다
            try:
                plan = plan_from_text(mask_names(plan_box.get("1.0", "end"), profiles), plan)
            except ValueError as exc:
                messagebox.showinfo(APP, "고친 활동안을 읽지 못했습니다.\n\n%s\n\n"
                                         "고치기 어려우면 ‘처음 활동안으로 되돌리기’를 눌러 원래 글로 돌아갈 수 있어요." % exc)
                return
        wishes = [r for r, v in picks.items() if v.get()] + ([typed.get().strip()] if typed.get().strip() else [])
        feedback = " / ".join(wishes)
        if edited and not free:
            feedback = PLAN_EDIT_NOTE + ((" 추가 요청: " + feedback) if feedback else "")
        feedback = mask_names(feedback, profiles)
        report = (["활동안 대신 적으신 요청대로 만듦(기본 수업 짜임 없이)"] if free else
                  ["교사가 고친 활동안대로 만듦(전개 활동 %d개)" % len(plan["activities"])] if edited else [])
        keep_view()

        def work():
            job.report = list(report)
            job.times = {k: v for k, v in job.times.items() if k == "활동안"}
            t.models = {k: v for k, v in t.models.items() if k == "활동안"}
            lesson, js, css = job.build(plan, feedback, free)
            html = job.html(lesson, js, css)
            guide = unmask_names(core.teacher_guide(lesson), job.roster) if job.profiles else ""
            name = core.lesson_filename(job.subject, job.unit, job.period, job.content or lesson.get("title"))
            with file_lock:
                keep_last(html, guide, name)
                save_history(plan)
                log_timing(t.provider, t.opts["speed"], job.times, len(job.pictures), len(job.chosen(plan)))
            return html, guide, name

        def done(result):
            html, guide, name = result
            total = sum(job.times.values())
            summary = "제작 시간 " + clock(total) + " (" + ", ".join("%s %s" % (k, clock(v)) for k, v in job.times.items()) + ")"
            if t.models:
                summary += "\n사용한 AI: " + " / ".join("%s = %s" % kv for kv in t.models.items())
            if job.report:
                summary += "\n자동 처리: " + " / ".join(job.report[:6])
            last_button.state(["!disabled"])
            t.result, t.built, t.saved, t.state = (html, summary, guide, name), True, False, "done"
            if active_tasks():      # 다른 수업을 아직 만드는 중이면 저장 창을 띄우지 않고 줄의 ‘저장’ 단추로 남긴다
                status.set("‘%s’ 수업이 완성됐어요. 아래 줄의 ‘저장’을 누르면 저장할 수 있어요." % t.title)
                notify("수업이 완성됐어요", "‘%s’ · 그 줄의 ‘저장’을 눌러 주세요." % t.title)
            else:
                notify("수업이 완성됐어요", "저장할 곳을 골라 주세요.")
                popup(lambda: save_task(t))
        submit(t, work, done, "활동안대로 수업을 만드는 중…")
    go_button = button_icon(button(lower, " 이 내용으로 수업 완성" if LOOK else "이 내용으로 수업 완성", go, style="Primary.TButton"), "spark", True)
    go_button.pack(fill="x", pady=(4, 0))

    def fill_plan(text):
        plan_box.configure(state="normal")
        plan_box.delete("1.0", "end")
        plan_box.insert("1.0", text)
        plan_box.edit_reset()
        plan_box.edit_modified(False)

    def reset_plan():
        t = current.get("task")
        if t and t.state not in ("run", "wait") and plan_edited() and messagebox.askyesno(APP, "고친 내용을 버리고 AI가 처음 만든 활동안으로 되돌릴까요?"):
            fill_plan(t.shown)
            status.set("처음 활동안으로 되돌렸습니다.")

    def new_plan():
        if messagebox.askyesno(APP, "지금 활동안을 버리고 새 활동안을 받을까요?\n\n"
                                    "‘① 수업 만들기’에 넣어 둔 자료와 내용으로 AI가 활동안을 다시 만듭니다."
                                    + ("\n지금 고친 글은 사라집니다." if plan_edited() else "")):
            old = current.get("task")
            if start() and old and old.state == "plan" and not old.built:    # 새로 받기 시작했으면 버린 활동안의 줄은 지운다
                drop_task(old, False)
    line = ttk.Frame(lower)
    line.pack(fill="x", pady=(6, 0))
    button(line, "처음 활동안으로 되돌리기", reset_plan).pack(side="left")
    button(line, "활동안 새로 받기", new_plan).pack(side="left", padx=8)

    source_cache = {}

    def load_sources(paths, log=log):
        """자료를 읽어 (글, 그림들, 알릴 말)을 돌려준다. 지난번과 똑같은 파일들이면(이름·크기·고친 시각) 다시 읽지 않는다.

        PPT·PDF를 그림으로 바꾸는 데 시간이 걸리므로, 활동안을 다시 받을 때 기다리는 시간을 줄인다.
        여러 수업을 함께 만들어도 자료는 한 번에 한 수업씩 읽는다(읽은 내용이 섞이지 않게).
        """
        with source_lock:
            try:
                key = tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in paths)
            except OSError:
                key = None
            hit = source_cache.get("data")
            if key and hit and source_cache.get("key") == key and all(p["path"].exists() for p in hit[1]):
                log("자료가 지난번과 같아 다시 읽지 않고 바로 씁니다.")
                return hit
            notes, pictures = read_sources(paths, tempfile.mkdtemp(prefix="lessonstudio-"))
            source_cache.update(key=key, data=(notes, pictures, list(SOURCE_NOTES)))
            return source_cache["data"]

    def start():
        settings["provider"], settings["grade"] = provider.get(), grade.get()
        want_writing = settings["writing"] = bool(writing.get())
        want_subject = settings["subject"] = subject.get().strip()[:30]
        want_unit, want_period = unit.get().strip()[:12], period.get().strip()[:12]
        settings["unit"] = want_unit
        where = " ".join(x for x in (want_unit and (want_unit + ("단원" if want_unit.isdigit() else "")),
                                     want_period and (want_period + ("차시" if want_period.isdigit() else ""))) if x)
        save_settings(settings)
        must_text = must_box.get("1.0", "end").strip()
        want_video = video.get().strip()
        if want_video and not re.match(r"^https://\S+$", want_video):
            messagebox.showinfo(APP, "영상 주소는 https:// 로 시작하는 주소를 넣어 주세요.")
            return
        if worksheet.get() and not files:
            messagebox.showinfo(APP, "‘활동지를 그대로 옮기기’를 쓰려면 먼저 활동지 파일을 자료에 넣어 주세요.")
            return
        if not files and not request.get().strip() and not must_text:
            save_html(example_html(), "내장 예시 수업(교실 분리배출)입니다. AI를 쓰지 않고 바로 만들었어요.", name="예시_교실분리배출")
            return
        if not {"Claude": find_claude, "ChatGPT": find_codex, "Gemini": find_agy}[provider.get()]():
            messagebox.showinfo(APP, "먼저 선택한 AI 계정을 연결해 주세요.\n오른쪽 위의 ‘계정 연결’을 누르면 됩니다.")
            return
        if connected.get().startswith("○") and not messagebox.askyesno(
                APP, "%s 계정이 아직 연결되지 않은 것으로 보입니다.\n오른쪽 위의 ‘계정 연결’을 먼저 눌러 로그인해 주세요.\n\n그래도 지금 만들어 볼까요?" % provider.get()):
            return
        want_grade, want_sheet, topic = grade.get(), bool(worksheet.get()), request.get().strip()
        profiles = load_profiles()
        flags = {"contrast": "높은 명암 대비" in chosen_supports, "silent": "무음·자막 중심" in chosen_supports,
                 "level": 1 if {"보기 두 개부터", "큰 버튼·두 번 터치"} & set(chosen_supports) else 0}
        paths = list(files)         # 만드는 동안 화면에서 자료를 바꿔도 이 수업은 지금 넣은 자료로 만든다
        title = " ".join(x for x in ("" if want_subject.startswith("자동") else want_subject, where, topic[:24]) if x) or (paths[0].stem[:30] if paths else must_text[:24]) or "수업"
        sig = (tuple(map(str, paths)), want_grade, want_subject, where, topic, must_text, want_video)
        if any(x.sig == sig for x in active_tasks()) and not messagebox.askyesno(
                APP, "같은 자료와 내용으로 이미 수업을 만들고 있습니다.\n\n똑같은 수업을 하나 더 만들까요?"):
            return

        # 차시 칸에 '5-7'처럼 여러 차시를 적으면 차시마다 따로 수업 파일을 만들 수 있다
        periods = core.period_list(want_period)
        if periods and files:
            answer = messagebox.askyesnocancel(APP, "차시 칸에 %s차시를 적으셨어요.\n\n[예] 차시마다 따로 수업 파일 %d개를 한 번에 만들기\n"
                                               "      (활동안 확인 없이 이어서 만들고, 고른 폴더에 저장합니다)\n"
                                               "[아니요] 묶어서 수업 파일 하나로 만들기"
                                               % (", ".join(map(str, periods)), len(periods)))
            if answer is None:
                return
            if answer:
                start_dir = settings.get("save_dir") or ""
                out_dir = filedialog.askdirectory(title="수업 파일 %d개를 저장할 폴더" % len(periods),
                                                  **({"initialdir": start_dir} if start_dir and os.path.isdir(start_dir) else {}))
                if not out_dir:
                    return
                settings["save_dir"] = out_dir
                save_settings(settings)
                students = students_to_send(profiles, len(periods))
                if students is None:
                    return
                unit_label = want_unit and (want_unit + ("단원" if want_unit.isdigit() else ""))
                prefs = mask_names(lesson_preferences(chosen_activities, chosen_supports, custom["activity"], custom["support"]), profiles)

                task_no[0] += 1
                t = Task(task_no[0], title + " (%d개 차시)" % len(periods), "many")
                t.sig, t.folder = sig, out_dir
                ask, log = asker(t)

                def work_many():
                    notes, pictures, told = load_sources(paths, log)
                    for line in told:
                        log(line)
                    made, failed, total = [], [], time.time()
                    for k, p in enumerate(periods):
                        if t.cancel.is_set():
                            raise Cancelled()
                        log("── %d차시 (%d/%d) 시작" % (p, k + 1, len(periods)))
                        head = " ".join(x for x in (unit_label, "%d차시" % p) if x)
                        ask_text = "[%s] %s\n%s" % (head, topic, core.period_rule(periods, k))
                        job = Job(ask, want_grade, mask_names(ask_text, profiles), students, prefs, notes, pictures, flags, log,
                                  mask_names(must_text, profiles), want_sheet, want_writing, want_subject, want_video, profiles)
                        try:
                            plan = job.plan(load_history())
                            lesson, js, css = job.build(plan, "")
                            html = job.html(lesson, js, css)
                            guide = unmask_names(core.teacher_guide(lesson), job.roster) if job.profiles else ""
                            name = core.lesson_filename(want_subject, want_unit, str(p), lesson.get("title") or topic)
                            path = Path(out_dir) / (name + ".html")
                            n = 2
                            while path.exists():
                                path = Path(out_dir) / ("%s (%d).html" % (name, n))
                                n += 1
                            path.write_text(html, encoding="utf-8")
                            if guide:
                                path.with_name(path.stem + "_교사용 안내.txt").write_text(
                                    "활동별 맞춤 학생 (교사용 · 학생 화면에는 나오지 않습니다)\n"
                                    "맞지 않는 학생은 '다음'으로 넘기거나 위쪽 '도움' 단계를 바꿔 주세요.\n\n" + guide + "\n", encoding="utf-8")
                            with file_lock:
                                keep_last(html, guide, name)
                                save_history(plan)
                                log_timing(t.provider, t.opts["speed"], job.times, len(job.pictures), len(job.chosen(plan)))
                            made.append(path)
                            log("── %d차시 완성: %s" % (p, path.name))
                        except Cancelled:
                            raise
                        except Exception as exc:
                            failed.append("%d차시: %s" % (p, str(exc) or "만들지 못했습니다."))
                            log("── %d차시 실패: %s" % (p, exc))
                    return made, failed, time.time() - total

                def done_many(result):
                    made, failed, spent = result
                    last_button.state(["!disabled"] if made else [])
                    text = "수업 파일 %d개를 만들었습니다. (걸린 시간 %s)\n\n%s" % (len(made), clock(spent), "\n".join("· " + m.name for m in made))
                    if failed:
                        text += "\n\n만들지 못한 차시:\n" + "\n".join("· " + f for f in failed) + "\n차시 칸에 그 차시만 적어 다시 만들어 주세요."
                    t.note = "수업 파일 %d개를 만들어 저장했어요" % len(made) + ((" · %d개 차시는 만들지 못했어요" % len(failed)) if failed else "")
                    status.set("여러 차시 만들기 완료 · %d개 저장" % len(made))
                    notify("여러 차시 수업이 완성됐어요", "%d개를 저장했습니다." % len(made))

                    def tell():
                        if made and messagebox.askyesno(APP, text + "\n\n저장한 폴더를 열까요?"):
                            open_folder(out_dir)
                        elif not made:
                            messagebox.showinfo(APP, text)
                    popup(tell)
                submit(t, work_many, done_many, "%d개 차시를 차례로 만드는 중… (한 차시씩 이어서 만듭니다)" % len(periods))
                return t

        students = students_to_send(profiles)
        if students is None:
            return
        prefs_one = mask_names(lesson_preferences(chosen_activities, chosen_supports, custom["activity"], custom["support"]), profiles)

        task_no[0] += 1
        t = Task(task_no[0], title)
        t.sig = sig
        ask, log = asker(t)

        def work():
            notes, pictures, told = load_sources(paths, log)
            for line in told:
                log(line)
            job = Job(ask, want_grade, mask_names((("[%s] " % where) if where else "") + topic, profiles), students, prefs_one,
                      notes, pictures, flags, log, mask_names(must_text, profiles), want_sheet, want_writing, want_subject, want_video, profiles)
            job.unit, job.period, job.content = want_unit, want_period, topic
            t.job = job
            return job.plan(load_history())

        def done(plan):
            t.plan, t.state, t.result, t.built, t.saved = plan, "plan", None, False, False
            t.shown, t.text, t.wishes, t.typed = unmask_names(core.plan_text(plan), t.job.roster), None, set(), ""
            t.ready_at = time.strftime("%H:%M")
            if active_tasks():      # 다른 수업을 아직 만드는 중이면 화면을 바꾸지 않고 알리기만 한다
                status.set("‘%s’ 활동안이 준비됐어요. 아래 줄의 ‘활동안 보기’를 누르면 확인할 수 있어요." % t.title)
                notify("활동안이 준비됐어요", "‘%s’ · 그 줄의 ‘활동안 보기’를 눌러 확인해 주세요." % t.title)
            else:
                status.set("활동안이 준비되었습니다. (%s)" % clock(t.job.times.get("활동안", 0)))
                if current.get("task") is t:
                    current["task"] = None
                view(t)
                notify("활동안이 준비됐어요", "내용을 확인하고(바로 고쳐도 됩니다) ‘이 내용으로 수업 완성’을 눌러 주세요.")
        submit(t, work, done, "자료를 읽는 중…")
        return t

    if LOOK:
        ttk.Label(body_for_primary, text="제작 작업", style="Head.Card.TLabel").pack(side="left", padx=(0, LOOK.px(10)))
        primary = button(body_for_primary, "활동안 미리 보기  →", start, style="FooterPrimary.TButton")
        primary.pack(side="right", fill="y")
        last_button = button(body_for_primary, "완성한 수업", archive_dialog, style="Card.TButton")
        last_button.pack(side="left", fill="y")
    else:
        primary = button_icon(button(body_for_primary, "활동안 미리 보기  →", start, style="Primary.TButton"), "spark", True)
        primary.pack(side="left", fill="x", expand=True)
        last_button = button_icon(button(body_for_primary, "만든 수업 보관함", archive_dialog), "box")
        last_button.pack(side="right", fill="y", padx=(8, 0))
    primary_holder.append(primary)
    if not archive_list():
        last_button.state(["disabled"])
    update_note = tk.StringVar(value="버전 " + VERSION)
    update_row = ttk.Frame(foot)
    update_row.pack(fill="x", pady=(6, 0))
    ttk.Label(update_row, textvariable=update_note, style="Small.TLabel").pack(side="right")

    def do_restart():
        if busy_since[0] or active_tasks():
            messagebox.showinfo(APP, "지금 하는 일이 끝난 뒤에 눌러 주세요." if busy_since[0] else
                                "지금 만들고 있는 수업이 끝난 뒤(또는 그만둔 뒤)에 눌러 주세요.")
            return
        if any(t.plan for t in tasks) and not messagebox.askyesno(APP, "수업공방을 다시 열면 지금 보고 있는 활동안은 사라집니다.\n(이미 완성한 수업은 보관함에 남아 있어요)\n\n다시 열까요?"):
            return
        if restart_app():
            on_close(True)
        else:
            messagebox.showinfo(APP, "수업공방을 닫았다가 다시 열면 새 버전이 적용됩니다.")
    restart_button = ttk.Button(update_row, text="지금 다시 열어 새 버전 쓰기", command=do_restart)

    def on_close(asked_close=False):
        act = active_tasks()
        if act and not messagebox.askyesno(APP, ("지금 수업을 만드는 중입니다.\n닫으면 만들던 내용이 사라져요. 그래도 닫을까요?" if len(act) == 1 else
                                                 "지금 수업 %d개를 만들고 있습니다(줄 서서 기다리는 것 포함).\n닫으면 만들던 내용이 모두 사라져요. 그래도 닫을까요?" % len(act))):
            return
        if busy_since[0] and not act and not messagebox.askyesno(APP, "지금 하던 일이 아직 끝나지 않았습니다. 그래도 닫을까요?"):
            return
        waiting_plans = [t for t in tasks if t.state == "plan" and not t.built]
        if not busy_since[0] and not act and not asked_close and waiting_plans and not messagebox.askyesno(
                APP, "받아 둔 활동안으로 아직 수업을 완성하지 않았습니다.\n닫으면 활동안이 사라져요. 그래도 닫을까요?" if len(waiting_plans) == 1 else
                "받아 둔 활동안 %d개로 아직 수업을 완성하지 않았습니다.\n닫으면 활동안이 사라져요. 그래도 닫을까요?" % len(waiting_plans)):
            return
        try:
            settings["zoomed"] = win.state() == "zoomed"
            if win.state() == "normal":
                settings["geometry"] = win.geometry()
            save_settings(settings)
        except Exception:
            pass
        cancel.set()
        for t in tasks:
            t.cancel.set()
        win.destroy()
    win.protocol("WM_DELETE_WINDOW", on_close)

    def check_update(how=None):
        try:
            events.put(("update", how, updater.check(VERSION, ROOT, BUNDLED_EXE)))
        except Exception:
            events.put(("update", how, {"failed": True}))
    if settings.get("auto_update", True):   # 화면이 다 뜬 뒤에 조용히 확인한다
        win.after(4000, lambda: threading.Thread(target=check_update, daemon=True).start())
    ttk.Label(update_row, text="선택한 자료는 제작 시 연결한 교사의 AI 계정으로 전송됩니다. 학생 이름은 보내지 않습니다.", style="Small.TLabel").pack(
        side="left")

    def sweep():
        """지난 작업이 남긴 임시 그림 폴더(이틀 넘은 것)를 지운다."""
        try:
            limit = time.time() - 2 * 86400
            for old in Path(tempfile.gettempdir()).glob("lessonstudio-*"):
                if old.is_dir() and old.stat().st_mtime < limit:
                    shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass
    threading.Thread(target=sweep, daemon=True).start()

    if side is not None:
        brand_side = ttk.Frame(side, style="Side.TFrame")
        brand_side.pack(fill="x", pady=(0, LOOK.px(20)))
        if icon("logo", studio_look.SIDEBAR["bg"]):
            ttk.Label(brand_side, image=icon("logo", studio_look.SIDEBAR["bg"]), style="Side.Title.TLabel").pack(side="left", padx=(0, 6))
        brand_text = ttk.Frame(brand_side, style="Side.TFrame")
        brand_text.pack(side="left")
        ttk.Label(brand_text, text="수업공방", style="Side.Title.TLabel").pack(anchor="w")
        ttk.Label(brand_text, text="LESSON STUDIO", style="Side.Small.TLabel").pack(anchor="w")
        ttk.Label(side, text="작업 공간", style="Side.Small.TLabel").pack(anchor="w", pady=(0, 5), padx=8)
        for name, label, art in (("main", "수업 만들기", "books"), ("plan", "활동안", "memo")):
            nav = ttk.Radiobutton(side, text=label, value=name, variable=page, style="Side.TRadiobutton", command=show_page)
            pic = LOOK.icon(art, studio_look.SIDEBAR["bg"])
            if pic:
                nav.configure(image=(pic, "selected", LOOK.icon(art, studio_look.SIDEBAR["active"]),
                                      "active", LOOK.icon(art, studio_look.SIDEBAR["hover"])), compound="left")
            nav.pack(fill="x", pady=2)
            if name == "plan":
                nav_plan = nav
                nav_plan.state(["disabled"])
        button(side, "완성한 수업", archive_dialog, style="Side.TButton").pack(fill="x", pady=2)
        ttk.Label(side, text="관리", style="Side.Small.TLabel").pack(anchor="w", pady=(LOOK.px(16), 5), padx=8)
        button(side, "우리 반 학생", student_dialog, style="Side.TButton").pack(fill="x", pady=2)
        button(side, "설정", speed_dialog, style="Side.TButton").pack(fill="x", pady=2)
        ttk.Label(side, text="v" + VERSION, style="Side.Small.TLabel").pack(side="bottom", anchor="w", pady=(8, 0), padx=3)
        ai = ttk.Frame(side, style="Side.AI.TFrame", padding=(LOOK.px(9), LOOK.px(7)))
        ai.pack(side="bottom", fill="x")
        ttk.Label(ai, text="AI 연결", style="Side.AI.Small.TLabel").pack(anchor="w")
        ttk.Button(ai, textvariable=provider, command=login, style="Head.TButton").pack(anchor="w", pady=(3, 2))
        ttk.Label(ai, textvariable=connected, style="Side.AI.Small.TLabel", wraplength=LOOK.px(122)).pack(anchor="w")

        def size_shell(event=None):
            if event is not None and event.widget is not win:
                return
            width = event.width if event is not None else win.winfo_width()
            wide = width >= LOOK.px(1000)
            if wide == side_on[0]:
                return
            side_on[0] = wide
            if wide:
                side.pack(side="left", fill="y", before=workspace)
                tabs.pack_forget()
                brand_note.pack_forget()
                if brand_icon is not None:
                    brand_icon.pack_forget()
                brand_title.configure(textvariable=breadcrumb, style="HeadSub.TLabel")
            else:
                side.pack_forget()
                tabs.pack(fill="x", pady=(0, 8), before=foot)
                brand_title.configure(textvariable="", text="수업공방", style="Title.TLabel")
                if brand_icon is not None:
                    brand_icon.pack(side="left", padx=(0, 8), before=brand_title)
        win.bind("<Configure>", size_shell, add="+")

    refresh()
    win.update_idletasks()
    if side is not None:
        size_shell()
    if enable_drop(listbox, add_files):
        enable_drop(empty, add_files)
    else:
        empty.configure(text="  ‘자료 추가’를 눌러 파일을 넣어 주세요\n  캡처한 그림은 Ctrl+V로 바로 넣어요")
    check_connection()
    poll()
    win.mainloop()


if __name__ == "__main__":
    main()
