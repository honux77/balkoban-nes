# BALKOBAN (NES)

**브라우저에서 실행:** https://honux77.github.io/balkoban-nes/ (EmulatorJS, Enter = START)

MSX2 소코반 [balkoban](../balkoban)의 패미컴(NES) 포팅. 계획은 [docs/nes-port-plan.md](docs/nes-port-plan.md).

현재: **7a단계** — 96판 전부 플레이 가능 (이동, 밀기, 되돌리기, 다시 하기, 일시정지, PERFECT, 챕터 해금, 숨은 자동 풀이), MSX판 14곡과 효과음, 스토리 13장면의 한글 대사(프롤로그, 막간, 엔딩, 크레디트, STORY MODE). 일러스트 17장은 MSX판 원화를 자동 변환한 임시본(256x144, MMC3 IRQ로 화면 분할). 대사는 페이지당 2줄.

## 카트리지 구성

MMC3 (mapper 4), PRG-ROM 512KB, CHR-RAM 8KB, 배터리 백업 PRG-RAM 8KB, NES 2.0 헤더.

**배터리 세이브** (`src/save.c`): 열린 챕터, 레벨별 클리어/PAR 기록, 본 스토리 장면을 PRG-RAM $6000 페이지에 체크섬과 함께 저장합니다. 레벨 클리어, 챕터 열림, 패스워드 입력, 스토리 장면 시작 때마다 씁니다. 전원을 켜면 체크섬이 맞을 때만 불러오고, 아니면 처음부터 시작합니다. 패스워드는 그대로 쓸 수 있습니다. 숨은 코드는 저장하지 않습니다. 타이틀의 ERASE SAVE(확인 화면에서 A)로 세이브와 진행을 지웁니다. FCEUX는 `.sav` 파일, 웹 플레이어는 브라우저 IndexedDB에 남습니다.

## 빌드

