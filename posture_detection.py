import cv2
import mediapipe as mp
import numpy as np
import math
import time
import csv
import os
import json
import tempfile
import threading
import winsound

from pathlib import Path
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont


# ==================================================
# 1. 기본 설정
# ==================================================

BASE_DIR = Path(__file__).resolve().parent

CSV_FILE = BASE_DIR / "posture_records.csv"
DETAIL_FILE = BASE_DIR / "posture_detail_records.csv"
HISTORY_DIR = BASE_DIR / "history"
CALIBRATION_FILE = BASE_DIR / "posture_calibration.json"

CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480
PANEL_WIDTH = 360

GOOD_SCORE = 80
CAUTION_SCORE = 60

WARNING_SECONDS = 5
ALARM_INTERVAL = 8
GROUP_LIMIT = 10

CALIBRATION_SECONDS = 3.0
MIN_CALIBRATION_SAMPLES = 15
MIN_VISIBILITY = 0.60
MAX_CALIBRATION_SPREAD = 0.045

SHOULDER_TILT_LIMIT = 0.10
HEAD_TILT_LIMIT = 0.10

BG = (18, 23, 32)
CARD = (32, 40, 53)
WHITE = (245, 247, 250)
GRAY = (165, 177, 194)
GREEN = (70, 225, 135)
YELLOW = (255, 204, 70)
RED = (255, 85, 95)
BAR_BG = (65, 75, 90)

CSV_COLUMNS = [
    "날짜",
    "시작 시간",
    "측정 시간(초)",
    "평균 점수",
    "결과",
    "바른 자세 유지율(%)"
]

DETAIL_COLUMNS = [
    "날짜",
    "시작 시간",
    "그룹",
    "회차",
    "어깨 기울어짐 시간(초)",
    "머리 기울어짐 시간(초)",
    "동시 기울어짐 시간(초)",
    "최장 나쁜 자세 시간(초)"
]


# ==================================================
# 2. 한글 폰트
# ==================================================

FONT_PATH = Path("C:/Windows/Fonts/malgun.ttf")


def load_font(size):
    if not FONT_PATH.exists():
        raise FileNotFoundError(
            f"한글 폰트를 찾을 수 없습니다: {FONT_PATH}"
        )

    return ImageFont.truetype(str(FONT_PATH), size)


FONT_TITLE = load_font(25)
FONT_SCORE = load_font(51)
FONT_NORMAL = load_font(20)
FONT_SMALL = load_font(16)
FONT_TINY = load_font(14)


# ==================================================
# 3. CSV 파일 관리
# ==================================================

def read_csv_file(path):
    if not path.exists() or path.stat().st_size == 0:
        return [], list(CSV_COLUMNS)

    with open(
        path,
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)
        columns = reader.fieldnames or []

        if not all(
            name in columns
            for name in CSV_COLUMNS[:5]
        ):
            raise ValueError(
                "CSV 열 이름이 예상과 다릅니다."
            )

        return list(reader), columns


def write_csv_file(path, rows, columns):
    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            newline="",
            encoding="utf-8-sig",
            prefix="posture_temp_",
            suffix=".csv",
            dir=path.parent,
            delete=False
        ) as file:

            temp_path = Path(file.name)

            writer = csv.DictWriter(
                file,
                fieldnames=columns,
                extrasaction="ignore"
            )

            writer.writeheader()
            writer.writerows(rows)

            file.flush()
            os.fsync(file.fileno())

        os.replace(
            temp_path,
            path
        )

    finally:
        if (
            temp_path is not None
            and temp_path.exists()
        ):
            temp_path.unlink()


def get_archived_groups():
    if not HISTORY_DIR.exists():
        return []

    numbers = []

    for folder in HISTORY_DIR.iterdir():

        if not folder.is_dir():
            continue

        if not folder.name.startswith("group_"):
            continue

        number_text = folder.name[6:]

        if number_text.isdigit():

            if (folder / "records.csv").exists():
                numbers.append(
                    int(number_text)
                )

    return sorted(numbers)


def get_current_group_number():
    groups = get_archived_groups()

    if groups:
        return max(groups) + 1

    return 1


def get_current_record_count():
    rows, _ = read_csv_file(CSV_FILE)

    return len(rows)


def archive_completed_group():
    rows, columns = read_csv_file(CSV_FILE)

    if len(rows) < GROUP_LIMIT:
        return False

    group_number = get_current_group_number()

    folder = (
        HISTORY_DIR
        / f"group_{group_number:03d}"
    )

    archived_file = folder / "records.csv"

    if archived_file.exists():
        raise FileExistsError(
            f"보관 파일이 이미 존재합니다: "
            f"{archived_file}"
        )

    final_columns = list(CSV_COLUMNS)

    for column in columns:
        if column not in final_columns:
            final_columns.append(column)

    # 기존 10회 기록 먼저 보관
    write_csv_file(
        archived_file,
        rows,
        final_columns
    )

    # 보관 후 새 그룹 시작
    write_csv_file(
        CSV_FILE,
        [],
        final_columns
    )

    print()
    print("=" * 45)
    print(f"{group_number}그룹 측정 완료")
    print(f"보관 위치: {archived_file}")
    print(
        f"다음 측정: "
        f"{group_number + 1}그룹 1회차"
    )
    print("=" * 45)

    return True


def prepare_group():
    if get_current_record_count() >= GROUP_LIMIT:
        archive_completed_group()


def save_measurement(
    start_dt,
    duration,
    avg_score,
    result,
    good_ratio
):
    prepare_group()

    rows, columns = read_csv_file(CSV_FILE)

    final_columns = list(CSV_COLUMNS)

    for column in columns:
        if column not in final_columns:
            final_columns.append(column)

    rows.append({
        "날짜": start_dt.strftime("%Y-%m-%d"),
        "시작 시간": start_dt.strftime("%H:%M:%S"),
        "측정 시간(초)": f"{duration:.1f}",
        "평균 점수": f"{avg_score:.1f}",
        "결과": result,
        "바른 자세 유지율(%)": f"{good_ratio:.1f}"
    })

    write_csv_file(
        CSV_FILE,
        rows,
        final_columns
    )

    saved_group = get_current_group_number()
    saved_session = len(rows)

    if saved_session >= GROUP_LIMIT:
        archive_completed_group()

    return saved_group, saved_session


