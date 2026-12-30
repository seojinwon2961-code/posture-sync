
import cv2
import mediapipe as mp
import math
import time
import csv
import numpy as np

from pathlib import Path
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont


# =====================================
# 기본 설정
# =====================================

BASE_DIR = Path(__file__).resolve().parent
CSV_FILE = BASE_DIR / "posture_records.csv"
FONT_PATH = Path("C:/Windows/Fonts/malgun.ttf")

GOOD_SCORE = 80
CAUTION_SCORE = 60
WARNING_SECONDS = 5

SHOULDER_TILT_LIMIT = 0.10
HEAD_TILT_LIMIT = 0.10

# 카메라 영상 크기
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480

# 오른쪽 정보 패널 너비
PANEL_WIDTH = 340

# 색상은 RGB 순서
WHITE = (245, 245, 245)
GRAY = (170, 180, 190)
GREEN = (65, 230, 125)
YELLOW = (255, 210, 65)
RED = (255, 85, 85)
BACKGROUND = (24, 28, 36)
CARD_COLOR = (37, 43, 54)


# =====================================
# 한글 폰트
# =====================================

def load_font(size):
    if not FONT_PATH.exists():
        raise FileNotFoundError(
            f"한글 폰트가 없습니다: {FONT_PATH}"
        )

    return ImageFont.truetype(
        str(FONT_PATH),
        size
    )


FONT_TITLE = load_font(26)
FONT_NORMAL = load_font(21)
FONT_SMALL = load_font(17)


# =====================================
# CSV 저장
# =====================================

