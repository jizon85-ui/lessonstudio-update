# -*- coding: utf-8 -*-
"""자동 활동 추천.

교사가 활동을 따로 고르지 않아도 과목, 단원 내용, 학생 특성에 따라 전개 활동의 짜임이 확연히 달라지게
프로그램이 먼저 '활동 뼈대'를 골라 활동안 지시문에 넣는다. 같은 과목이라도 만들 때마다 조금씩 다른 뼈대가 나온다.
AI 호출 없이 돌아가는 순수 계산이다.
"""
import random
import re

ROLES = ("", "알아보기", "구별하기", "직접 해보기", "적용하기")
SUBJECT_AUTO = "자동 (교과서 보고 판단)"

# 과목별 재료. core: 꼭 넣는 활동, pool: 골라 쓰는 활동, custom: 새로 고안할 활동의 방향, intro: 도입 방식, avoid: 이 과목에서 쓰지 않는 engine
# 활동 하나는 (engine, 역할 1~4, 학생이 하는 일)
KITS = {
    "국어": {
        "core": [("listen", 1, "낱말이나 문장을 듣고 알맞은 그림 고르기(교과서 낱말 그대로)"),
                 ("express", 4, "교과서 문장 틀에 그림·낱말을 넣어 내 말로 전하기")],
        "pool": [("order", 2, "이야기 장면을 일어난 차례로 놓기"),
                 ("connect", 2, "낱말(글자)과 그림 짝짓기"),
                 ("pick", 1, "글자 수·첫소리·받침 같은 낱말의 특징을 보고 고르기"),
                 ("paste", 3, "문장의 빈칸에 알맞은 낱말 조각 붙이기"),
                 ("sort", 2, "낱말을 기준(사람·물건·움직임 등)에 따라 나누기"),
                 ("compare", 1, "낱말 하나를 바꾸면 장면이 어떻게 달라지는지 바꿔 보기"),
                 ("mark", 1, "이야기 장면에서 문장이 말하는 인물·물건 찾아 표시하기"),
                 ("listen", 2, "설명(수수께끼)을 듣고 무엇인지 고르기")],
        "custom": ["글자·낱말 카드를 차례로 눌러 낱말이나 문장을 조립하면 그 장면이 나타나는 활동",
                   "이야기 장면을 골라 이어 붙여 나만의 이야기를 만들고 다시 듣는 활동",
                   "인물에게 할 말을 말풍선으로 골라 넣어 대화를 완성하는 활동",
                   "소리 내어 읽은 낱말을 스스로 눌러 낱말 도장을 모으는 활동"],
        "intro": ["교과서 장면을 보고 무슨 일이 일어날지 예상해 고르기", "낱말을 듣고 떠오르는 그림을 열어 보기", "첫소리만 보고 어떤 낱말일지 맞혀 보기"],
        "trace": "이번 차시 핵심 낱말 2~3개를 쉬운 것부터 따라쓰기",
        "avoid": ("math", "lab", "instrument"),
    },
    "수학": {
        "core": [("math", 1, "그림을 하나씩 눌러 세고 숫자판으로 답하기(가장 쉬운 수준)"),
                 ("math", 3, "교과서 차시의 식·문제를 그대로 3~4문제 풀기"),
                 ("math", 4, "생활 장면 문제(간식 나누기, 물건 사기 등)에 같은 셈 적용하기")],
        "pool": [("compare", 2, "두 묶음을 바꿔 보며 많고 적음·길고 짧음 비교하기"),
                 ("sort", 2, "모양·크기·수에 따라 나누어 담기"),
                 ("order", 2, "수나 크기 순서대로 놓기"),
                 ("paste", 3, "수만큼 물건을 옮겨 담아 묶음 만들기"),
                 ("connect", 2, "숫자와 그 수만큼의 그림 잇기"),
                 ("pick", 1, "규칙을 보고 다음에 올 것 고르기"),
                 ("listen", 1, "수를 듣고 알맞은 묶음 고르기"),
                 ("color", 3, "수만큼 칸을 색칠하기")],
        "custom": ["물건을 접시·상자에 하나씩 옮기면 수가 올라가고 식이 완성되는 활동",
                   "눈금·저울·시계 같은 도구를 눌러 움직여 값을 맞추는 활동",
                   "가게에서 물건을 고르고 값만큼 동전을 내는 활동",
                   "규칙에 맞게 칸을 채워 무늬를 완성하는 활동"],
        "intro": ["그림을 보고 어느 쪽이 더 많은지 눈으로 어림해 보기", "생활 장면에서 수가 필요한 순간을 찾아보기", "가려진 묶음을 열어 몇 개인지 세어 보기"],
        "trace": "이번 차시의 숫자나 수 낱말 2~3개 따라쓰기",
        "avoid": ("lab", "instrument", "express"),
    },
    "사회": {
        "core": [("connect", 2, "장소와 하는 일, 인물과 한 일을 잇기"),
                 ("express", 4, "그 상황에서 내가 할 말·할 일을 골라 전하기")],
        "pool": [("sort", 2, "상황에 알맞은 행동과 알맞지 않은 행동(또는 서로 다른 두 편·두 시대)으로 나누기"),
                 ("order", 2, "이용 절차나 사건이 일어난 차례 놓기"),
                 ("mark", 1, "지도나 장면에서 장소·단서를 찾아 표시하기"),
                 ("paste", 3, "지도·장면의 알맞은 자리에 건물·인물 조각 붙이기"),
                 ("compare", 1, "옛날과 오늘날, 하기 전과 후를 바꿔 보며 비교하기"),
                 ("listen", 1, "하는 일 설명을 듣고 장소·인물 고르기"),
                 ("pick", 2, "상황 그림을 보고 알맞은 행동 고르기")],
        "custom": ["가게·버스·병원 같은 곳에서 차례대로 눌러 일을 끝까지 해 보는 모의 체험",
                   "지도에서 가야 할 곳을 차례로 눌러 길을 완성하는 활동",
                   "인물이 한 일을 차례로 눌러 이야기 길(연표)을 완성하는 활동",
                   "상황 카드를 뽑아 내가 맡은 역할의 행동을 고르면 장면이 바뀌는 역할놀이"],
        "intro": ["생활 장면 그림을 보고 어디인지·누구인지 예상하기", "내가 가 본 곳·해 본 일을 골라 보기(정답 없음)", "가려진 인물·장소의 단서를 하나씩 열어 맞히기"],
        "avoid": ("math", "lab", "instrument"),
    },
    "과학": {
        "core": [("compare", 1, "실험 전후나 상태 변화를 바꿔 보며 달라진 점 찾기"),
                 ("lab", 3, "교과서 실험을 조건을 바꿔 가며 해 보고 결과 비교하기")],
        "pool": [("pick", 1, "실험하기 전에 결과를 예상해 고르기"),
                 ("sort", 2, "실험 결과나 특징에 따라 둘로 나누기"),
                 ("order", 2, "실험 순서나 변화 과정 놓기"),
                 ("connect", 2, "도구와 쓰임, 원인과 결과 잇기"),
                 ("mark", 1, "그림에서 관찰할 부분을 찾아 표시하기"),
                 ("paste", 3, "실험 장치의 부품이나 이름표를 제자리에 붙이기"),
                 ("listen", 1, "특징 설명을 듣고 알맞은 것 고르기"),
                 ("lab", 4, "다른 재료·조건으로 한 번 더 실험해 같은 규칙인지 확인하기")],
        "custom": ["교과서 실험 장면을 그대로 조작하는 실험 웹앱(대상을 눌러 조건을 바꾸면 결과가 화면에서 달라짐)",
                   "여러 물건을 하나씩 시험해 결과표를 채워 가는 활동",
                   "돋보기로 장면 곳곳을 눌러 관찰 기록을 모으는 활동"],
        "intro": ["결과를 먼저 예상해 고르고 뒤에서 확인하기", "신기한 현상 그림을 보고 까닭을 짐작해 보기", "실험 도구를 눌러 보며 무엇에 쓰는지 살펴보기"],
        "avoid": ("instrument",),
    },
    "실과": {
        "core": [("connect", 2, "도구와 쓰임 잇기"),
                 ("order", 2, "일의 순서 놓기")],
        "pool": [("sort", 2, "필요한 준비물과 필요 없는 것, 재료의 종류 나누기"),
                 ("paste", 3, "준비물을 제자리에 놓거나 상을 차리기"),
                 ("compare", 1, "하기 전과 한 뒤를 바꿔 보며 비교하기"),
                 ("pick", 2, "안전한 방법 고르기"),
                 ("listen", 1, "도구 설명을 듣고 고르기"),
                 ("mark", 1, "장면에서 위험하거나 손봐야 할 곳 찾기"),
                 ("express", 4, "도움을 청하거나 하고 싶은 일을 전하기")],
        "custom": ["화면에서 단계를 차례로 눌러 직접 해 보는 모의 실습(재료를 넣고 섞고 완성하기)",
                   "준비물 바구니에 필요한 것만 골라 담는 활동",
                   "식물이나 동물을 돌볼 때마다 자라는 모습이 바뀌는 활동"],
        "intro": ["완성된 모습을 보고 무엇이 필요할지 예상하기", "집에서 해 본 일을 골라 보기(정답 없음)"],
        "avoid": ("instrument", "lab"),
    },
    "진로와 직업": {
        "core": [("order", 2, "작업 순서 놓기"),
                 ("express", 4, "일터에서 할 말(인사, 도움 청하기, 다 했다고 알리기) 전하기")],
        "pool": [("connect", 2, "직업과 하는 일, 도구·작업복과 쓰임 잇기"),
                 ("sort", 2, "물건을 기준에 맞게 분류·정리하기"),
                 ("paste", 3, "물건을 진열대·상자의 제자리에 놓기"),
                 ("pick", 1, "작업복·안전 장비 고르기"),
                 ("compare", 1, "정리 전과 후, 바른 자세와 틀린 자세 비교하기"),
                 ("listen", 2, "지시를 듣고 알맞은 물건 고르기"),
                 ("mark", 2, "불량품이나 위험한 곳 찾아 표시하기")],
        "custom": ["주문서대로 물건을 골라 상자에 담아 포장하는 모의 작업",
                   "작업 단계를 차례로 눌러 제품을 완성하는 조립 활동",
                   "손님 주문을 듣고 알맞은 것을 내어 주는 가게 활동"],
        "intro": ["일하는 사람 그림을 보고 무슨 일을 하는지 예상하기", "내가 해 보고 싶은 일을 골라 보기(정답 없음)"],
        "avoid": ("lab", "instrument"),
    },
    "체육": {
        "core": [("pick", 3, "동작 그림을 보고 몸으로 따라 한 뒤 스스로 눌러 확인하기(정답 없는 open)"),
                 ("order", 2, "동작이나 경기 순서 놓기")],
        "pool": [("connect", 2, "용구와 운동 잇기"),
                 ("sort", 2, "안전한 행동과 위험한 행동 나누기"),
                 ("compare", 1, "바른 자세와 틀린 자세를 바꿔 보며 비교하기"),
                 ("listen", 1, "구령을 듣고 알맞은 동작 고르기"),
                 ("mark", 2, "경기장 그림에서 내 자리·위험한 곳 찾기"),
                 ("express", 4, "하고 싶은 운동과 하고 난 느낌 전하기")],
        "custom": ["동작 카드를 뽑아 몸으로 하고 도장을 모으는 활동",
                   "공이나 선수를 눌러 움직여 경기 장면을 진행하는 활동",
                   "준비운동을 차례로 누르며 함께 하는 활동"],
        "intro": ["운동 장면을 보고 어떤 운동인지 몸으로 흉내 내 보기", "용구를 보고 무슨 운동에 쓰는지 예상하기"],
        "avoid": ("math", "lab", "instrument"),
    },
    "음악": {
        "core": [("listen", 1, "소리나 장단 이름을 듣고 알맞은 악기·그림 고르기"),
                 ("instrument", 3, "자유롭게 쳐 본 뒤 교과서의 장단·가락을 순서대로 연주하기")],
        "pool": [("instrument", 4, "다른 악기로 같은 장단을 치거나 장단을 이어 연주하기"),
                 ("order", 2, "노랫말이나 장단의 차례 놓기"),
                 ("connect", 2, "악기와 이름·연주 방법 잇기"),
                 ("sort", 2, "악기를 치는 것·부는 것·줄을 타는 것으로 나누기"),
                 ("compare", 1, "빠르게와 느리게, 세게와 여리게를 바꿔 보며 비교하기"),
                 ("express", 4, "노래에서 든 느낌이나 하고 싶은 악기를 전하기"),
                 ("paste", 3, "장단 악보의 빈칸에 알맞은 박 조각 붙이기")],
        "custom": ["칸을 눌러 나만의 리듬을 만들고 눌러서 다시 들어 보는 활동",
                   "가락의 높낮이대로 계단을 눌러 오르내리는 활동",
                   "노랫말 그림을 차례로 누르며 한 소절씩 따라 부르고 스스로 확인하는 활동"],
        "intro": ["악기를 눌러 소리를 내 보고 어떤 악기인지 맞히기", "손뼉 그림을 따라 몸으로 박을 치며 시작하기"],
        "avoid": ("math", "lab"),
    },
    "미술": {
        "core": [("color", 3, "색을 골라 밑그림이나 작품의 부분을 직접 칠하기"),
                 ("express", 4, "작품을 보고 든 느낌이나 마음에 드는 점 전하기")],
        "pool": [("paste", 3, "조각을 붙여 장면이나 무늬 꾸미기"),
                 ("compare", 1, "색이나 재료를 바꿔 보며 느낌 비교하기"),
                 ("sort", 2, "색·모양·재료에 따라 나누기"),
                 ("connect", 2, "재료·도구와 쓰임 잇기"),
                 ("order", 2, "만드는 차례 놓기"),
                 ("pick", 1, "작품에 쓰인 색·모양 고르기"),
                 ("mark", 1, "작품 속에서 같은 모양·무늬 찾기")],
        "custom": ["그리기판(api.board)에 교과서 그림을 깔고 나만의 그림으로 꾸미는 활동",
                   "색과 모양을 골라 눌러 작품을 바꿔 보는 활동",
                   "도장·무늬 조각을 눌러 찍어 무늬 판을 완성하는 활동"],
        "intro": ["작품의 가려진 부분을 열며 무엇인지 예상하기", "두 작품 중 마음에 드는 것 고르기(정답 없음)"],
        "trace": "작품의 선이나 모양 따라 그리기(trace의 scene), 낱말은 1~2개만",
        "avoid": ("math", "lab", "instrument"),
    },
    "통합교과(바른·슬기로운·즐거운 생활)": {
        "core": [("sort", 2, "주제와 관련된 사물이나 행동 나누기"),
                 ("express", 4, "내 생각이나 하고 싶은 것 전하기")],
        "pool": [("order", 2, "하루 일이나 놀이 순서 놓기"),
                 ("paste", 3, "장면에 알맞은 것을 붙여 완성하기"),
                 ("color", 3, "주제 그림 색칠하기"),
                 ("listen", 1, "설명을 듣고 알맞은 그림 고르기"),
                 ("connect", 2, "서로 어울리는 것 잇기"),
                 ("compare", 1, "계절·때·장소에 따라 달라진 모습 바꿔 보기"),
                 ("pick", 2, "알맞은 행동 고르기")],
        "custom": ["주제 장면을 눌러 꾸미거나 바꾸는 놀이 같은 활동",
                   "계절·행사 장면에 알맞은 것을 놓아 장면을 완성하는 활동",
                   "차례로 눌러 놀이를 끝까지 해 보는 활동"],
        "intro": ["주제 그림을 보고 떠오르는 것 골라 보기(정답 없음)", "가려진 그림을 열며 무엇인지 예상하기"],
        "avoid": ("lab",),
    },
    "일상생활 활동": {
        "core": [("order", 2, "씻기·입기·먹기 같은 일의 순서 놓기"),
                 ("express", 4, "요청·거절·선택을 그림으로 전하기")],
        "pool": [("paste", 3, "상황에 맞는 물건을 챙겨 가방·자리에 놓기"),
                 ("sort", 2, "쓰임이나 장소에 따라 물건 나누기"),
                 ("pick", 1, "상황에 맞는 물건 고르기"),
                 ("compare", 1, "하기 전과 한 뒤를 바꿔 보며 비교하기"),
                 ("listen", 1, "설명을 듣고 알맞은 물건 고르기"),
                 ("connect", 2, "물건과 쓰는 곳 잇기"),
                 ("mark", 2, "장면에서 정리하거나 고쳐야 할 곳 찾기")],
        "custom": ["씻기·입기·상 차리기를 단계마다 눌러 끝까지 해 보는 모의 조작",
                   "날씨나 장소에 맞는 옷과 물건을 골라 입혀 보는 활동"],
        "intro": ["아침부터 저녁까지 내가 하는 일 골라 보기(정답 없음)", "장면을 보고 무엇을 해야 할지 예상하기"],
        "avoid": ("math", "lab", "instrument"),
    },
    "창의적 체험활동": {
        "core": [("order", 2, "절차나 행사 순서 놓기"),
                 ("express", 4, "역할을 맡아 할 말·할 일 전하기")],
        "pool": [("sort", 2, "알맞은 행동과 알맞지 않은 행동 나누기"),
                 ("pick", 1, "상황에 알맞은 행동 고르기"),
                 ("connect", 2, "상황과 필요한 물건·도와줄 사람 잇기"),
                 ("compare", 1, "하기 전과 한 뒤를 바꿔 보며 비교하기"),
                 ("mark", 1, "장면에서 위험한 곳·필요한 것 찾기"),
                 ("paste", 3, "행사 장면에 필요한 것을 놓아 준비하기"),
                 ("listen", 1, "안내를 듣고 알맞은 그림 고르기"),
                 ("color", 3, "주제 그림이나 알림판 색칠하기")],
        "custom": ["주제 상황을 차례로 겪어 보는 모의 체험(대피하기, 행사 준비하기 등)",
                   "역할을 골라 장면을 바꿔 보는 활동"],
        "intro": ["상황 그림을 보고 무슨 일인지 예상하기", "내가 해 보고 싶은 역할 고르기(정답 없음)"],
        "avoid": ("lab",),
    },
}

