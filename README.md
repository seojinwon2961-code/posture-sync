
# PostureSync

## 프로젝트 소개

PostureSync는 웹캠을 활용하여 사용자의 자세를 실시간으로 분석하고,
올바른 자세 유지를 지원하는 자세 측정 및 분석 프로그램입니다.

별도의 센서 없이 카메라와 인체 랜드마크 분석 기술을 활용하여
사용자의 자세를 점수화하고 측정 결과를 시각적으로 제공합니다.

## 개발 정보

- 개발자: 서진원
- 개발 기간: 2026.09 ~ 2026.10
- 개발 인원: 1인
- 프로젝트 구분: 대학교 전공 프로젝트
- 개발 상태: 개발 완료

## 기술 스택

- Python
- OpenCV
- MediaPipe
- NumPy
- Matplotlib
- CSV / JSON
- Visual Studio Code
- Git / GitHub

## 주요 기능

- 웹캠 기반 실시간 인체 랜드마크 분석
- 사용자 자세 분석 및 점수화
- 부정확한 자세 감지 및 경고
- 개인별 기준 자세 설정
- 측정 시간, 평균 점수 및 바른 자세 유지율 확인
- 측정 결과 CSV 파일 저장
- 측정 회차 및 기록 관리
- 자세 측정 결과 그래프 시각화

## 주요 파일 구성

| 파일명 | 설명 |
|---|---|
| posture_detection.py | 실시간 자세 분석 및 측정 프로그램 |
| record_viewer.py | 측정 기록 조회 및 시각화 |
| camera_test.py | 웹캠 연결 및 작동 테스트 |
| requirements.txt | 실행에 필요한 Python 라이브러리 목록 |

## 실행 방법

Python 3.11 및 웹캠 사용 환경을 권장합니다.

필요한 라이브러리를 설치합니다.

```bash
pip install -r requirements.txt
```

자세 분석 프로그램을 실행합니다.

```bash
python posture_detection.py
```

측정 기록 조회 프로그램을 실행합니다.

```bash
python record_viewer.py
```

## 개발 성과

컴퓨터 비전 기술을 활용하여 실시간 자세 분석 및 측정 기능을
구현하였습니다.

자세 점수화, 사용자 경고, 데이터 저장 및 시각화 기능을
구현하며 영상 처리와 데이터 분석 기술에 대한 이해를 높였습니다.

## 개발자

- 이름: 서진원 (SEO JINWON)
- 소속: 협성대학교 소프트웨어공학과
- GitHub: https://github.com/seojinwon2961-code