# ==================================================
# 4. 상세 분석 CSV 저장
# ==================================================

def save_detail_measurement(
    start_dt,
    group,
    session,
    detail
):
    """
    상세 분석 데이터는 별도 CSV에 저장한다.
    기존 posture_records.csv 구조는 변경하지 않는다.
    """

    DETAIL_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    new_file = (
        not DETAIL_FILE.exists()
        or DETAIL_FILE.stat().st_size == 0
    )

    with open(
        DETAIL_FILE,
        "a",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.writer(file)

        if new_file:
            writer.writerow(DETAIL_COLUMNS)

        writer.writerow([
            start_dt.strftime("%Y-%m-%d"),
            start_dt.strftime("%H:%M:%S"),
            group,
            session,
            f'{detail["shoulder"]:.1f}',
            f'{detail["head"]:.1f}',
            f'{detail["both"]:.1f}',
            f'{detail["longest_bad"]:.1f}'
        ])


# ==================================================
# 5. 개인별 기준 자세 저장
# ==================================================

def save_calibration(shoulder, head):
    data = {
        "version": 1,
        "shoulder_tilt": float(shoulder),
        "head_tilt": float(head),
        "created_at": datetime.now().isoformat(
            timespec="seconds"
        )
    }

    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix="calibration_temp_",
            suffix=".json",
            dir=BASE_DIR,
            delete=False
        ) as file:

            temp_path = Path(file.name)

            json.dump(
                data,
                file,
                ensure_ascii=False,
                indent=2
            )

            file.flush()
            os.fsync(file.fileno())

        os.replace(
            temp_path,
            CALIBRATION_FILE
        )

    finally:
        if (
            temp_path is not None
            and temp_path.exists()
        ):
            temp_path.unlink()


def load_calibration():
    if not CALIBRATION_FILE.exists():
        return None

    try:
        with open(
            CALIBRATION_FILE,
            "r",
            encoding="utf-8"
        ) as file:
            data = json.load(file)

        if data.get("version") != 1:
            raise ValueError(
                "지원하지 않는 기준값 버전"
            )

        shoulder = float(
            data["shoulder_tilt"]
        )

        head = float(
            data["head_tilt"]
        )

        if not (
            math.isfinite(shoulder)
            and math.isfinite(head)
            and abs(shoulder) <= 0.35
            and abs(head) <= 0.35
        ):
            raise ValueError(
                "기준값 범위 오류"
            )

        return {
            "shoulder": shoulder,
            "head": head
        }

    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        json.JSONDecodeError
    ) as error:

        print(
            f"기준 자세 불러오기 실패: {error}"
        )

        return None


# ==================================================
# 6. 자세 점수 계산
# ==================================================

def calculate_signed_tilt(point1, point2):
    dx = point1[0] - point2[0]
    dy = point1[1] - point2[1]

    distance = math.hypot(
        dx,
        dy
    )

    if distance <= 0:
        return 0.0

    return dy / distance


def calculate_score(
    shoulder_tilt,
    head_tilt
):
    score = (
        100
        - int(abs(shoulder_tilt) * 150)
        - int(abs(head_tilt) * 100)
    )

    return max(
        0,
        min(100, score)
    )


def get_status(score):
    if score is None:
        return "인식 대기", GRAY

    if score >= GOOD_SCORE:
        return "정상", GREEN

    if score >= CAUTION_SCORE:
        return "주의", YELLOW

    return "경고", RED


def get_result(score):
    if score >= GOOD_SCORE:
        return "GOOD"

    if score >= CAUTION_SCORE:
        return "CAUTION"

    return "WARNING"


def get_correction(
    shoulder_tilt,
    head_tilt
):
    shoulder_bad = (
        abs(shoulder_tilt)
        > SHOULDER_TILT_LIMIT
    )

    head_bad = (
        abs(head_tilt)
        > HEAD_TILT_LIMIT
    )

    if shoulder_bad and head_bad:
        return [
            "머리와 어깨 자세를",
            "교정해주세요!"
        ], YELLOW

    if shoulder_bad:
        return [
            "양쪽 어깨의 높이를",
            "맞춰주세요!"
        ], YELLOW

    if head_bad:
        return [
            "머리를 바르게",
            "세워주세요!"
        ], YELLOW

    return [
        "바른 자세를 잘",
        "유지하고 있습니다!"
    ], GREEN


# ==================================================
# 7. 경고음
# ==================================================

alarm_stop_event = threading.Event()
alarm_thread = None


def warning_beep_worker():
    try:
        for frequency in [
            1100,
            1400,
            1100
        ]:
            if alarm_stop_event.is_set():
                return

            winsound.Beep(
                frequency,
                250
            )

            if alarm_stop_event.wait(0.12):
                return

    except RuntimeError:
        winsound.PlaySound(
            "SystemHand",
            winsound.SND_ALIAS
            | winsound.SND_ASYNC
        )


def play_warning_sound():
    global alarm_thread

    if (
        alarm_thread is not None
        and alarm_thread.is_alive()
    ):
        return

    alarm_stop_event.clear()

    alarm_thread = threading.Thread(
        target=warning_beep_worker,
        daemon=True
    )

    alarm_thread.start()


def stop_warning_sound():
    alarm_stop_event.set()

    winsound.PlaySound(
        None,
        0
    )


# ==================================================
# 8. 화면 표시 도우미
# ==================================================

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


def draw_card(
    draw,
    x,
    y,
    width,
    height
):
    draw.rounded_rectangle(
        (
            x,
            y,
            x + width,
            y + height
        ),
        radius=13,
        fill=CARD
    )