# 과목을 고르지 않았을 때 자료에서 과목을 짐작하는 낱말
SUBJECT_WORDS = {
    "국어": "낱말 글자 문장 이야기 읽기 쓰기 동시 받침 자음 모음 말하기 듣기 줄거리 흉내 인사말 국어",
    "수학": "덧셈 뺄셈 곱셈 나눗셈 세어 세기 몇 개 도형 길이 무게 들이 시각 시계 분수 규칙 찾기 수학 가르기 모으기 더하기 빼기",
    "사회": "지역 마을 공공기관 가족 이웃 지도 역사 장군 문화 나라 시장 교통 예절 민주 사회 우리 땅 옛날 조상 독도 선거 공공장소",
    "과학": "실험 관찰 식물 동물 자석 전기 전선 날씨 물질 온도 지구 태양 과학 그림자 용해 물체 생물 곤충 씨앗 통하는",
    "음악": "노래 장단 가락 악기 리듬 박자 장구 연주 음악 노랫말 소고 민요 계이름",
    "미술": "그리기 꾸미기 작품 감상 무늬 미술 물감 찰흙 판화 색종이 채색",
    "실과": "요리 조리 바느질 청소 세탁 가꾸기 실과 재배 기르기 식생활 손질",
    "진로와 직업": "작업 일터 포장 조립 진로 직업 생활 면접 출근 직장",
    "체육": "운동 달리기 던지기 체조 경기 체육 준비운동 줄넘기 구르기 차기",
    "일상생활 활동": "양치 세수 옷 입기 식사 화장실 손 씻기 일상생활 신발 정리",
}

