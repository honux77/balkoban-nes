# BALKOBAN (NES)

MSX2 소코반 [balkoban](../balkoban)의 패미컴(NES) 포팅. 계획은 [docs/nes-port-plan.md](docs/nes-port-plan.md).

현재: **1단계** — MSX판 콘텐츠(레벨, 풀이, 음악)를 가져와 PRG 뱅크에 배치하고, ROM에서 읽히는지 테스트.

## 카트리지 구성

MMC3 (mapper 4), PRG-ROM 512KB, CHR-RAM 8KB, PRG-RAM 8KB, NES 2.0 헤더.

## 빌드

필요한 것: [cc65](https://cc65.github.io/) (`brew install cc65`), Python 3.

```
./build.sh          # build/balkoban.nes
./build.sh snap     # 빌드 후 헤드리스로 120프레임 실행, build/snap.png 저장
./build.sh test     # 빌드 후 tools/test_data.py (ROM에서 데이터 읽기 + MSX판과 비교)
./build.sh run      # 빌드 후 FCEUX로 실행
```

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
| 1 | $A000 | 레벨 격자 + 풀이 (7.1KB) |
| 3, 5 | $A000 | 음악 바이트 코드 (곡 단위로 나눔) |
| 62, 63 | $C000-$FFFF 고정 | 코드, 자주 쓰는 표(PAR, 챕터 이름, 곡 표, 주파수표) |

데이터는 홀수 뱅크(링크 주소 $A000)에 두고 `bank_copy()`로 RAM에 복사해서 씁니다. $8000 창(짝수 뱅크)은 나중에 뱅크 코드용으로 남겨 둡니다.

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
| `src/gen/` | `data/`에서 생성한 레벨, 풀이, 음악 (직접 수정 금지) |
| `data/` | MSX판에서 가져온 콘텐츠 원본 (직접 수정 금지) |
| `src/nes/nes.h` | C에서 쓰는 하드웨어 계층 선언 |
| `src/main.c` | 게임 (지금은 데이터 테스트) |
| `tools/snap.py` | 헤드리스 실행 + 스크린샷 |
| `tools/test_data.py` | ROM의 뱅크 데이터 확인, MSX판과 비교 |

PPU 규칙: 렌더링이 켜진 동안에는 NMI만 PPU에 씁니다. C 코드는 버퍼(`pal_buf` 등)에 써 두고 NMI가 VBlank에 반영합니다. 화면 전체를 다시 그릴 때는 `ppu_off()` 후 직접 쓰고 `ppu_on()`으로 돌아옵니다.
