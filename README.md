# 수업공방 온라인 업데이트

배포된 수업공방 프로그램이 실행될 때 이 저장소의 `manifest.json`을 확인하고, 새 버전이 있으면 `app/` 폴더의 파일을 받아 다음 실행부터 사용합니다.

- 프로그램 파일과 기본 지침만 들어 있습니다. 학생 정보는 들어 있지 않습니다.
- `manifest.json`은 `tools/make_update.py`로 만듭니다. 손으로 고치지 마세요.

- `진행기록.md`: 두 Claude 계정이 번갈아 작업할 때 함께 보는 작업 기록입니다. 프로그램은 이 파일을 받지 않습니다.
- `tools/`: 올릴 묶음을 만드는 `make_update.py`, 놀이 틀을 만드는 `make_kits.py`, 삽화 모음을 만드는 `make_arts.py`, 시험 도구(`t_*.py`, `t_kits.js`). 프로그램은 이 폴더를 받지 않습니다.
- `app/art_library.json`의 그림은 [Twemoji](https://github.com/twitter/twemoji) (© Twitter, Inc. and other contributors, CC-BY 4.0)입니다. 이 그림을 쓴 수업 파일에는 출처가 함께 들어갑니다.