def draw_progress_bar(
    draw,
    x,
    y,
    width,
    height,
    percent,
    color
):
    draw.rounded_rectangle(
        (
            x,
            y,
            x + width,
            y + height
        ),
        radius=height // 2,
        fill=BAR_BG
    )

    fill_width = int(
        width
        * max(0, min(100, percent))
        / 100
    )

    if fill_width > 0:
        draw.rounded_rectangle(
            (
                x,
                y,
                x + fill_width,
                y + height
            ),
            radius=height // 2,
            fill=color
        )


def format_duration(seconds):
    total = max(
        0,
        int(seconds)
    )

    hours, remainder = divmod(
        total,
        3600
    )

    minutes, seconds = divmod(
        remainder,
        60
    )

    if hours:
        return (
            f"{hours:02d}:"
            f"{minutes:02d}:"
            f"{seconds:02d}"
        )

    return (
        f"{minutes:02d}:"
        f"{seconds:02d}"
    )


def draw_tilt_indicator(
    draw,
    x,
    y,
    label,
    tilt,
    limit,
    detected
):
    if not detected:
        draw_text(
            draw,
            f"{label}  인식 대기",
            x,
            y,
            FONT_TINY,
            GRAY
        )

        draw_progress_bar(
            draw,
            x,
            y + 22,
            250,
            9,
            0,
            GRAY
        )

        return

    magnitude = abs(tilt)

    percent = min(
        100.0,
        magnitude
        / (limit * 2.0)
        * 100.0
    )

    if magnitude <= limit:
        state = "정상"
        color = GREEN

    elif magnitude <= limit * 1.5:
        state = "주의"
        color = YELLOW

    else:
        state = "기울어짐"
        color = RED

    draw_text(
        draw,
        f"{label}  {state}  "
        f"({magnitude:.3f})",
        x,
        y,
        FONT_TINY,
        color
    )

    draw_progress_bar(
        draw,
        x,
        y + 22,
        250,
        9,
        percent,
        color
    )


# ==================================================
# 9. 실시간 대시보드
# ==================================================