# 단원 내용의 성격 → 살릴 engine
LENSES = [
    (r"순서|차례|과정|절차|단계|방법|먼저|다음에", "order", "차례·절차가 중요한 내용"),
    (r"비교|변화|달라|전과 후|전후|옛날|바뀌|더 (크|많|길|무겁)", "compare", "비교·변화가 중요한 내용"),
    (r"종류|분류|나누|구별|같은 것끼리|무리", "sort", "종류·구별이 중요한 내용"),
    (r"위치|지도|어디에|제자리|장소|방향", "paste", "위치·자리가 중요한 내용"),
    (r"그림에서 찾|숨은|틀린 그림|찾아 ?표시|○표", "mark", "그림 속을 살펴보는 내용"),
    (r"소리|듣고|들어|듣기", "listen", "소리·듣기가 나오는 내용"),
    (r"느낌|생각|마음|말하|표현|감정|전하|부탁|인사", "express", "생각·마음을 전하는 내용"),
    (r"짝|관계|쓰임|어울리|하는 일", "connect", "짝·관계가 나오는 내용"),
    (r"색칠|색깔|칠하|꾸미", "color", "색·꾸미기가 나오는 내용"),
]

GENERIC = {
    "order": (2, "차례대로 놓기"), "compare": (1, "버튼으로 바꿔 보며 달라진 점 찾기"), "sort": (2, "기준에 따라 나누어 담기"),
    "paste": (3, "알맞은 자리에 조각 붙이기"), "mark": (1, "그림에서 해당하는 곳 찾아 표시하기"), "listen": (1, "설명을 듣고 알맞은 그림 고르기"),
    "express": (4, "그림·낱말을 골라 내 생각 전하기"), "connect": (2, "서로 관계있는 것 잇기"), "color": (3, "색을 골라 직접 칠하기"),
    "pick": (1, "그림을 보고 알맞은 것 고르기"),
}

