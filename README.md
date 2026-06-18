# Korean Handwriting Font Pipeline (`khfont`)

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Platform: Windows](https://img.shields.io/badge/platform-Windows-lightgrey.svg)](#설치-windows)

내가 손으로 쓴 한글을 그대로 **완성형 한글 11,172자 TTF**로 만드는 로컬 파이프라인.
모든 단계가 오픈소스 Python (fontTools / defcon / ufo2ft / OpenCV / ReportLab / PyMuPDF) + potrace CLI 로만 돌아갑니다.

> 📄 어떤 결과물이 나오는지 미리 보고 싶다면 `templates/sample_template.pdf` 를 열어보세요 — 실제로 사용자가 손글씨를 채워 넣는 PDF 템플릿입니다.

## 핵심 아이디어

11,172자를 손으로 다 쓰는 건 비현실적이라, 사용자는 **호환 자모 67자(초성 19 + 중성 21 + 종성 27) + ASCII 64자 ≈ 131자**만 직접 씁니다.
파이프라인이 이를 모음 방향에 따라 6가지 placement 규칙으로 배치해서 11,172 음절을 자동 합성합니다.

> `config.yaml`의 `build.mode: "direct"`로 바꾸면 직접 쓴 자모만 폰트화하는 MVP 모드도 지원합니다.

## 디렉토리 구조

```
korean-handwriting-font\
├── config.yaml              # 모든 단계의 설정 단일 소스
├── requirements.txt
├── khfont\                  # 파이프라인 패키지
│   ├── characters.py        # 자모/음절/ASCII 정의 + 분해 알고리즘
│   ├── template_generator.py
│   ├── scan_processor.py    # 4-corner fiducial로 perspective 정렬
│   ├── glyph_normalizer.py  # 이진화·denoise·중앙정렬·정규화
│   ├── vectorizer.py        # potrace → SVG path
│   ├── jamo_composer.py     # 11,172 음절 placement 규칙
│   ├── font_builder.py      # SVG → UFO → TTF (fontTools)
│   └── utils.py
├── tests\                   # pytest — 단계별 단위 테스트
├── scripts\                 # PowerShell 진입점
│   ├── 1_make_template.ps1
│   ├── 2_process_scans.ps1
│   ├── 3_build_font.ps1
│   └── run_all.ps1
├── templates\               # 생성된 PDF 템플릿
├── input\                   # 사용자가 채워서 넣는 PDF/이미지
├── work\                    # 중간 산출물 (raw / clean / svg)
└── output\                  # 최종 TTF
```

## 설치 (Windows)

### 1) Python 3.10+ + 패키지

```powershell
cd C:\Users\afunn\OneDrive\Desktop\korean-handwriting-font
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2) potrace 설치 (벡터화에 필요)

[potrace 공식 사이트](https://potrace.sourceforge.net/#downloading)에서 Windows 바이너리 다운 → 적당한 경로에 압축 해제 →
`potrace.exe`가 있는 폴더를 `PATH`에 추가, 또는 `config.yaml`의 `vectorize.potrace_path`에 절대경로 지정.

확인:

```powershell
potrace --version
```

## 사용 흐름

### 1단계: 손글씨 템플릿 PDF 생성

```powershell
.\scripts\1_make_template.ps1
```

`templates\MyHandwriting_template.pdf` 가 생깁니다. 페이지마다:
- 4모서리에 검은 fiducial marker (스캔 정렬용)
- 셀마다 `#0001 U+3131` 같은 ID 라벨
- 옅은 회색 baseline / cap-height 가이드라인
- 시스템 폰트(맑은고딕 등)가 깔린 셀에는 참고용 글자가 흐릿하게 인쇄됨

### 2단계: iPad에서 채워 쓰기

iPad의 GoodNotes / Notability / Noteshelf 등에서 PDF 열고 셀 안에 직접 손글씨로 작성. baseline 위에 글자를 앉히세요.
다 쓰면 PDF로 export → `input\` 폴더로 옮기기.

**스캐너로 종이를 찍는 것도 가능합니다.** 4개 모서리 마커가 다 포함되도록만 찍어주세요 (회전·왜곡은 fiducial로 자동 보정).

### 3단계: 자동 처리

```powershell
.\scripts\2_process_scans.ps1
```

내부 순서:
1. `scan_processor.py` — fiducial 4개 검출 → perspective warp → 셀별 크롭 → `work\glyphs_raw\U03131.png` 식으로 저장
2. `glyph_normalizer.py` — Otsu 이진화 + morphological opening → ink bbox 추출 → 1000×1000 캔버스에 중앙 정렬
3. `vectorizer.py` — 각 bitmap을 potrace로 SVG path 변환 → `work\glyphs_svg\` + `manifest.json`

### 4단계: 폰트 빌드

```powershell
.\scripts\3_build_font.ps1
```

`jamo_composer`가 자모 placement 표대로 11,172 음절 합성 plan을 만들고, `font_builder`가 defcon UFO를 통해 `ufo2ft.compileTTF`로 TTF를 emit합니다. 결과:

```
output\MyHandwriting.ttf
```

Windows에서 더블클릭 → **설치** 클릭 하면 즉시 시스템 폰트로 사용 가능.

## 자모 합성 규칙

`khfont/jamo_composer.py`의 `LAYOUTS` 표가 모든 음절의 골격을 결정합니다.
각 음절은 `_components_for(L, V, T)`를 거쳐 **2~4 컴포넌트**로 분해됩니다.

### 모음 그룹별 5개 레이아웃 (각각 받침 유무 × 2 = 10개)

| 그룹 | 모음 | 받침 없음 | 받침 있음 |
|---|---|---|---|
| 세로 | ㅏㅑㅓㅕㅣㅐㅔㅒㅖ | `[L 좌 48%][V 우 50%]` | L·V 위 68%로 압축 + `[T 아래 30%]` |
| 가로 | ㅗㅛㅜㅠㅡ | `[L 상 48%]` / `[V 하 50%]` | L 위 35% / V 중간 29% / `[T 하 32%]` 3단 |
| 복합 ㅗ형 | ㅘㅙㅚ | `[L 좌상][V1=ㅗ 좌하][V2=ㅏ/ㅐ/ㅣ 우 전체]` | L·V1·V2 위 + `[T 하 30%]` |
| 복합 ㅜ형 | ㅝㅞㅟ | `[L 좌상][V1=ㅜ 중좌][V2=ㅓ/ㅔ/ㅣ 우]` | + 받침 |
| 복합 ㅢ | ㅢ | `[L 상][V1=ㅡ 중][V2=ㅣ 우]` | + 받침 |

### 복합 받침 (겹받침)

11개 겹받침(ㄳㄵㄶㄺㄻㄼㄽㄾㄿㅀㅄ)은 T 박스를 **좌우 절반으로 split**해서
사용자가 쓴 두 개의 단자모를 나란히 그립니다. (`_split_final_horizontally`)

### 받침 유무에 따른 중성 압축

받침 있는 음절은 L·V를 위쪽으로 약 32 % 이동·축소해 아래에 T 자리 확보.
받침 없는 음절은 L·V가 em 박스 전체 높이를 차지.

### 베이스라인 / advance width

- 모든 컴포넌트는 target 박스 안에서 **bottom-align** (수평은 center) → 모든 음절이 동일 em y = 0 (baseline)에 발 붙임.
- `font.default_advance` 한 값으로 모든 글자(`uniXXXX`)의 advance width를 통일.
- `build.glyph_em_box` 는 좌우 패딩 50 + baseline 0 + 상한 750 으로, 인접 음절 간 살짝의 sidebearing 확보.

### 손글씨 위치 변형 (jitter)

음절마다 미세하게 흔들어서 기계적으로 안 보이게:

```yaml
build:
  jitter:
    enabled: true
    position_strength: 0.015   # ±1.5 % of box dimension
    scale_strength: 0.025      # ±2.5 % scale
```

**Codepoint 시드로 결정적**: `과` 글자는 매번 같은 자리에 같은 흔들림. 비활성화하려면 `enabled: false`.

### 미세 조정 포인트

| 문제 | 어디를 만지는가 |
|---|---|
| 자모 사이 간격이 너무 벌어짐 | `LAYOUTS`의 L 박스 우측 x1 늘리기 (예: 0.48 → 0.52) |
| 받침이 너무 작음 | T 박스 y1 올리기 (예: 0.30 → 0.34) |
| ㅘ류 음절이 어색 | `composite_o` 의 V1/V2 박스 비율 조정 |
| 흔들림이 어지러움 | `position_strength`/`scale_strength` 줄이기 |
| 베이스라인이 안 맞음 | `glyph_normalizer`에서 `baseline_ratio` 사용해 bitmap의 ink-bottom을 명시적 baseline에 정렬 (v3 예정) |

## 테스트 실행

```powershell
pytest -q
```

각 단계 단위 테스트:
- `test_characters.py` — 자모/음절 카운트 + 분해 정확성
- `test_template_generator.py` — PDF 산출 확인
- `test_scan_processor.py` — 합성 페이지에서 fiducial 검출 + warp
- `test_normalizer.py` — 빈/잉크 이미지 정규화 결과
- `test_vectorizer.py` — SVG 파서, potrace 호출 (potrace 미설치 시 skip)
- `test_composer.py` — 11,172 plan + placement 키 커버리지
- `test_font_builder.py` — SVG-d 파서 + 합성 manifest로 실제 TTF 빌드

## config.yaml 주요 항목

```yaml
font.family_name        # 폰트 이름
font.units_per_em       # 1000 권장 (TrueType 표준)
template.cols           # 페이지당 열 수
template.cell_size_mm   # 셀 한 변 길이 (mm)
template.baseline_ratio # 셀 안에서 baseline 위치 (0..1)
normalize.out_size      # 정규화 후 비트맵 변 길이 (px)
normalize.margin_ratio  # 셀 가장자리 여백 비율
vectorize.potrace_path  # potrace 절대경로 또는 "potrace" (PATH)
vectorize.turdsize      # 노이즈 스페클 무시 픽셀 임계
build.mode              # "compose" | "direct"
build.glyph_em_box      # 자모를 배치할 em 박스 (x0,y0,x1,y1)
```

## 트러블슈팅

| 증상 | 원인 / 해결 |
|---|---|
| `only 0 fiducial markers found` | 스캔에 4개 모서리가 다 안 들어옴 → 다시 찍기 |
| `potrace not found` | PATH에 없음 → config의 `vectorize.potrace_path`에 절대경로 |
| 빌드된 폰트 글자가 다 겹쳐 보임 | `glyph_em_box`가 너무 작거나 `LAYOUTS`의 박스가 겹침 |
| 자모가 너무 작게 나옴 | `template.cell_size_mm` 키우거나, `normalize.margin_ratio` 줄이기 |
| 한글 음절 일부 누락 | 해당 자모 셀이 비어있거나 인식 실패 → `work\glyphs_raw\U0nnnn.png` 확인 |

## 확장 방향

- **위치별 자모 변형 추가** — 현재는 1자모=1형상. 받침일 때와 초성일 때를 다르게 쓰고 싶다면 `characters.FINALS_COMPAT`을 별도 변형으로 분리하고 템플릿/builder에서 분기.
- **kerning/connection** — 자모 간 접합부 보정은 미구현. `font_builder`에서 placement box를 미세하게 겹쳐 그리거나, 자모별 부위별 분해(자음 머리/세로획 등)로 확장 가능.
- **OpenType 기능** — `ufo2ft`는 `liga`/`calt`/`vert` 등 OpenType feature 컴파일도 지원. UFO `features.fea` 작성하면 자동 반영.
- **FontForge 대체 빌더** — `font_builder.py`를 `fontforge`-cli 사용 버전으로 갈아끼우려면 SVG → glif → sfd 흐름을 추가하면 됨. 현재 fontTools 경로는 외부 의존성이 적고 Windows에서도 잘 동작.

## 라이선스 / 출처

이 파이프라인 코드는 **Apache License 2.0**으로 배포됩니다. 자세한 조건은 `LICENSE` 파일을, 외부 의존 라이브러리 목록은 `NOTICE` 파일을 참고하세요.

빌드된 **폰트(.ttf 결과물)의 저작권은 손글씨를 직접 쓴 본인에게 귀속**됩니다. 이 파이프라인은 단지 사용자의 손글씨를 폰트 파일 형식으로 변환하는 도구일 뿐이며, 그 결과물에는 권리를 주장하지 않습니다. `config.yaml`의 `copyright` 필드에 본인 이름·연도를 채워 넣으세요.

## 기여

버그 리포트·개선 제안 환영합니다. GitHub Issues 또는 Pull Request로 보내주세요. 큰 변경은 Issue를 먼저 열어 논의해주시면 좋습니다.