def create_dashboard(
    frame,
    score,
    shoulder_tilt,
    head_tilt,
    correction_lines,
    correction_color,
    bad_duration,
    good_duration,
    bad_posture_time,
    measuring,
    finished,
    start_time,
    avg_score,
    saved,
    sound_enabled,
    good_ratio,
    recognized_time,
    group_number,
    record_count,
    last_saved_info,
    calibration,
    calibrating,
    calibration_remaining,
    calibration_message
):
    height, width = frame.shape[:2]

    canvas = Image.new(
        "RGB",
        (
            width + PANEL_WIDTH,
            height
        ),
        BG
    )

    canvas.paste(
        Image.fromarray(
            cv2.cvtColor(
                frame,
                cv2.COLOR_BGR2RGB
            )
        ),
        (0, 0)
    )

    draw = ImageDraw.Draw(canvas)

    # ------------------------------------------
    # 어깨 / 머리 기울기 상태
    # 카메라 왼쪽 상단
    # ------------------------------------------

    draw.rounded_rectangle(
        (
            14,
            14,
            290,
            131
        ),
        radius=12,
        fill=BG
    )

    draw_text(
        draw,
        "어깨 / 머리 기울기 상태",
        27,
        20,
        FONT_SMALL,
        WHITE
    )

    draw_tilt_indicator(
        draw,
        27,
        49,
        "어깨",
        shoulder_tilt,
        SHOULDER_TILT_LIMIT,
        score is not None
    )

    draw_tilt_indicator(
        draw,
        27,
        91,
        "머리",
        head_tilt,
        HEAD_TILT_LIMIT,
        score is not None
    )

    # ------------------------------------------
    # 정상 / 나쁜 자세 누적 시간
    # 카메라 오른쪽 상단
    # ------------------------------------------

    if measuring and not calibrating:
        timer_left = width - 290

        draw.rounded_rectangle(
            (
                timer_left,
                14,
                width - 14,
                103
            ),
            radius=12,
            fill=BG
        )

        draw_text(
            draw,
            "실시간 자세 유지 시간",
            timer_left + 13,
            20,
            FONT_SMALL,
            WHITE
        )

        draw_text(
            draw,
            "정상 자세  "
            + format_duration(good_duration),
            timer_left + 13,
            49,
            FONT_SMALL,
            GREEN
        )

        draw_text(
            draw,
            "나쁜 자세  "
            + format_duration(bad_posture_time),
            timer_left + 13,
            75,
            FONT_TINY,
            RED if bad_posture_time > 0 else GRAY
        )

    # ------------------------------------------
    # 오른쪽 대시보드
    # ------------------------------------------

    x = width + 14
    card_width = PANEL_WIDTH - 28

    status, status_color = get_status(score)

    draw_text(
        draw,
        "PostureSync",
        x + 8,
        8,
        FONT_TITLE
    )

    draw_text(
        draw,
        "실시간 자세 분석 시스템",
        x + 8,
        40,
        FONT_TINY,
        GRAY
    )

    # 현재 자세 점수

    draw_card(
        draw,
        x,
        67,
        card_width,
        175
    )

    draw_text(
        draw,
        "현재 자세 점수",
        x + 14,
        77,
        FONT_SMALL,
        GRAY
    )

    draw.rounded_rectangle(
        (
            x + card_width - 92,
            77,
            x + card_width - 14,
            104
        ),
        radius=12,
        fill=BG
    )

    draw_text(
        draw,
        status,
        x + card_width - 76,
        79,
        FONT_SMALL,
        status_color
    )

    draw_text(
        draw,
        str(score)
        if score is not None
        else "--",
        x + 14,
        105,
        FONT_SCORE,
        status_color
    )

    draw_text(
        draw,
        "/ 100점",
        x + 116,
        135,
        FONT_SMALL,
        GRAY
    )

    draw_progress_bar(
        draw,
        x + 14,
        177,
        card_width - 28,
        10,
        score if score is not None else 0,
        status_color
    )

    draw_text(
        draw,
        f"어깨 기울기 {shoulder_tilt:.2f}",
        x + 14,
        197,
        FONT_TINY,
        GRAY
    )

    draw_text(
        draw,
        f"머리 기울기 {head_tilt:.2f}",
        x + 172,
        197,
        FONT_TINY,
        GRAY
    )

    # 자세 교정 안내

    draw_card(
        draw,
        x,
        249,
        card_width,
        91
    )

    draw_text(
        draw,
        "자세 교정 안내",
        x + 14,
        256,
        FONT_NORMAL
    )

    for index, line in enumerate(
        correction_lines
    ):
        draw_text(
            draw,
            line,
            x + 14,
            282 + index * 23,
            FONT_SMALL,
            correction_color
        )

    draw_text(
        draw,
        "소리 ON"
        if sound_enabled
        else "소리 OFF",
        x + card_width - 80,
        318,
        FONT_TINY,
        GREEN if sound_enabled else GRAY
    )

    # 측정 상태

    draw_card(
        draw,
        x,
        347,
        card_width,
        123
    )

    draw_text(
        draw,
        f"{group_number}그룹  |  "
        f"{record_count}/{GROUP_LIMIT}회 완료",
        x + 14,
        353,
        FONT_SMALL
    )

    if calibrating:
        mode_text = (
            f"기준 자세 측정 중 "
            f"{calibration_remaining:.1f}초"
        )
        mode_color = YELLOW

    elif calibration is not None:
        mode_text = "개인 기준 자세 적용 중"
        mode_color = GREEN

    else:
        mode_text = (
            "기본 점수 모드 | R 기준 설정"
        )
        mode_color = GRAY

    draw_text(
        draw,
        mode_text,
        x + 14,
        377,
        FONT_TINY,
        mode_color
    )

    if measuring or finished:
        ratio_text = (
            f"{good_ratio:.1f}%"
            if recognized_time > 0
            else "계산 중"
        )

        draw_text(
            draw,
            f"바른 자세 유지율 {ratio_text}",
            x + 14,
            397,
            FONT_SMALL,
            GREEN
        )

        draw_progress_bar(
            draw,
            x + 14,
            422,
            card_width - 28,
            8,
            good_ratio,
            GREEN
        )

        if finished:
            avg_text = (
                f"{avg_score:.1f}점"
                if avg_score is not None
                else "측정 불가"
            )

            draw_text(
                draw,
                f"평균 {avg_text} | "
                f"{'저장 완료' if saved else '저장 실패'}",
                x + 14,
                437,
                FONT_TINY,
                GRAY
            )

        else:
            elapsed = (
                time.monotonic() - start_time
            )

            draw_text(
                draw,
                f"측정 중 {elapsed:.0f}초 | E 종료",
                x + 14,
                437,
                FONT_TINY,
                GRAY
            )

    else:
        draw_text(
            draw,
            "S 측정 | R 기준 설정",
            x + 14,
            401,
            FONT_SMALL
        )

        draw_text(
            draw,
            "M 소리 | Q 종료",
            x + 14,
            437,
            FONT_TINY,
            GRAY
        )

    if calibration_message:
        draw_text(
            draw,
            calibration_message,
            x + 14,
            455,
            FONT_TINY,
            YELLOW
        )

    elif last_saved_info:
        draw_text(
            draw,
            last_saved_info,
            x + 14,
            455,
            FONT_TINY,
            YELLOW
        )

    # 개인 기준 자세 측정 안내

    if calibrating:
        draw.rounded_rectangle(
            (
                12,
                height - 64,
                width - 12,
                height - 10
            ),
            radius=10,
            fill=(110, 78, 20)
        )

        draw_text(
            draw,
            "바른 자세로 움직이지 마세요!",
            24,
            height - 56,
            FONT_NORMAL,
            WHITE
        )

    # 나쁜 자세 경고

    elif bad_duration >= WARNING_SECONDS:
        draw.rounded_rectangle(
            (
                12,
                height - 56,
                width - 12,
                height - 10
            ),
            radius=10,
            fill=(160, 25, 35)
        )

        draw_text(
            draw,
            "경고! 바른 자세로 앉아주세요!",
            24,
            height - 50,
            FONT_NORMAL,
            WHITE
        )

    return cv2.cvtColor(
        np.array(canvas),
        cv2.COLOR_RGB2BGR
    )


# ==================================================
# 10. 측정 결과 상세 분석 화면
# ==================================================