def save_measurement_record(
    start_datetime,
    duration,
    average_score,
    result
):
    write_header = (
        not CSV_FILE.exists()
        or CSV_FILE.stat().st_size == 0
    )

    with open(
        CSV_FILE,
        "a",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.writer(file)

        if write_header:
            writer.writerow([
                "날짜",
                "시작 시간",
                "측정 시간(초)",
                "평균 점수",
                "결과"
            ])

        writer.writerow([
            start_datetime.strftime("%Y-%m-%d"),
            start_datetime.strftime("%H:%M:%S"),
            f"{duration:.1f}",
            f"{average_score:.1f}",
            result
        ])


# =====================================
# 기울기 계산
# =====================================

def calculate_tilt_ratio(point1, point2):
    dx = point1[0] - point2[0]
    dy = point1[1] - point2[1]

    distance = math.hypot(dx, dy)

    if distance <= 0:
        return 0.0

    return abs(dy) / distance


# =====================================
# 자세 교정 안내
# =====================================

def get_correction_message(
    shoulder_tilt,
    head_tilt
):
    shoulder_bad = (
        shoulder_tilt > SHOULDER_TILT_LIMIT
    )

    head_bad = (
        head_tilt > HEAD_TILT_LIMIT
    )

    if shoulder_bad and head_bad:
        return [
            "머리와 어깨 자세를",
            "교정해주세요!"
        ]

    elif shoulder_bad:
        return [
            "양쪽 어깨의 높이를",
            "맞춰주세요!"
        ]

    elif head_bad:
        return [
            "머리를 바르게",
            "세워주세요!"
        ]

    else:
        return [
            "바른 자세를 잘",
            "유지하고 있습니다!"
        ]


# =====================================
# 정보 패널 출력 함수
# =====================================

def draw_text(
    draw,
    text,
    x,
    y,
    font=FONT_NORMAL,
    color=WHITE
):
    draw.text(
        (x, y),
        str(text),
        font=font,
        fill=color
    )


def draw_card(draw, x, y, width, height):
    draw.rounded_rectangle(
        (
            x,
            y,
            x + width,
            y + height
        ),
        radius=12,
        fill=CARD_COLOR
    )


def create_dashboard(
    frame,
    posture_status,
    score,
    shoulder_tilt,
    head_tilt,
    correction_lines,
    correction_color,
    status_color,
    bad_posture_duration,
    measurement_running,
    measurement_finished,
    measurement_start_time,
    average_score,
    measurement_duration,
    measurement_result,
    save_success
):
    height, width = frame.shape[:2]

    # 카메라 영상을 RGB로 변환
    frame_rgb = cv2.cvtColor(
        frame,
        cv2.COLOR_BGR2RGB
    )

    # 오른쪽 패널을 포함한 전체 화면 생성
    total_width = width + PANEL_WIDTH

    canvas = Image.new(
        "RGB",
        (total_width, height),
        BACKGROUND
    )

    camera_image = Image.fromarray(frame_rgb)

    # 카메라 영역에는 정보 패널을 겹치지 않음
    canvas.paste(
        camera_image,
        (0, 0)
    )

    draw = ImageDraw.Draw(canvas)

    panel_x = width
    margin = 14
    x = panel_x + margin
    card_width = PANEL_WIDTH - margin * 2

    # ---------------------------------
    # 상단 제목
    # ---------------------------------

    draw_text(
        draw,
        "PostureSync",
        x + 8,
        10,
        FONT_TITLE
    )

    draw_text(
        draw,
        "실시간 자세 분석 시스템",
        x + 8,
        43,
        FONT_SMALL,
        GRAY
    )

    # ---------------------------------
    # 자세 분석 카드
    # ---------------------------------

    draw_card(
        draw,
        x,
        76,
        card_width,
        148
    )

    draw_text(
        draw,
        "자세 분석 결과",
        x + 12,
        84,
        FONT_NORMAL
    )

    draw_text(
        draw,
        f"상태: {posture_status}",
        x + 12,
        113,
        FONT_NORMAL,
        status_color
    )

    score_text = (
        f"{score} / 100"
        if score is not None
        else "측정 불가"
    )

    draw_text(
        draw,
        f"점수: {score_text}",
        x + 12,
        142,
        FONT_NORMAL,
        status_color
    )

    draw_text(
        draw,
        f"어깨 기울기: {shoulder_tilt:.2f}",
        x + 12,
        174,
        FONT_SMALL,
        GRAY
    )

    draw_text(
        draw,
        f"머리 기울기: {head_tilt:.2f}",
        x + 12,
        198,
        FONT_SMALL,
        GRAY
    )

    # ---------------------------------
    # 자세 교정 카드
    # ---------------------------------

    draw_card(
        draw,
        x,
        233,
        card_width,
        96
    )

    draw_text(
        draw,
        "자세 교정 안내",
        x + 12,
        241,
        FONT_NORMAL
    )

    for index, line in enumerate(correction_lines):
        draw_text(
            draw,
            line,
            x + 12,
            272 + index * 25,
            FONT_SMALL,
            correction_color
        )

    # ---------------------------------
    # 측정 상태 카드
    # ---------------------------------

    draw_card(
        draw,
        x,
        338,
        card_width,
        132
    )

    if measurement_running:
        elapsed = (
            time.monotonic()
            - measurement_start_time
        )

        lines = [
            "측정 상태: 측정 중",
            f"측정 시간: {elapsed:.1f}초",
            "E 키: 측정 종료"
        ]

    elif measurement_finished:
        if average_score is not None:
            avg_text = (
                f"평균 점수: {average_score:.1f}점"
            )
        else:
            avg_text = "평균 점수: 측정 불가"

        lines = [
            "측정 상태: 완료",
            avg_text,
            f"측정 시간: {measurement_duration:.1f}초",
            f"결과: {measurement_result}",
            (
                "CSV 저장 완료"
                if save_success
                else "CSV 저장 안 됨"
            )
        ]

    else:
        lines = [
            "측정 상태: 대기 중",
            "S 키: 측정 시작",
            "E 키: 측정 종료",
            "Q 키: 프로그램 종료"
        ]

    for index, line in enumerate(lines):
        draw_text(
            draw,
            line,
            x + 12,
            347 + index * 23,
            FONT_SMALL,
            WHITE
        )

    # ---------------------------------
    # 카메라 영역 경고 표시
    # ---------------------------------

    if bad_posture_duration >= WARNING_SECONDS:
        draw.rounded_rectangle(
            (
                12,
                height - 58,
                width - 12,
                height - 12
            ),
            radius=10,
            fill=(160, 25, 30)
        )

        draw_text(
            draw,
            "경고! 바른 자세로 앉아주세요!",
            25,
            height - 52,
            FONT_NORMAL,
            WHITE
        )

    # Pillow -> OpenCV
    result = cv2.cvtColor(
        np.array(canvas),
        cv2.COLOR_RGB2BGR
    )

    return result


# =====================================
# 메인 프로그램
# =====================================

def main():
    mp_pose = mp.solutions.pose
    mp_drawing = mp.solutions.drawing_utils

    pose = mp_pose.Pose(
        static_image_mode=False,
        model_complexity=1,
        smooth_landmarks=True,
        enable_segmentation=False,
        min_detection_confidence=0.5,
        min_tracking_confidence=0.5
    )

    cap = cv2.VideoCapture(0)

    if not cap.isOpened():
        print("카메라를 열 수 없습니다.")
        pose.close()
        return

    cap.set(
        cv2.CAP_PROP_FRAME_WIDTH,
        CAMERA_WIDTH
    )

    cap.set(
        cv2.CAP_PROP_FRAME_HEIGHT,
        CAMERA_HEIGHT
    )

    bad_posture_start_time = None

    measurement_running = False
    measurement_finished = False
    measurement_start_time = None
    measurement_start_datetime = None

    score_records = []

    average_score = None
    measurement_duration = 0
    measurement_result = None
    save_success = False

    print("PostureSync 실행")
    print("S: 측정 시작")
    print("E: 측정 종료")
    print("Q: 종료")

    try:
        while True:
            ret, frame = cap.read()

            if not ret:
                print("카메라 영상을 가져올 수 없습니다.")
                break

            # 카메라 크기를 일정하게 유지
            frame = cv2.resize(
                frame,
                (CAMERA_WIDTH, CAMERA_HEIGHT)
            )

            frame = cv2.flip(frame, 1)

            height, width = frame.shape[:2]

            rgb_frame = cv2.cvtColor(
                frame,
                cv2.COLOR_BGR2RGB
            )

            results = pose.process(rgb_frame)

            shoulder_tilt = 0.0
            head_tilt = 0.0
            score = None

            posture_status = "인식 대기"
            status_color = WHITE

            correction_lines = [
                "카메라 정면에",
                "앉아주세요."
            ]

            correction_color = WHITE
            bad_posture_duration = 0

            if results.pose_landmarks:
                mp_drawing.draw_landmarks(
                    frame,
                    results.pose_landmarks,
                    mp_pose.POSE_CONNECTIONS
                )

                landmarks = (
                    results.pose_landmarks.landmark
                )

                left_shoulder = landmarks[
                    mp_pose.PoseLandmark.LEFT_SHOULDER.value
                ]

                right_shoulder = landmarks[
                    mp_pose.PoseLandmark.RIGHT_SHOULDER.value
                ]

                left_ear = landmarks[
                    mp_pose.PoseLandmark.LEFT_EAR.value
                ]

                right_ear = landmarks[
                    mp_pose.PoseLandmark.RIGHT_EAR.value
                ]

                ls = (
                    int(left_shoulder.x * width),
                    int(left_shoulder.y * height)
                )

                rs = (
                    int(right_shoulder.x * width),
                    int(right_shoulder.y * height)
                )

                le = (
                    int(left_ear.x * width),
                    int(left_ear.y * height)
                )

                re = (
                    int(right_ear.x * width),
                    int(right_ear.y * height)
                )

                shoulder_tilt = calculate_tilt_ratio(
                    ls,
                    rs
                )

                head_tilt = calculate_tilt_ratio(
                    le,
                    re
                )

                # 기존 점수 계산
                shoulder_penalty = int(
                    shoulder_tilt * 150
                )

                head_penalty = int(
                    head_tilt * 100
                )

                score = 100
                score -= shoulder_penalty
                score -= head_penalty

                score = max(
                    0,
                    min(100, score)
                )

                if score >= GOOD_SCORE:
                    posture_status = "정상"
                    status_color = GREEN

                elif score >= CAUTION_SCORE:
                    posture_status = "주의"
                    status_color = YELLOW

                else:
                    posture_status = "경고"
                    status_color = RED

                correction_lines = get_correction_message(
                    shoulder_tilt,
                    head_tilt
                )

                if (
                    shoulder_tilt <= SHOULDER_TILT_LIMIT
                    and head_tilt <= HEAD_TILT_LIMIT
                ):
                    correction_color = GREEN
                else:
                    correction_color = YELLOW

                # 5초 이상 나쁜 자세 감지
                if score < GOOD_SCORE:
                    if bad_posture_start_time is None:
                        bad_posture_start_time = (
                            time.monotonic()
                        )

                    bad_posture_duration = (
                        time.monotonic()
                        - bad_posture_start_time
                    )

                else:
                    bad_posture_start_time = None

                # 측정 중 점수 저장
                if measurement_running:
                    score_records.append(score)

                # 어깨 강조
                cv2.circle(
                    frame,
                    ls,
                    10,
                    (255, 0, 0),
                    -1
                )

                cv2.circle(
                    frame,
                    rs,
                    10,
                    (0, 0, 255),
                    -1
                )

                cv2.line(
                    frame,
                    ls,
                    rs,
                    (0, 255, 255),
                    3
                )

                # 귀 강조
                cv2.circle(
                    frame,
                    le,
                    8,
                    (255, 255, 0),
                    -1
                )

                cv2.circle(
                    frame,
                    re,
                    8,
                    (255, 255, 0),
                    -1
                )

                cv2.line(
                    frame,
                    le,
                    re,
                    (255, 255, 0),
                    2
                )

                # 기존 빨간 경고 테두리
                if (
                    bad_posture_duration
                    >= WARNING_SECONDS
                ):
                    cv2.rectangle(
                        frame,
                        (5, 5),
                        (width - 5, height - 5),
                        (0, 0, 255),
                        8
                    )

            else:
                bad_posture_start_time = None

            # 새 화면 생성
            dashboard = create_dashboard(
                frame,
                posture_status,
                score,
                shoulder_tilt,
                head_tilt,
                correction_lines,
                correction_color,
                status_color,
                bad_posture_duration,
                measurement_running,
                measurement_finished,
                measurement_start_time,
                average_score,
                measurement_duration,
                measurement_result,
                save_success
            )

            cv2.imshow(
                "PostureSync - Dashboard",
                dashboard
            )

            key = cv2.waitKey(1) & 0xFF

            # S: 측정 시작
            if key == ord("s"):
                if not measurement_running:
                    measurement_running = True
                    measurement_finished = False

                    measurement_start_time = (
                        time.monotonic()
                    )

                    measurement_start_datetime = (
                        datetime.now()
                    )

                    score_records = []
                    average_score = None
                    measurement_duration = 0
                    measurement_result = None
                    save_success = False

                    bad_posture_start_time = None

                    print("측정을 시작했습니다.")

            # E: 측정 종료
            elif key == ord("e"):
                if measurement_running:
                    measurement_running = False
                    measurement_finished = True

                    measurement_duration = (
                        time.monotonic()
                        - measurement_start_time
                    )

                    if score_records:
                        average_score = (
                            sum(score_records)
                            / len(score_records)
                        )

                        if average_score >= GOOD_SCORE:
                            measurement_result = "GOOD"

                        elif average_score >= CAUTION_SCORE:
                            measurement_result = "CAUTION"

                        else:
                            measurement_result = "WARNING"

                        try:
                            save_measurement_record(
                                measurement_start_datetime,
                                measurement_duration,
                                average_score,
                                measurement_result
                            )

                            save_success = True
                            print("CSV 저장 완료")

                        except OSError as error:
                            save_success = False
                            print(
                                f"CSV 저장 오류: {error}"
                            )

                    else:
                        average_score = None
                        measurement_result = "측정 불가"
                        save_success = False

                        print(
                            "인식된 자세가 없어 "
                            "저장하지 않았습니다."
                        )

                    print("측정을 종료했습니다.")

                    print(
                        f"측정 시간: "
                        f"{measurement_duration:.1f}초"
                    )

                    if average_score is not None:
                        print(
                            f"평균 자세 점수: "
                            f"{average_score:.1f}점"
                        )

                    print(
                        f"최종 결과: "
                        f"{measurement_result}"
                    )

                    bad_posture_start_time = None

            # Q: 종료
            elif key == ord("q"):
                break

    finally:
        cap.release()
        pose.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