필요한 것: [cc65](https://cc65.github.io/) (`brew install cc65`), Python 3.

```
./build.sh          # build/balkoban.nes
./build.sh snap     # 빌드 후 헤드리스로 120프레임 실행, build/snap.png 저장
./build.sh test     # 빌드 후 헤드리스 테스트: ROM 뱅크 데이터 + MSX판 비교, 메뉴, 사운드, 스토리, 플레이(자동 풀이 12판)
./build.sh test-full  # 같은 테스트, 자동 풀이는 96판 전부 (약 2분)
./build.sh run      # 빌드 후 FCEUX로 실행
./build.sh fceux    # 빌드 후 FCEUX에서 자동 스크린샷 (build/shots/fceux_*.png)
```

화면 확인용 도구:

```
tools/.venv/bin/python tools/drive.py "wait 40; press start; wait 20; shot select"
```

`drive.py`는 버튼 입력 스크립트(`wait`, `press`, `hold`, `shot`)를 헤드리스로 실행하고 스크린샷을 `build/shots/`에 저장합니다.

## 조작

| 동작 | 패드 |
|---|---|
| 이동 / 커서 | 십자키 |
| 확인 | A, Start |
| 뒤로 | B |
| 되돌리기 (누르고 있으면 연속) | A |
| 일시정지 메뉴 | Start, B |
| 다시 하기 | Select 또는 A+B 길게 (게이지) |

타이틀의 숨은 커맨드(↑↑↓↓←→←→)는 MSX판과 같습니다.

## 콘텐츠 (MSX판과 공유)

레벨, 풀이, PAR, 음악 MML, 스토리 대본, 폰트는 **MSX판 저장소에서만 수정**합니다. 이 저장소로는 가져오기만 합니다.

```
tools/sync_msx.sh   # ../balkoban -> data/, 원본 커밋은 data/SOURCE에 기록
./build.sh          # data/ -> src/gen/*.c,h -> ROM
```

`data/`와 `src/gen/`은 커밋되어 있어 cc65만 있으면 빌드됩니다. 변환 도구(`tools/map2c.py`, `sol2c.py`, `mml2c.py`)는 MSX판 도구를 복사해 출력만 바꾼 것입니다. 바이트 코드는 같으므로 `./build.sh test`가 MSX판 생성물과 내용이 같은지도 확인합니다.

## PRG 뱅크 배치

| 뱅크 | 창 | 내용 |
|---|---|---|
| 0 | $8000 | 코드: `menu.c` |
| 1 | $A000 | 레벨 격자 + 풀이 (7.1KB) |
| 2 | $8000 | 코드: `play.c` |
| 3, 5 | $A000 | 음악 바이트 코드 (곡 단위로 나눔) |
| 4 | $8000 | 코드: `story.c` + 장면 표, 글리프 폭 |
| 7 | $A000 | CHR: 타일, 글꼴, 스프라이트 (`video_reload`가 CHR-RAM에 올림) |
| 9 | $A000 | 한글 글리프 275자 (Galmuri11, 16x13, 7KB) |
| 11 | $A000 | 장면 바이트 코드 + 장면 제목 |
| 13, 15, ..., 45 | $A000 | 일러스트 한 장씩 (`src/gen/ill/*.bin`, 약 6KB) |
| 62, 63 | $C000-$FFFF 고정 | 코드, 자주 쓰는 표(PAR, 챕터 이름, 곡 표, 주파수표, 팔레트) |

데이터는 홀수 뱅크(링크 주소 $A000)에 두고 `bank_copy()`로 RAM에 복사해서 씁니다. 화면 모듈 코드는 짝수 뱅크($8000)에 두고, `main()`이 상태마다 해당 뱅크를 연결한 뒤 호출합니다. 공용 코드(화면 계층, 입력, 진행)는 고정 뱅크에 있습니다.

PRG-RAM($6000): 되돌리기 기록 250개, 풀이 버퍼, 레벨 레코드 버퍼, C 스택.

`snap`은 파이썬 NES 에뮬레이터 cynes를 씁니다.

```
python3 -m venv tools/.venv
tools/.venv/bin/pip install cynes pillow numpy
```

실제로 플레이해 보려면 Mesen이나 FCEUX(`brew install fceux`)로 `build/balkoban.nes`를 엽니다.

## 구조

| 파일 | 내용 |
|---|---|
| `cfg/mmc3.cfg` | ld65 링커 설정. 8KB 뱅크 62개 + 고정 16KB($C000-$FFFF) |
| `src/nes/crt0.s` | iNES 헤더, 리셋, MMC3 초기화, NMI, IRQ, `ppu_on/off` |
| `src/nes/ppu.s` | 렌더링이 꺼져 있을 때 쓰는 VRAM 직접 쓰기 |
| `src/nes/bank.s` | MMC3 PRG 뱅크 전환, `bank_copy`. NMI가 쓸 섀도 레지스터 |
| `src/balkoban.h` | 게임 공통 선언 (MSX판 API 유지) |
| `src/video.c` | 텍스트, 16x16 메타타일(속성 포함), 스프라이트, 팔레트. 화면이 꺼져 있으면 직접, 켜져 있으면 NMI 버퍼로 씀 |
| `src/ctrl.c`, `progress.c` | 패드 입력, 진행 상황 (progress는 MSX판 그대로) |
| `src/menu.c` | 타이틀, 패스워드, 스테이지 선택, 뮤직 테스트 (MSX판에서 이식, 코드 뱅크 0) |
| `src/play.c` | 플레이 화면 (MSX판에서 이식, 코드 뱅크 2) |
| `src/nes/apu.s` | 사운드 드라이버 (NMI에서 실행). MSX판 바이트코드를 그대로 해석: 성부 A→펄스1(효과음과 공유), B→펄스2, C→삼각파, 하이햇/스네어→노이즈 |
| `src/sound.c` | 사운드 API (`music_play`, `sound_play` 등, MSX판과 같은 이름) |
| `src/story.c` | 스토리 장면, 크레디트, STORY MODE (코드 뱅크 4). 대사창은 CHR-RAM의 고유 타일 블록이고, 글자를 RAM의 타일 사본에 픽셀 단위로 합성한 뒤 바뀐 타일만 올림 → MSX판과 같은 가변폭 |
| `src/gen/` | `data/`에서 생성한 레벨, 풀이, 음악 (직접 수정 금지) |
| `data/` | MSX판에서 가져온 콘텐츠 원본 (직접 수정 금지) |
| `src/nes/nes.h` | C에서 쓰는 하드웨어 계층 선언 |
| `src/main.c` | 상태 머신 (MSX판과 같음) |
| `tools/snap.py` | 헤드리스 실행 + 스크린샷 |
| `tools/test_data.py` | ROM의 뱅크 데이터 확인, MSX판과 비교 |
| `tools/test_menus.py` | 메뉴 조작 회귀 테스트 (RAM 변수 + 화면 픽셀) |
| `tools/test_play.py` | 손으로 1판 클리어, 되돌리기, 다시 하기 + 숨은 SOLVE로 전 레벨 재생 검증 |
| `tools/story2nes.py` | `data/story/script.txt` + Galmuri11 → 글리프, 장면 바이트 코드 (MSX판 `story2c.py`와 같은 형식) |
| `tools/ill2nes.py` | 일러스트 → 네임테이블, 속성, CHR, 팔레트. `art/ill/NAME.png`(다시 그린 도트)가 있으면 그대로 변환, 없으면 MSX판 원화를 자동 변환하고 결과를 `art/ill/auto/NAME.png`(다시 그릴 밑그림)로 저장 |
| `tools/ill_imagegen.py` | OpenAI 이미지 API로 MSX판 원화를 패미컴 컷신풍 도트로 다시 생성 → `art/ill/gen/NAME.png`. 장면별 팔레트 계획(`tools/ill_palettes.py`)을 프롬프트에 넣어 그 색으로 그리게 함. 키는 `OPENAI_API_KEY` 또는 `../balkoban/.env` |
| `web/` | GitHub Pages용 EmulatorJS 페이지 + ROM. `./build.sh web`으로 ROM을 복사해 커밋/푸시하면 `.github/workflows/pages.yml`이 배포 |
| `tools/illcheck.py` | 다시 그린 그림이 NES 규칙(색, 16x16 칸당 3색, 팔레트 4개, 타일 255+82개)을 지키는지 검사, 위반 칸을 표시한 그림 출력 |
| `tools/test_ill.py` | 일러스트 데이터 크기/타일 예산, 밑그림이 정확 변환을 그대로 통과하는지 |
| `tools/test_save.py` | 진행 후 $6000 페이지를 새로 켠 기계에 옮겨 복원 확인, 깨진 세이브는 무시, ERASE SAVE 취소/삭제 |
| `tools/test_story.py` | STORY MODE로 13장면 75페이지를 넘기며 대사와 그림을 Python으로 그린 기대값과 픽셀 단위 비교(IRQ 분할 위치 포함), 크레디트, C 스택 확인 |
| `tools/test_sound.py` | 14곡을 실제 ROM에서 재생해 APU 출력이 MSX 드라이버 모델과 프레임 단위로 같은지 비교, 효과음 확인 |
| `tools/drive.py` | 버튼 스크립트 + 스크린샷 |
| `tools/fceux_smoke.lua` | FCEUX 교차 확인 |
| `tools/gfx2nes.py` | 타일셋, 캐릭터, 글꼴 → CHR. 미리보기 `build/gfx_preview.png` |
| `art/font8.txt` | 8x8 글꼴 (C-BIOS, BSD 계열 라이선스) |

PPU 규칙: 렌더링이 켜진 동안에는 NMI만 PPU에 씁니다. C 코드는 버퍼(`pal_buf` 등)에 써 두고 NMI가 VBlank에 반영합니다. 화면 전체를 다시 그릴 때는 `ppu_off()` 후 직접 쓰고 `ppu_on()`으로 돌아옵니다.

## 그래픽과 크레디트

- 타일: DANI MACCARI "Sokoban - Free Tileset" (재배포 금지라 원본 PNG는 저장소에 없음. 변환 결과 `src/gen/gfx.c`만 커밋)
- 캐릭터: @route1rodent "16x16 RPG characters" (CC BY-SA 3.0)
- 글꼴: C-BIOS (C-BIOS Association, BSD 계열 라이선스)
- 레벨: Jordi Domènech 외 (MSX판과 같음)

배경 팔레트: P0 벽, P1 풀 바닥(챕터마다 색 교체), P2 상자, P3 글자·목표 칸·목표 위 상자. 캐릭터는 스프라이트 팔레트 두 장을 겹친 8x16 스프라이트 4개입니다.

## 일러스트 다시 그리기

그림 출처 우선순위: `art/ill/NAME.png`(손으로 다시 그린 도트, 그대로 변환) > `art/ill/gen/NAME.png`(`ill_imagegen.py`로 생성, 계획 팔레트에서 출발해 맞춘 자동 변환) > MSX판 원화(자동 변환). 지금 17장은 모두 생성 그림에서 변환한 것입니다.

1. `./build.sh`를 한 번 실행하면 `art/ill/auto/NAME.png`에 자동 변환본(256x144)이 생깁니다. 이걸 밑그림으로 씁니다.
2. Aseprite 등에서 NES 팔레트로 다시 그려 `art/ill/NAME.png`로 저장합니다.
   - 색 0은 검정(0x0F)으로 모든 칸이 공유. 16x16 칸마다 검정 + 3색까지, 전체 팔레트 4개.
   - 팔레트 하나에는 흰색(0x30)과 노랑(0x38)이 꼭 들어가야 함(대사창이 씀).
   - 서로 다른 8x8 타일은 분할선 위 255개 + 아래 82개까지. 분할선은 자동으로 정해짐.
   - 자동 변환본은 타일 예산을 꽉 채워 쓰므로, 고칠 때는 면을 단순하게 정리해 타일 수를 줄여야 합니다.
3. `tools/.venv/bin/python tools/illcheck.py art/ill/NAME.png`로 검사하고, 통과하면 `./build.sh`가 그 그림을 씁니다.

`art/ill/`은 git에 넣지 않습니다(MSX판 원화와 같은 방침). 변환된 데이터 `src/gen/ill/*.bin`은 커밋되어 있어 원화 없이도 빌드됩니다.