def create_result_summary(summary):
    width = CAMERA_WIDTH + PANEL_WIDTH
    height = CAMERA_HEIGHT

    canvas = Image.new(
        "RGB",
        (width, height),
        BG
    )

    draw = ImageDraw.Draw(canvas)

    draw_text(
        draw,
        "PostureSync",
        30,
        14,
        FONT_TITLE
    )

    draw_text(
        draw,
        "측정 결과 및 자세 상세 분석",
        30,
        49,
        FONT_SMALL,
        GRAY
    )

    draw.rounded_rectangle(
        (810, 19, 970, 58),
        radius=14,
        fill=CARD
    )

    draw_text(
        draw,
        "측정 완료",
        837,
        26,
        FONT_NORMAL,
        GREEN
    )

    average = summary["avg_score"]
    detail = summary["detail"]

    # ------------------------------------------
    # 왼쪽: 측정 결과
    # ------------------------------------------

    draw_card(
        draw,
        24,
        88,
        448,
        328
    )

    draw_text(
        draw,
        "평균 자세 점수",
        45,
        104,
        FONT_NORMAL,
        GRAY
    )

    if average is None:
        score_text = "--"
        status_text = "측정 불가"
        score_color = GRAY

    elif average >= GOOD_SCORE:
        score_text = f"{average:.1f}"
        status_text = "GOOD · 정상"
        score_color = GREEN

    elif average >= CAUTION_SCORE:
        score_text = f"{average:.1f}"
        status_text = "CAUTION · 주의"
        score_color = YELLOW

    else:
        score_text = f"{average:.1f}"
        status_text = "WARNING · 경고"
        score_color = RED

    draw_text(
        draw,
        score_text,
        45,
        135,
        FONT_SCORE,
        score_color
    )

    draw_text(
        draw,
        "/ 100점",
        205,
        169,
        FONT_NORMAL,
        GRAY
    )

    draw_progress_bar(
        draw,
        45,
        209,
        400,
        11,
        average or 0,
        score_color
    )

    draw_text(
        draw,
        status_text,
        45,
        228,
        FONT_SMALL,
        score_color
    )

    result_rows = [
        (
            "측정 시간",
            format_duration(summary["duration"])
        ),
        (
            "바른 자세 유지율",
            f'{summary["good_ratio"]:.1f}%'
            if average is not None
            else "측정 불가"
        ),
        (
            "측정 그룹 / 회차",
            f'{summary["group"]}그룹 '
            f'{summary["session"]}회차'
        ),
        (
            "기본 CSV",
            "저장 완료"
            if summary["saved"]
            else "저장 안 됨"
        ),
        (
            "상세 CSV",
            "저장 완료"
            if summary["detail_saved"]
            else "저장 안 됨"
        )
    ]

    for index, (label, value) in enumerate(
        result_rows
    ):
        y = 267 + index * 27

        draw_text(
            draw,
            label,
            45,
            y,
            FONT_TINY,
            GRAY
        )

        draw_text(
            draw,
            value,
            245,
            y,
            FONT_TINY,
            WHITE
        )

    # ------------------------------------------
    # 오른쪽: 자세 상세 분석
    # ------------------------------------------

    draw_card(
        draw,
        488,
        88,
        488,
        328
    )

    draw_text(
        draw,
        "자세 상세 분석",
        510,
        102,
        FONT_NORMAL,
        WHITE
    )

    detail_rows = [
        (
            "어깨 기울어짐 누적",
            detail["shoulder"]
        ),
        (
            "머리 기울어짐 누적",
            detail["head"]
        ),
        (
            "어깨·머리 동시 기울어짐",
            detail["both"]
        ),
        (
            "최장 나쁜 자세 지속",
            detail["longest_bad"]
        )
    ]

    for index, (label, seconds) in enumerate(
        detail_rows
    ):
        y = 143 + index * 45

        draw_text(
            draw,
            label,
            510,
            y,
            FONT_SMALL,
            GRAY
        )

        draw_text(
            draw,
            format_duration(seconds),
            854,
            y,
            FONT_SMALL,
            YELLOW
        )

        if index < len(detail_rows) - 1:
            draw.line(
                (
                    510,
                    y + 31,
                    951,
                    y + 31
                ),
                fill=BAR_BG,
                width=1
            )

    # ------------------------------------------
    # 맞춤 개선 안내
    # ------------------------------------------

    if average is None:
        advice = (
            "자세 인식이 부족했습니다. "
            "카메라 위치를 확인하세요."
        )

    elif detail["shoulder"] > detail["head"]:
        advice = (
            "어깨 기울어짐이 더 많습니다. "
            "양쪽 어깨 높이를 맞춰보세요."
        )

    elif detail["head"] > detail["shoulder"]:
        advice = (
            "머리 기울어짐이 더 많습니다. "
            "고개를 바르게 세워보세요."
        )

    elif detail["head"] > 0:
        advice = (
            "어깨와 머리의 기울기를 "
            "함께 교정해보세요."
        )

    else:
        advice = (
            "어깨와 머리의 기울기가 "
            "안정적으로 유지되었습니다."
        )

    draw_text(
        draw,
        "맞춤 개선 안내",
        510,
        337,
        FONT_SMALL,
        GREEN
    )

    # 긴 안내 문구를 두 줄로 나누어 표시
    if len(advice) > 27:
        split_at = advice.find(" ", 23)

        if split_at == -1:
            split_at = 27

        advice_lines = [
            advice[:split_at].strip(),
            advice[split_at:].strip()
        ]

    else:
        advice_lines = [advice]

    for index, line in enumerate(
        advice_lines[:2]
    ):
        draw_text(
            draw,
            line,
            510,
            364 + index * 22,
            FONT_TINY,
            WHITE
        )

    # ------------------------------------------
    # 하단 조작 안내
    # ------------------------------------------

    draw_text(
        draw,
        "Enter : 카메라 화면으로 돌아가기",
        300,
        432,
        FONT_NORMAL,
        WHITE
    )

    draw_text(
        draw,
        "Q : 프로그램 종료",
        410,
        461,
        FONT_TINY,
        GRAY
    )

    return cv2.cvtColor(
        np.array(canvas),
        cv2.COLOR_RGB2BGR
    )


# ==================================================
# 11. 메인 프로그램
# ==================================================