# 학생 관찰에서 읽어 내는 특성: (이름, 정규식, 맞춤 방향, {engine: 가중치}, 좋아함 표현인가)
TRAITS = [
    ("말", r"무발화|발화(가|는)? ?(없|어렵|거의)|말(을|로)? ?(하지 못|하지 않|못 ?하|표현하기 어렵)|AAC|의사소통판|그림 ?카드로|몸짓으로|손짓으로",
     "말로 답하기 어려움 → 그림·낱말을 골라 대신 말해 주는 express를 이 학생 맞춤으로 넣고, 다른 활동도 말하지 않고 눌러서 답하게 한다", {"express": 2}, False),
    ("보기", r"저시력|약시|시각장애|시야가|잘 보지 못|가까이 대고|확대",
     "보기 어려움 → 큰 그림 2~3개와 뚜렷한 대비로, 소리 단서가 있는 활동(listen)을 맞춤으로 넣고 작은 곳 찾기(mark)는 주지 않는다", {"listen": 1.5, "mark": -1}, False),
    ("듣기", r"난청|청각장애|보청기|인공와우|소리를 (잘 )?(못 듣|듣지 못)",
     "듣기 어려움 → 소리에만 기대는 활동을 맞춤으로 주지 않고 글자·그림 단서를 함께 둔다. 눈으로 확인하는 바꿔 보기(compare)·순서 놓기(order)가 맞다", {"listen": -1, "compare": 1, "order": 0.5}, False),
    ("손", r"소근육|손(의)? ?힘이 (약|없)|(끌기|끌어|드래그|집기|잡기|쥐기)(가|는|를)? ?(어렵|힘들|못)|편마비|뇌병변|지체장애|경직|손 ?떨림|한 손으로|휠체어",
     "손 조작이 어려움 → 끌기보다 한 번씩 눌러서 하는 활동(고르기·듣고 고르기·바꿔 보기·실험·악기)을 맞춤으로, 표적은 크고 적게 한다",
     {"pick": 0.5, "listen": 1, "compare": 1, "lab": 1, "instrument": 1, "paste": -0.5, "color": -0.5}, False),
    ("도움", r"신체(적)? ?(촉구|도움)|전적인 도움|손 위 손|모든 활동에 도움|반응이 (적|느리|거의)|자극에 반응",
     "도움이 많이 필요함 → 누르면 바로 반응이 오는 원인과 결과 활동(바꿔 보기 compare, 악기, 조건 1개짜리 실험)을 맞춤으로, 보기는 2개로 한다", {"compare": 1.5, "instrument": 0.5}, False),
    ("집중", r"산만|주의(가|력이)? ?(짧|흩|산만|부족)|집중(이|을| 시간이|하는 시간이)? ?(짧|어렵|못)|자리(를)? ?이탈|싫증|금방 흥미",
     "집중이 짧음 → 누를 때마다 바로 변화가 보이는 활동(실험·바꿔 보기·악기·custom)을 맞춤으로 앞쪽에 두고, 한 문제를 짧게 한다", {"lab": 1, "compare": 1, "instrument": 1}, False),
    ("못읽음", r"(글자|낱말|한글)(을|를|은|는)? ?(읽지 못|못 읽|모름|모른다|알지 못)|읽기(가|는)? ?(어렵|힘들)|한글 미해득",
     "글자를 못 읽음 → 글자 대신 그림과 소리 단서로 풀게 하고(listen), 보기마다 그림을 붙인다", {"listen": 1.5}, False),
    ("읽음", r"(낱말|글자|문장|한글|글)(을|를)? ?(읽을 수 있|읽는다|읽음|읽고|읽어|읽으며)|한글 해득|읽기(가)? ?가능",
     "글자를 읽음 → 그림 없이 낱말만 보고 푸는 문제, 글자와 그림 잇기(connect)를 이 학생 수준으로 한 번 넣는다", {"connect": 1}, False),
    ("못씀", r"쓰기(가|는)? ?(어렵|힘들|불가)|(연필|필기구)(을|를)? ?(잡기 어렵|못 잡|쥐기 어렵)|글씨를 (못|쓰지 못)",
     "쓰기 어려움 → 따라쓰기는 교사가 넘기거나 선 따라 긋기 수준으로 하고, 같은 낱말을 고르기·붙이기로도 다룬다", {"paste": 0.5}, False),
    ("씀", r"따라 ?(쓰|쓸|씀)|(글씨|낱말|이름|문장)(을|를) (쓸 수 있|쓴다|씀|보고 쓴)|쓰기(가)? ?가능",
     "쓰기 가능 → 따라쓰기 낱말을 3개까지 늘리고 조금 긴 낱말도 넣는다", {}, False),
    ("수", r"(수|숫자)(를|을)? ?(\d+까지 )?(세|센다|셈|읽)|\d+까지 (셀|세)|덧셈|뺄셈|수 개념이 있|계산",
     "수를 다룰 줄 앎 → 뼈대의 활동 안에 '몇 개인지' 세거나 양을 견주는 문제를 한 번 넣는다(수학 시간이 아니면 math 활동을 따로 만들지 않는다)", {"math": 0.5}, False),
    ("말잘함", r"문장으로 말|말을 잘|대화(가|를)? ?(가능|할 수|잘)|질문에 (대답|답)",
     "말로 표현할 수 있음 → express는 빈칸 2~3개짜리 긴 문장으로, 적용하기 활동에서 까닭을 고르게 한다", {"express": 1}, False),
    ("스스로", r"스스로 (할|수행|해결|한다|함)|이해(가|력이)? ?(빠르|좋)|도움 없이",
     "스스로 해냄 → 배운 것을 새 장면에 적용하는 활동(custom·적용하기)을 이 학생 수준으로 하나 넣는다", {"custom": 0.5}, False),
    ("순서", r"순서(가|를)? ?(정해|바뀌면|지키)|반복(을|적인|되는)|같은 (것|방식|순서)|규칙적|변화(를|에)? ?(싫|어려|힘들)|루틴|일과",
     "정해진 차례를 좋아함 → 차례가 분명한 활동(order, 순서대로 누르기)을 맞춤으로, 화면 짜임을 갑자기 바꾸지 않는다", {"order": 1.5}, False),
    ("소리좋아", r"(소리|음악|노래|악기|리듬|동요)(를|을|에)? ?(매우 |아주 |특히 )?(좋아|관심|반응|즐)",
     "소리·음악을 좋아함 → 소리가 나는 활동(듣고 고르기, 음악 시간이면 악기)을 이 학생 맞춤으로 넣는다", {"listen": 1.5, "instrument": 1}, True),
    ("소리예민", r"(소리|소음)에 (민감|예민)|큰 소리(를|에)? ?(싫|무서|놀라)|귀를 막",
     "큰 소리에 예민함 → 소리 활동은 낱말 듣기처럼 조용한 것으로 하고, 악기는 정해진 몇 번만 치게 한다", {"instrument": -0.5}, False),
    ("그리기좋아", r"(색칠|그림 그리기|그리기|꾸미기|만들기|미술)(를|을)? ?(매우 |아주 |특히 )?(좋아|즐|잘)",
     "색칠·그리기를 좋아함 → 색칠하기(color)나 그리기판 활동을 이 학생 맞춤으로 넣는다", {"color": 2}, True),
    ("맞추기좋아", r"(퍼즐|맞추기|블록|끼우기|조립)(를|을)? ?(매우 |아주 |특히 )?(좋아|잘|즐)",
     "퍼즐·맞추기를 좋아함 → 조각을 제자리에 붙여 완성하는 활동(paste)을 이 학생 맞춤으로 넣는다", {"paste": 2}, True),
    ("정리좋아", r"(정리|분류|줄 ?세우기|나누기)(를|을)? ?(매우 |아주 |특히 )?(좋아|잘|즐)",
     "정리·분류를 좋아함 → 나누어 담기(sort)를 이 학생 맞춤으로 넣는다", {"sort": 2}, True),
]
# AI에 관찰 원문 대신 보내는 '수업 지원 정보'. 여기 적힌 문장만 나가므로 학생이 적힌 글·장애 유형이 섞여 나갈 수 없다.
SUPPORT = {
    "말": "말로 답하기 어려워 그림·낱말을 골라 답함", "보기": "작은 것을 보기 어려워 큰 그림과 뚜렷한 색 대비가 필요함",
    "듣기": "소리만으로는 알기 어려워 그림·글자 단서가 필요함", "손": "끌기보다 한 번 누르기가 편하고 누르는 곳이 커야 함",
    "도움": "도움이 많이 필요해 누르면 바로 반응이 오는 활동이 맞음", "집중": "한 활동이 짧고 변화가 바로 보여야 함",
    "못읽음": "글자를 아직 읽기 어려워 그림·소리 단서가 필요함", "읽음": "낱말이나 문장을 읽음",
    "못씀": "글씨 쓰기가 어려움", "씀": "낱말을 따라 쓰거나 씀", "수": "수를 세거나 셈을 함", "말잘함": "말로 묻고 답할 수 있음",
    "스스로": "이해한 활동은 스스로 해냄", "순서": "정해진 차례와 반복되는 방식이 편함", "소리좋아": "소리·음악 활동을 좋아함",
    "소리예민": "큰 소리에 예민함", "그리기좋아": "색칠·그리기·만들기를 좋아함", "맞추기좋아": "퍼즐·맞추기를 좋아함",
    "정리좋아": "정리·분류를 좋아함",
}
SUPPORT_NONE = "따로 읽어 낸 지원 정보 없음. 큰 그림·짧은 안내·단순한 터치로 시작"
SUPPORT_LIKE = "좋아하는 소재: "
# 좋아하는 것은 사람 이름 같은 낱말이 나가지 않게 이 목록에 있는 것만 보낸다
INTERESTS = ("공룡 자동차 기차 지하철 버스 비행기 로봇 동물 강아지 고양이 토끼 물고기 곤충 나비 바다 우주 자연 식물 나무 과일 간식 과자 요리 "
             "축구 야구 농구 수영 운동 체육 게임 만화 캐릭터 인형 풍선 비눗방울 물놀이 모래놀이 숫자 한글 동화책 그림책 사진 영상 춤추기 산책").split()
