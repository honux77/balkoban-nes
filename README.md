# BALKOBAN (NES)

MSX2 소코반 [balkoban](../balkoban)의 패미컴(NES) 포팅. 계획은 [docs/nes-port-plan.md](docs/nes-port-plan.md).

현재: **0단계** — MMC3 부팅, NMI, 팔레트 업로드, CHR-RAM 쓰기 확인용 테스트 화면.

## 카트리지 구성

MMC3 (mapper 4), PRG-ROM 512KB, CHR-RAM 8KB, PRG-RAM 8KB, NES 2.0 헤더.

## 빌드

필요한 것: [cc65](https://cc65.github.io/) (`brew install cc65`), Python 3.

```
./build.sh          # build/balkoban.nes
./build.sh snap     # 빌드 후 헤드리스로 120프레임 실행, build/snap.png 저장
```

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
| `src/nes/nes.h` | C에서 쓰는 하드웨어 계층 선언 |
| `src/main.c` | 게임 (지금은 부팅 테스트) |
| `tools/snap.py` | 헤드리스 실행 + 스크린샷 |

PPU 규칙: 렌더링이 켜진 동안에는 NMI만 PPU에 씁니다. C 코드는 버퍼(`pal_buf` 등)에 써 두고 NMI가 VBlank에 반영합니다. 화면 전체를 다시 그릴 때는 `ppu_off()` 후 직접 쓰고 `ppu_on()`으로 돌아옵니다.