def main():

    try:
        prepare_group()

        group_number = (
            get_current_group_number()
        )

        record_count = (
            get_current_record_count()
        )

    except (
        OSError,
        ValueError,
        csv.Error
    ) as error:

        print(
            f"기록 확인 오류: {error}"
        )

        print(
            "기존 CSV를 수정하지 않고 종료합니다."
        )

        return

    calibration = load_calibration()

    mp_pose = mp.solutions.pose
    mp_drawing = mp.solutions.drawing_utils

    pose = mp_pose.Pose(
        static_image_mode=False,
        model_complexity=1,
        smooth_landmarks=True,
        min_detection_confidence=0.5,
        min_tracking_confidence=0.5
    )

    cap = cv2.VideoCapture(0)

    if not cap.isOpened():
        print(
            "카메라를 열 수 없습니다."
        )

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

    # ------------------------------------------
    # 기본 상태 변수
    # ------------------------------------------

    bad_start = None
    last_alarm_time = None
    sound_enabled = True

    measuring = False
    finished = False

    start_time = None
    start_datetime = None

    scores = []
    avg_score = None
    result = None
    saved = False

    good_posture_time = 0.0
    bad_posture_time = 0.0
    recognized_time = 0.0
    good_ratio = 0.0

    # 상세 분석
    detail = {
        "shoulder": 0.0,
        "head": 0.0,
        "both": 0.0,
        "longest_bad": 0.0
    }

    bad_streak_measured = 0.0

    last_saved_info = ""

    # 개인별 기준 자세
    calibrating = False
    calibration_start = None
    calibration_samples = []

    calibration_message = ""
    calibration_message_until = 0.0

    last_frame_time = time.monotonic()

    summary_data = None

    print()
    print("====================================")
    print("PostureSync 자세 분석 시스템")
    print("====================================")
    print(
        f"현재 {group_number}그룹, "
        f"{record_count}/10회 완료"
    )
    print()
    print("S : 측정 시작")
    print("E : 측정 종료")
    print("R : 개인별 기준 자세 설정")
    print("M : 경고음 ON/OFF")
    print("Q : 종료")
    print("====================================")

    if calibration is not None:
        print(
            "저장된 개인 기준 자세를 불러왔습니다."
        )
    else:
        print(
            "기본 점수 모드로 시작합니다."
        )

    try:
        while True:

            # ==================================
            # 결과 요약 화면
            # ==================================

            if summary_data is not None:

                summary_screen = (
                    create_result_summary(
                        summary_data
                    )
                )

                cv2.imshow(
                    "PostureSync - Personal Calibration",
                    summary_screen
                )

                summary_key = (
                    cv2.waitKey(30) & 0xFF
                )

                if summary_key in (13, 10):
                    summary_data = None
                    finished = False

                    last_frame_time = (
                        time.monotonic()
                    )

                    bad_start = None
                    last_alarm_time = None

                    stop_warning_sound()

                elif summary_key in (
                    ord("q"),
                    ord("Q"),
                    27
                ):
                    break

                continue

            now = time.monotonic()

            frame_delta = max(
                0.0,
                min(
                    now - last_frame_time,
                    0.5
                )
            )

            last_frame_time = now

            ret, frame = cap.read()

            if not ret:
                print(
                    "카메라 영상을 읽지 못했습니다."
                )
                break

            frame = cv2.resize(
                frame,
                (
                    CAMERA_WIDTH,
                    CAMERA_HEIGHT
                )
            )

            frame = cv2.flip(
                frame,
                1
            )

            height, width = frame.shape[:2]

            rgb = cv2.cvtColor(
                frame,
                cv2.COLOR_BGR2RGB
            )

            results = pose.process(rgb)

            score = None

            shoulder_tilt = 0.0
            head_tilt = 0.0

            raw_shoulder = 0.0
            raw_head = 0.0

            valid_pose = False
            bad_duration = 0.0

            good_duration = (
                good_posture_time
            )

            correction_lines = [
                "카메라 정면에",
                "앉아주세요."
            ]

            correction_color = GRAY

            # ==================================
            # 랜드마크 인식
            # ==================================

            if results.pose_landmarks:

                landmarks = (
                    results.pose_landmarks.landmark
                )

                required_indices = [
                    mp_pose.PoseLandmark.LEFT_SHOULDER.value,
                    mp_pose.PoseLandmark.RIGHT_SHOULDER.value,
                    mp_pose.PoseLandmark.LEFT_EAR.value,
                    mp_pose.PoseLandmark.RIGHT_EAR.value
                ]

                valid_pose = all(
                    landmarks[i].visibility
                    >= MIN_VISIBILITY
                    for i in required_indices
                )

                mp_drawing.draw_landmarks(
                    frame,
                    results.pose_landmarks,
                    mp_pose.POSE_CONNECTIONS
                )

                if valid_pose:

                    def pixel(index):
                        landmark = landmarks[index]

                        return (
                            int(landmark.x * width),
                            int(landmark.y * height)
                        )

                    ls = pixel(
                        mp_pose.PoseLandmark.LEFT_SHOULDER.value
                    )

                    rs = pixel(
                        mp_pose.PoseLandmark.RIGHT_SHOULDER.value
                    )

                    le = pixel(
                        mp_pose.PoseLandmark.LEFT_EAR.value
                    )

                    re = pixel(
                        mp_pose.PoseLandmark.RIGHT_EAR.value
                    )

                    raw_shoulder = (
                        calculate_signed_tilt(
                            ls,
                            rs
                        )
                    )

                    raw_head = (
                        calculate_signed_tilt(
                            le,
                            re
                        )
                    )

                    if calibration is not None:

                        shoulder_tilt = (
                            raw_shoulder
                            - calibration["shoulder"]
                        )

                        head_tilt = (
                            raw_head
                            - calibration["head"]
                        )

                    else:
                        shoulder_tilt = raw_shoulder
                        head_tilt = raw_head

                    score = calculate_score(
                        shoulder_tilt,
                        head_tilt
                    )

                    (
                        correction_lines,
                        correction_color
                    ) = get_correction(
                        shoulder_tilt,
                        head_tilt
                    )

                    # 어깨 표시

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

                    # 귀 표시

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
                        2
                    )

                    cv2.line(
                        frame,
                        le,
                        re,
                        (255, 255, 0),
                        2
                    )

            # ==================================
            # 개인별 기준 자세 설정
            # ==================================

            if calibrating:

                if valid_pose:
                    calibration_samples.append(
                        (
                            raw_shoulder,
                            raw_head
                        )
                    )

                elapsed = (
                    now - calibration_start
                )

                if elapsed >= CALIBRATION_SECONDS:

                    calibrating = False

                    if (
                        len(calibration_samples)
                        < MIN_CALIBRATION_SAMPLES
                    ):
                        calibration_message = (
                            "인식 부족! R로 다시 설정"
                        )

                        print(
                            "기준 설정 실패: "
                            "인식된 프레임이 부족합니다."
                        )

                    else:

                        values = np.array(
                            calibration_samples,
                            dtype=float
                        )

                        spreads = np.std(
                            values,
                            axis=0
                        )

                        if np.any(
                            spreads
                            > MAX_CALIBRATION_SPREAD
                        ):
                            calibration_message = (
                                "움직임 감지! 다시 설정"
                            )

                            print(
                                "기준 설정 실패: "
                                "자세 변화가 큽니다."
                            )

                        else:

                            shoulder_ref = float(
                                np.median(
                                    values[:, 0]
                                )
                            )

                            head_ref = float(
                                np.median(
                                    values[:, 1]
                                )
                            )

                            if (
                                abs(shoulder_ref) > 0.20
                                or abs(head_ref) > 0.20
                            ):
                                calibration_message = (
                                    "기울기 큼! 다시 설정"
                                )

                                print(
                                    "기준 설정 실패: "
                                    "기준 자세가 많이 기울어져 있습니다."
                                )

                            else:

                                try:
                                    save_calibration(
                                        shoulder_ref,
                                        head_ref
                                    )

                                    calibration = {
                                        "shoulder": shoulder_ref,
                                        "head": head_ref
                                    }

                                    calibration_message = (
                                        "개인 기준 자세 저장 완료!"
                                    )

                                    print()
                                    print(
                                        "개인 기준 자세 저장 완료"
                                    )

                                    print(
                                        f"어깨 기준: "
                                        f"{shoulder_ref:.4f}"
                                    )

                                    print(
                                        f"머리 기준: "
                                        f"{head_ref:.4f}"
                                    )

                                except OSError as error:

                                    calibration_message = (
                                        "기준 저장 실패"
                                    )

                                    print(
                                        f"기준 저장 오류: "
                                        f"{error}"
                                    )

                    calibration_message_until = (
                        now + 4.0
                    )

                    calibration_samples = []

            if (
                calibration_message
                and now > calibration_message_until
                and not calibrating
            ):
                calibration_message = ""

            # ==================================
            # 경고 및 측정
            # ==================================

            if valid_pose and not calibrating:

                if score < GOOD_SCORE:

                    if bad_start is None:
                        bad_start = now

                    bad_duration = (
                        now - bad_start
                    )

                    if (
                        bad_duration >= WARNING_SECONDS
                        and sound_enabled
                    ):
                        should_play = (
                            last_alarm_time is None
                            or now - last_alarm_time
                            >= ALARM_INTERVAL
                        )

                        if should_play:
                            play_warning_sound()

                            last_alarm_time = now

                else:

                    if bad_start is not None:
                        stop_warning_sound()

                    bad_start = None
                    last_alarm_time = None

                # ----------------------------------
                # 측정 중 누적 시간 및 상세 분석
                # ----------------------------------

                if measuring:

                    scores.append(score)

                    recognized_time += frame_delta

                    if score >= GOOD_SCORE:
                        good_posture_time += frame_delta

                        # 정상 자세로 돌아오면
                        # 연속 나쁜 자세 시간 초기화
                        bad_streak_measured = 0.0

                    else:
                        bad_posture_time += frame_delta

                        bad_streak_measured += (
                            frame_delta
                        )

                        detail["longest_bad"] = max(
                            detail["longest_bad"],
                            bad_streak_measured
                        )

                    good_duration = (
                        good_posture_time
                    )

                    # 어깨 기울어짐 시간
                    shoulder_bad = (
                        abs(shoulder_tilt)
                        > SHOULDER_TILT_LIMIT
                    )

                    # 머리 기울어짐 시간
                    head_bad = (
                        abs(head_tilt)
                        > HEAD_TILT_LIMIT
                    )

                    if shoulder_bad:
                        detail["shoulder"] += (
                            frame_delta
                        )

                    if head_bad:
                        detail["head"] += (
                            frame_delta
                        )

                    # 어깨와 머리가 동시에 기울어진 시간
                    if shoulder_bad and head_bad:
                        detail["both"] += (
                            frame_delta
                        )

                    if recognized_time > 0:

                        good_ratio = (
                            good_posture_time
                            / recognized_time
                            * 100
                        )

                if bad_duration >= WARNING_SECONDS:

                    cv2.rectangle(
                        frame,
                        (5, 5),
                        (
                            width - 5,
                            height - 5
                        ),
                        (0, 0, 255),
                        8
                    )

            else:

                if bad_start is not None:
                    stop_warning_sound()

                bad_start = None
                last_alarm_time = None

                # 인식되지 않은 구간은
                # 연속 나쁜 자세로 계산하지 않는다.
                bad_streak_measured = 0.0

                if (
                    not valid_pose
                    and not calibrating
                ):
                    correction_lines = [
                        "어깨와 귀가 보이도록",
                        "카메라를 조정해주세요."
                    ]

            remaining = (
                max(
                    0.0,
                    CALIBRATION_SECONDS
                    - (
                        now - calibration_start
                    )
                )
                if calibrating
                else 0.0
            )

            # ==================================
            # 실시간 대시보드 출력
            # ==================================

            dashboard = create_dashboard(
                frame,
                score,
                shoulder_tilt,
                head_tilt,
                correction_lines,
                correction_color,
                bad_duration,
                good_duration,
                bad_posture_time,
                measuring,
                finished,
                start_time,
                avg_score,
                saved,
                sound_enabled,
                good_ratio,
                recognized_time,
                group_number,
                record_count,
                last_saved_info,
                calibration,
                calibrating,
                remaining,
                calibration_message
            )

            cv2.imshow(
                "PostureSync - Personal Calibration",
                dashboard
            )

            key = (
                cv2.waitKey(1) & 0xFF
            )

            # ==================================
            # R : 개인별 기준 자세 설정
            # ==================================

            if key in (
                ord("r"),
                ord("R")
            ):

                if measuring:
                    print(
                        "측정 중에는 기준 자세를 "
                        "변경할 수 없습니다."
                    )

                elif not calibrating:

                    calibrating = True

                    calibration_start = (
                        time.monotonic()
                    )

                    calibration_samples = []
                    calibration_message = ""
                    last_saved_info = ""

                    bad_start = None
                    last_alarm_time = None

                    stop_warning_sound()

                    print()
                    print(
                        "기준 자세 측정 시작!"
                    )
                    print(
                        "3초 동안 바르게 앉아주세요."
                    )

            # ==================================
            # S : 측정 시작
            # ==================================

            elif key in (
                ord("s"),
                ord("S")
            ):

                if calibrating:
                    print(
                        "기준 자세 설정이 끝난 후 "
                        "측정해주세요."
                    )

                elif not measuring:

                    try:
                        prepare_group()

                        group_number = (
                            get_current_group_number()
                        )

                        record_count = (
                            get_current_record_count()
                        )

                    except (
                        OSError,
                        ValueError,
                        csv.Error
                    ) as error:

                        print(
                            f"그룹 확인 오류: "
                            f"{error}"
                        )

                        continue

                    measuring = True
                    finished = False

                    start_time = (
                        time.monotonic()
                    )

                    start_datetime = (
                        datetime.now()
                    )

                    scores = []
                    avg_score = None
                    result = None
                    saved = False

                    good_posture_time = 0.0
                    bad_posture_time = 0.0
                    recognized_time = 0.0
                    good_ratio = 0.0

                    # 상세 분석 초기화
                    detail = {
                        "shoulder": 0.0,
                        "head": 0.0,
                        "both": 0.0,
                        "longest_bad": 0.0
                    }

                    bad_streak_measured = 0.0

                    last_saved_info = ""

                    bad_start = None
                    last_alarm_time = None

                    stop_warning_sound()

                    last_frame_time = (
                        time.monotonic()
                    )

                    print()
                    print(
                        f"{group_number}그룹 "
                        f"{record_count + 1}회차 "
                        f"측정 시작"
                    )

            # ==================================
            # E : 측정 종료
            # ==================================

            elif key in (
                ord("e"),
                ord("E")
            ):

                if measuring:

                    measuring = False
                    finished = True

                    duration = (
                        time.monotonic()
                        - start_time
                    )

                    stop_warning_sound()

                    bad_start = None
                    last_alarm_time = None

                    completed_group = (
                        group_number
                    )

                    completed_session = (
                        record_count + 1
                    )

                    completed_archived = False
                    detail_saved = False

                    if (
                        scores
                        and recognized_time > 0
                    ):

                        avg_score = (
                            sum(scores)
                            / len(scores)
                        )

                        result = (
                            get_result(avg_score)
                        )

                        good_ratio = (
                            good_posture_time
                            / recognized_time
                            * 100
                        )

                        try:

                            (
                                saved_group,
                                saved_session
                            ) = save_measurement(
                                start_datetime,
                                duration,
                                avg_score,
                                result,
                                good_ratio
                            )

                            saved = True

                            completed_group = (
                                saved_group
                            )

                            completed_session = (
                                saved_session
                            )

                            completed_archived = (
                                saved_session
                                == GROUP_LIMIT
                            )

                            group_number = (
                                get_current_group_number()
                            )

                            record_count = (
                                get_current_record_count()
                            )

                            if (
                                saved_session
                                == GROUP_LIMIT
                            ):
                                last_saved_info = (
                                    f"{saved_group}그룹 "
                                    f"보관 완료!"
                                )

                            else:
                                last_saved_info = (
                                    f"{saved_group}그룹 "
                                    f"{saved_session}회차 저장"
                                )

                            print(
                                f"{saved_group}그룹 "
                                f"{saved_session}회차 "
                                f"저장 완료"
                            )

                            # 상세 분석 별도 저장
                            try:
                                save_detail_measurement(
                                    start_datetime,
                                    saved_group,
                                    saved_session,
                                    detail
                                )

                                detail_saved = True

                            except (
                                OSError,
                                ValueError,
                                csv.Error
                            ) as detail_error:

                                print(
                                    "상세 분석 CSV 저장 오류: "
                                    f"{detail_error}"
                                )

                        except (
                            OSError,
                            ValueError,
                            csv.Error
                        ) as error:

                            saved = False

                            last_saved_info = (
                                "기록 저장/보관 확인 필요"
                            )

                            print(
                                f"기록 저장/보관 오류: "
                                f"{error}"
                            )

                            print(
                                "중복 기록 방지를 위해 "
                                "CSV 상태를 먼저 확인해주세요."
                            )

                    else:

                        avg_score = None
                        result = "측정 불가"
                        saved = False

                        print(
                            "자세 인식 기록이 없어 "
                            "저장하지 않았습니다."
                        )

                    print()
                    print("========== 측정 결과 ==========")

                    print(
                        f"측정 시간: "
                        f"{duration:.1f}초"
                    )

                    if avg_score is not None:

                        print(
                            f"평균 점수: "
                            f"{avg_score:.1f}점"
                        )

                        print(
                            f"바른 자세 유지율: "
                            f"{good_ratio:.1f}%"
                        )

                    print(
                        f"어깨 기울어짐: "
                        f'{detail["shoulder"]:.1f}초'
                    )

                    print(
                        f"머리 기울어짐: "
                        f'{detail["head"]:.1f}초'
                    )

                    print(
                        f"동시 기울어짐: "
                        f'{detail["both"]:.1f}초'
                    )

                    print(
                        f"최장 나쁜 자세: "
                        f'{detail["longest_bad"]:.1f}초'
                    )

                    print(
                        f"결과: {result}"
                    )

                    print("================================")

                    summary_data = {
                        "avg_score": avg_score,
                        "duration": duration,
                        "good_ratio": good_ratio,
                        "group": completed_group,
                        "session": completed_session,
                        "saved": saved,
                        "archived": completed_archived,
                        "detail": detail.copy(),
                        "detail_saved": detail_saved
                    }

            # ==================================
            # M : 경고음 ON/OFF
            # ==================================

            elif key in (
                ord("m"),
                ord("M")
            ):

                sound_enabled = (
                    not sound_enabled
                )

                if not sound_enabled:
                    stop_warning_sound()

                print(
                    "경고음:",
                    "ON"
                    if sound_enabled
                    else "OFF"
                )

            # ==================================
            # Q : 프로그램 종료
            # ==================================

            elif key in (
                ord("q"),
                ord("Q")
            ):
                break

    finally:
        stop_warning_sound()
        cap.release()
        pose.close()
        cv2.destroyAllWindows()


# ==================================================
# 12. 프로그램 실행
# ==================================================

if __name__ == "__main__":
    main()