ABLE = {"읽음", "씀", "수", "말잘함", "스스로"}
NOT_ABLE = re.compile(r"^(할|쓸|읽을|셀|답할)? ?(수|줄|지|기)?(는|가|도|를)? ?(없|못|모르|모른|않|어렵|어려|힘들)")
NOT_HARD = re.compile(r"^(지|지는|움이|움은|움|워하지|어하지|워하지는|어하지는)? ?(없|않)")
NEGATE = re.compile(r"^.{0,3}(하지 않|지 않|하지는 않|안 ?함|안 ?한다|않)")
LIKES = re.compile(r"([가-힣A-Za-z0-9]{1,10})(?:을|를|이|가) ?(?:매우 |아주 |특히 |제일 |가장 )?좋아(?!하지 않)")
LIKE_SKIP = ("것", "거", "활동", "수업", "친구", "선생님", "교사", "이것", "그것", "색칠", "그리기", "꾸미기", "만들기", "미술", "소리", "음악",
             "노래", "악기", "리듬", "동요", "퍼즐", "맞추기", "블록", "끼우기", "조립", "정리", "분류", "나누기")


def resolve_subject(subject, text=""):
    """(과목 이름, 프로그램이 자료를 보고 짐작했는가). 알 수 없으면 ("", False)."""
    subject = (subject or "").strip()
    if subject in KITS:
        return subject, False
    if subject and subject != SUBJECT_AUTO:
        for key in KITS:
            if key[:2] in subject or subject in key:
                return key, False
        return "", False
    text = (text or "")[:8000]
    scores = {}
    for key, words in SUBJECT_WORDS.items():
        score = sum(min(text.count(w), 4) for w in set(words.split()))
        if key in text[:300] or key[:2] + " " in text[:300]:
            score += 4
        scores[key] = score
    best = sorted(scores.items(), key=lambda kv: -kv[1])
    if best[0][1] >= 3 and best[0][1] >= best[1][1] * 1.5 + 1:
        return best[0][0], True
    return "", False


def content_lens(text):
    """[(engine, 설명)] 단원 내용에서 두드러지는 성격 순서로."""
    text = (text or "")[:8000]
    found = []
    for pattern, engine, label in LENSES:
        hits = len(re.findall(pattern, text))
        if hits:
            found.append((hits, engine, label))
    found.sort(key=lambda x: -x[0])
    return [(e, label) for _, e, label in found[:3]]


def trait_keys(text):
    """관찰 글에서 읽어 낸 특성 이름들(TRAITS 순서). '읽을 수 없다', '어렵지 않다'처럼 뒤집힌 말은 뺀다."""
    keys = []
    for key, pattern, _, _, like in TRAITS:
        if {"읽음": "못읽음", "씀": "못씀", "말잘함": "말"}.get(key) in keys:
            continue
        for m in re.finditer(pattern.replace("어렵", "어(?:렵|려)"), text):      # 어렵다·어려움·어려워함
            rest = text[m.end():m.end() + 12]
            if (like and NEGATE.match(rest)) or (key in ABLE and NOT_ABLE.match(rest)) or (key not in ABLE and not like and NOT_HARD.match(rest)):
                continue
            keys.append(key)
            break
    return keys


def support_info(kind, observation):
    """장애 유형·관찰 원문을 정해진 수업 지원 문장 목록으로 바꾼다. 원문에서 가져오는 것은 수의 범위·보기 수(숫자)뿐이다."""
    text = "%s\n%s" % (kind or "", observation or "")
    out = [SUPPORT[k] for k in trait_keys(text)]
    m = re.search(r"(?<!\d)(\d{1,3})까지[^.\n]{0,8}?(?:세|셀|셈|센|읽)(?!.{0,6}(?:없|못|않|어렵|어려|힘들))", text)
    if m:
        out.append("수는 %s까지 다룸" % m.group(1))
    m = re.search(r"보기(?:를|가)? ?([2-5])개|([2-5])개 (?:중|가운데)", text)
    if m:
        out.append("보기 %s개 정도가 알맞음" % (m.group(1) or m.group(2)))
    joint = r"(?:을|를|이|가|과|와|이랑|랑|이나|나|하고|,|·) ?"
    likes = [w for w in INTERESTS if re.search(r"(?<![가-힣])%s%s(?:[가-힣]{1,6}%s){0,3}(?:매우 |아주 |특히 |제일 |가장 )?좋아(?!하지 ?(?:않|못))"
                                              % (w, joint, joint), text)][:3]
    if likes:
        out.append(SUPPORT_LIKE + ", ".join(likes))
    return out or [SUPPORT_NONE]


def student_traits(profiles):
    """학생별 맞춤 방향과 학급 전체의 engine 가중치를 관찰 기록에서 읽어 낸다."""
    lines, weights = [], {}
    for p in profiles or []:
        name = p.get("학생") or ""
        text = "%s %s" % (p.get("특성") or "", p.get("관찰") or "")
        if not name:
            continue
        support = p.get("수업 지원")      # 원문 대신 정해진 문장만 받은 학생
        keys = trait_keys(text) if support is None else [k for k, line in SUPPORT.items() if line in support]
        tips = []
        for key, _, tip, boost, _ in TRAITS:
            if key not in keys:
                continue
            if len(tips) < 3:
                tips.append(tip)
                for engine, w in boost.items():
                    weights[engine] = weights.get(engine, 0) + w
        likes = [w for w in LIKES.findall(p.get("관찰") or "") if w not in LIKE_SKIP][:2]
        for line in support or []:
            if line.startswith(SUPPORT_LIKE):
                likes = line[len(SUPPORT_LIKE):].split(", ")[:2]
        if likes:
            tips.append("좋아하는 것(%s) → 교과서 내용을 벗어나지 않는 범위에서 이 학생 맞춤 활동의 문제 소재나 칭찬 말에 한 번 살린다" % ", ".join(likes))
        if not tips:
            tips.append("큰 그림·짧은 안내·단순한 터치로 시작하고, 쉬운 문제에서 조금씩 어려워지게 한다" if support is not None else
                        "관찰 기록에서 잘하는 것 하나와 어려워하는 것 하나를 찾아, 잘하는 것으로 참여하는 맞춤 활동을 정한다")
        lines.append("- %s: %s" % (name, " / ".join(tips)))
    return lines, {e: max(-1.0, min(3.0, w)) for e, w in weights.items()}


def _pick_slots(kit, lens, weights, n, writing, rng):
    slots = [(e, r, d, "과목 중심") for e, r, d in kit["core"]]
    if writing:
        slots.append(("trace", 3, kit.get("trace") or "이번 차시 핵심 낱말 2~3개를 쉬운 것부터 따라쓰기", "글씨 쓰기"))
    customs = list(kit["custom"])
    rng.shuffle(customs)
    avoid = set(kit.get("avoid") or ())
    pool = [(e, r, d, "") for e, r, d in kit["pool"]]
    # 학생 특성에서 뚜렷하게 드러난 활동 하나는 뽑기에 맡기지 않고 자리를 먼저 잡아 준다(과목 색이 흐려지지 않게 한 칸만)
    wanted = [e for e, w in sorted(weights.items(), key=lambda kv: -kv[1])
              if w >= 1.5 and e not in avoid and e != "custom" and e not in {x[0] for x in slots}]
    forced = []
    for engine in rng.sample(wanted[:3], 1) if wanted else []:
        found = [item for item in pool if item[0] == engine]
        if found:
            pool.remove(found[0])
            forced.append(found[0][:3] + ("학생 특성",))
        elif engine in GENERIC:
            forced.append((engine,) + GENERIC[engine] + ("학생 특성",))
    many = 2 if weights.get("custom", 0) >= 1 or (not forced and n - len(slots) >= 4 and rng.random() < 0.35) else 1
    for i, idea in enumerate(customs[:many]):
        slots.append(("custom", 3 if i == 0 else 4, idea, "대표 활동" if i == 0 else "새로 고안"))
    slots = (slots + forced)[:n]
    pool = [item for item in pool if weights.get(item[0], 0) > -1]
    have = {e for e, _, _ in kit["pool"]} | {e for e, _, _ in kit["core"]}
    lens_engines = {}
    for engine, label in lens:
        if engine in avoid:
            continue
        lens_engines[engine] = label
        if engine not in have and engine in GENERIC:
            pool.append((engine, GENERIC[engine][0], GENERIC[engine][1], ""))
    rest = []
    while len(slots) < n and pool:
        used = {}
        for s in slots:
            used[s[0]] = used.get(s[0], 0) + 1
        scored = []
        for item in pool:
            w = 1.0 + (2.0 if item[0] in lens_engines else 0) + weights.get(item[0], 0)
            if used.get(item[0], 0) >= 2:
                w = 0
            elif used.get(item[0], 0) == 1:
                w *= 0.35
            if sum(1 for x in slots if x[1] == item[1]) >= 2:     # 한 역할(알아보기 등)에 몰리지 않게
                w *= 0.25
            scored.append(max(w, 0))
        if sum(scored) <= 0:
            break
        item = rng.choices(pool, weights=scored)[0]
        pool.remove(item)
        why = lens_engines.get(item[0], "")
        if not why and weights.get(item[0], 0) >= 1:
            why = "학생 특성"
        slots.append((item[0], item[1], item[2], why))
    rest = pool[:]
    rng.shuffle(rest)
    order = sorted(range(len(slots)), key=lambda i: (slots[i][1], i))
    return [slots[i] for i in order], rest[:3]


def mix_rule(subject, text, profiles, n, writing=True, worksheet=False, seed=None):
    """활동안 지시문에 넣을 '이번 수업 활동 뼈대'. 활동지를 그대로 옮기는 수업에는 넣지 않는다."""
    if worksheet:
        return ""
    rng = random.Random(seed)
    key, guessed = resolve_subject(subject, text)
    lens = content_lens(text)
    tips, weights = student_traits(profiles)
    out = []
    if key:
        kit = KITS[key]
        slots, rest = _pick_slots(kit, lens, weights, n, writing, rng)
        head = "[이번 수업 활동 뼈대 · 과목·단원·학생을 보고 고른 짜임] 과목: %s%s." % (
            key, "(과목을 고르지 않아 자료를 보고 짐작함. 자료가 분명히 다른 과목이면 이 뼈대를 버리고 그 과목의 성격에 맞게 새로 짠다)" if guessed else "")
        out.append(head + " 전개 %d개는 아래 뼈대대로 짠다. 칸마다 engine과 하는 일의 종류는 지키고 소재는 이번 교과서 내용으로 채운다. "
                   "이번 교과서 내용으로 도저히 만들 수 없는 칸만 '바꿀 때 쓸 재료'에서 골라 바꾼다. "
                   "교사가 고른 활동이나 꼭 반영하라고 한 내용이 있으면 그것을 먼저 넣고 남는 칸에 이 뼈대를 쓴다." % len(slots))
        for i, (engine, role, do, why) in enumerate(slots, 1):
            out.append("%d [%s] %s — %s%s" % (i, ROLES[role], engine, do, " (%s)" % why if why else ""))
        out.append("도입: " + rng.choice(kit["intro"]) + ".")
        if rest:
            out.append("바꿀 때 쓸 재료: " + " / ".join("%s %s" % (e, d) for e, _, d, _ in rest))
        if kit.get("avoid"):
            out.append("이 과목에서는 %s 를 쓰지 않는다(교과서가 꼭 요구할 때만 예외)." % ", ".join(kit["avoid"]))
        out.append("다른 과목 수업에 그대로 옮겨도 될 활동(주제 그림만 바꾼 고르기·연결·분류)으로 채우지 않는다. 활동마다 이 과목에서만 하는 일이 드러나야 한다.")
    else:
        out.append("[이번 수업 활동 뼈대] 과목을 자료에서 먼저 판단하고, 그 과목의 중심 활동(위 과목별 안내)을 전개의 앞자리에 둔 뒤 나머지를 채운다. "
                   "다른 과목 수업에 그대로 옮겨도 될 활동(주제 그림만 바꾼 고르기·연결·분류)으로 채우지 않는다.")
        out.append("도입: " + rng.choice(["교과서 장면을 보고 무슨 일인지 예상해 고르기", "가려진 그림의 단서를 하나씩 열어 맞히기", "내 경험과 닿는 그림 골라 보기(정답 없음)"]) + ".")
    if lens:
        out.append("이번 단원 내용의 성격: " + ", ".join("%s → %s" % (label, engine) for engine, label in lens) + ". 이 성격이 대표 활동과 전개에 드러나게 한다.")
    if tips:
        out.append("[학생별 맞춤 방향 · 관찰 기록에서 읽음] 아래 방향에 맞는 활동을 뼈대 안에서 찾아 for에 그 학생을 적고 fit에 까닭을 적는다. "
                   "먼저 이 과목 뼈대의 칸 안에서 방식(보기 수, 단서, 소재, 조작 방법)을 바꿔 맞춘다. 맞는 칸이 전혀 없을 때만 뼈대의 한 칸을 그 학생 맞춤 활동으로 바꾸며, "
                   "그렇게 바꾸는 칸은 모두 합쳐 두 칸까지다(과목 중심 칸은 바꾸지 않는다). 방향이 서로 다른 학생의 맞춤 활동은 engine도 서로 다르게 한다. "
                   "공통 활동(for 모두)도 문제를 쉬운 것에서 어려운 것으로 놓아 여러 수준의 학생이 함께 하게 한다.")
        out += tips
    return "\n".join(out)


def variety_issues(plan, subject, text="", writing=True):
    """자동으로 짠 활동안이 단조롭거나 과목에 맞지 않으면 그 까닭을 돌려준다(없으면 빈 목록)."""
    acts = [a for a in plan.get("activities") or [] if isinstance(a, dict)]
    engines = [a.get("engine") or "" for a in acts]
    if len(engines) < 4:
        return []
    key, guessed = resolve_subject(subject, text)
    kit = KITS.get(key) or {}
    core = [e for e, _, _ in kit.get("core") or []]
    issues = []
    kinds = {e for e in engines if e}
    if len(kinds) < 4:
        issues.append("engine 종류가 %d가지뿐이다. 네 가지 이상을 쓴다" % len(kinds))
    for engine in sorted(kinds):
        limit = max(2, core.count(engine) + 1)
        if engines.count(engine) > limit:
            issues.append("%s 을(를) %d번 썼다. %d번까지만 쓴다" % (engine, engines.count(engine), limit))
    if "custom" not in kinds:
        issues.append("새로 고안한 활동(custom)이 없다. 하나 이상 넣는다")
    if kit and not guessed:
        missing = [e for e in dict.fromkeys(core) if e not in kinds]
        if missing:
            issues.append("%s 과목의 중심 활동 %s 이(가) 빠졌다. 넣는다" % (key, ", ".join(missing)))
        wrong = [e for e in kit.get("avoid") or () if e in kinds]
        if wrong:
            issues.append("%s 과목에 맞지 않는 %s 을(를) 썼다. 이 과목의 다른 활동으로 바꾼다" % (key, ", ".join(wrong)))
    return issues
