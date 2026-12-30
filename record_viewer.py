import csv
import math
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib import font_manager

# 기본 경로: 기존 파일 및 기록은 수정하지 않습니다.
BASE_DIR = Path(__file__).resolve().parent
CURRENT_CSV = BASE_DIR / 'posture_records.csv'
CURRENT_GRAPH = BASE_DIR / 'posture_history_graph.png'
HISTORY_DIR = BASE_DIR / 'history'
COMPARISON_GRAPH = BASE_DIR / 'posture_group_comparison.png'
FONT_PATH = Path('C:/Windows/Fonts/malgun.ttf')
GROUP_LIMIT = 10


def setup_korean_font():
    if FONT_PATH.exists():
        font_manager.fontManager.addfont(str(FONT_PATH))
        plt.rcParams['font.family'] = font_manager.FontProperties(fname=str(FONT_PATH)).get_name()
    else:
        print('안내: 맑은 고딕 폰트를 찾지 못했습니다.')
    plt.rcParams['axes.unicode_minus'] = False


def to_number(value):
    if value is None or str(value).strip() == '':
        return None
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (ValueError, TypeError):
        return None


def load_records(csv_path):
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        return []
    records = []
    with open(csv_path, 'r', newline='', encoding='utf-8-sig') as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames:
            return []
        if '평균 점수' not in reader.fieldnames:
            raise ValueError(f'CSV에 평균 점수 열이 없습니다: {csv_path}')
        for row in reader:
            score = to_number(row.get('평균 점수'))
            if score is None:
                continue
            records.append({
                'date': row.get('날짜', ''),
                'time': row.get('시작 시간', ''),
                'duration': to_number(row.get('측정 시간(초)')) or 0.0,
                'score': score,
                'ratio': to_number(row.get('바른 자세 유지율(%)')),
                'result': row.get('결과', '')
            })
    return records


def get_archived_groups():
    groups = []
    if not HISTORY_DIR.exists():
        return groups
    for folder in HISTORY_DIR.iterdir():
        if not folder.is_dir() or not folder.name.startswith('group_'):
            continue
        number_text = folder.name[6:]
        if not number_text.isdigit() or not (folder / 'records.csv').exists():
            continue
        number = int(number_text)
        groups.append({
            'number': number,
            'name': f'{number}그룹 (보관 완료)',
            'csv': folder / 'records.csv',
            'graph': folder / 'graph.png',
            'archived': True
        })
    return sorted(groups, key=lambda item: item['number'])


def get_group_list():
    groups = get_archived_groups()
    current_number = max((g['number'] for g in groups), default=0) + 1
    groups.append({
        'number': current_number,
        'name': f'{current_number}그룹 (현재)',
        'csv': CURRENT_CSV,
        'graph': CURRENT_GRAPH,
        'archived': False
    })
    return sorted(groups, key=lambda item: item['number'])


def calculate_statistics(records):
    if not records:
        return None
    ratios = [r['ratio'] for r in records if r['ratio'] is not None]
    counts = {'GOOD': 0, 'CAUTION': 0, 'WARNING': 0}
    for record in records:
        result = str(record['result']).strip().upper()
        if result in counts:
            counts[result] += 1
    return {
        'total_count': len(records),
        'average_score': sum(r['score'] for r in records) / len(records),
        'average_ratio': sum(ratios) / len(ratios) if ratios else None,
        'ratio_count': len(ratios),
        'total_duration': sum(r['duration'] for r in records),
        'result_counts': counts
    }


def print_records(records):
    print('\n' + '=' * 55 + '\n개별 측정 기록\n' + '=' * 55)
    if not records:
        print('아직 저장된 측정 기록이 없습니다.')
    for index, record in enumerate(records, 1):
        ratio = '기록 없음' if record['ratio'] is None else f"{record['ratio']:.1f}%"
        print(f"\n[{index}회차]\n날짜: {record['date']} {record['time']}")
        print(f"측정 시간: {record['duration']:.1f}초")
        print(f"평균 점수: {record['score']:.1f}점")
        print(f'바른 자세 유지율: {ratio}')
        print(f"측정 결과: {record['result']}")


def print_statistics(stats):
    print('\n' + '=' * 55 + '\n그룹별 측정 통계\n' + '=' * 55)
    if stats is None:
        print('통계를 계산할 기록이 없습니다.')
        return
    print(f"총 측정 횟수: {stats['total_count']}회")
    print(f"평균 자세 점수: {stats['average_score']:.1f}점")
    if stats['average_ratio'] is None:
        print('평균 바른 자세 유지율: 기록 없음')
    else:
        print(f"평균 바른 자세 유지율: {stats['average_ratio']:.1f}%")
        print(f"유지율 데이터가 있는 기록: {stats['ratio_count']}회")
    print(f"총 측정 시간: {stats['total_duration']:.1f}초")
    counts = stats['result_counts']
    print(f"정상(GOOD): {counts['GOOD']}회")
    print(f"주의(CAUTION): {counts['CAUTION']}회")
    print(f"경고(WARNING): {counts['WARNING']}회")


def create_graph(records, stats, group_number, graph_path, show_window=True):
    """기존 그룹별 회차 조회: 선그래프 유지."""
    if not records:
        print('그래프를 생성할 기록이 없습니다.')
        return False
    setup_korean_font()
    sessions = list(range(1, len(records) + 1))
    scores = [r['score'] for r in records]
    ratio_pairs = [(i, r['ratio']) for i, r in enumerate(records, 1) if r['ratio'] is not None]
    fig, axes = plt.subplots(2, 1, figsize=(11, 8))
    try:
        fig.suptitle(f'PostureSync - {group_number}그룹 측정 기록', fontsize=17, fontweight='bold')
        ax1 = axes[0]
        ax1.plot(sessions, scores, marker='o', linewidth=2, markersize=7,
                 color='royalblue', label='평균 자세 점수')
        ax1.axhline(80, color='green', linestyle='--', linewidth=1.5, label='정상 기준 (80점)')
        for x, y in zip(sessions, scores):
            ax1.annotate(f'{y:.1f}', (x, y), textcoords='offset points',
                         xytext=(0, 9), ha='center', fontsize=9)
        ax1.set_title('회차별 평균 자세 점수')
        ax1.set_ylabel('평균 점수 (점)')
        ax1.set_ylim(0, 110)
        ax1.set_xticks(sessions)
        ax1.grid(True, alpha=0.3)
        ax1.legend(loc='lower left')

        ax2 = axes[1]
        if ratio_pairs:
            xs, ys = zip(*ratio_pairs)
            ax2.plot(xs, ys, marker='o', linewidth=2, markersize=7,
                     color='seagreen', label='바른 자세 유지율')
            for x, y in ratio_pairs:
                ax2.annotate(f'{y:.1f}%', (x, y), textcoords='offset points',
                             xytext=(0, 9), ha='center', fontsize=9)
            ax2.legend(loc='lower left')
        else:
            ax2.text(0.5, 0.5, '유지율 기록이 없습니다.', transform=ax2.transAxes,
                     ha='center', va='center', fontsize=12)
        ax2.set_title('회차별 바른 자세 유지율')
        ax2.set_xlabel('측정 회차')
        ax2.set_ylabel('유지율 (%)')
        ax2.set_ylim(0, 110)
        ax2.set_xticks(sessions)
        ax2.grid(True, alpha=0.3)
        ratio_text = ('유지율 데이터 없음' if stats['average_ratio'] is None
                      else f"평균 유지율 {stats['average_ratio']:.1f}%")
        fig.text(0.5, 0.015,
                 f"{group_number}그룹 | {stats['total_count']}/{GROUP_LIMIT}회 측정 | "
                 f"평균 점수 {stats['average_score']:.1f}점 | {ratio_text}",
                 ha='center', fontsize=11)
        fig.tight_layout(rect=[0, 0.05, 1, 0.94])
        graph_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(graph_path, dpi=150, bbox_inches='tight')
        print(f'그래프 저장 완료: {graph_path}')
        if show_window:
            plt.show()
    finally:
        plt.close(fig)
    return True


def generate_archived_graphs():
    for group in get_archived_groups():
        if group['graph'].exists():
            continue
        try:
            records = load_records(group['csv'])
            stats = calculate_statistics(records)
            if stats is not None:
                create_graph(records, stats, group['number'], group['graph'], show_window=False)
        except (OSError, ValueError, csv.Error) as error:
            print(f"{group['number']}그룹 그래프 생성 오류: {error}")


def collect_group_statistics(groups):
    data = []
    for group in groups:
        try:
            records = load_records(group['csv'])
        except (OSError, ValueError, csv.Error) as error:
            print(f"{group['number']}그룹 읽기 오류: {error}")
            continue
        stats = calculate_statistics(records)
        if stats is None:
            continue
        data.append({
            'number': group['number'],
            'name': f"{group['number']}그룹",
            'count': stats['total_count'],
            'average_score': stats['average_score'],
            'average_ratio': stats['average_ratio'],
            'ratio_count': stats['ratio_count'],
            'archived': group['archived']
        })
    return data


def format_change(current, previous, unit):
    if current is None or previous is None:
        return '비교 불가'
    difference = current - previous
    if difference > 0:
        return f'+{difference:.1f}{unit} 상승'
    if difference < 0:
        return f'{difference:.1f}{unit} 하락'
    return f'변화 없음 (0.0{unit})'


def print_group_comparison(data):
    print('\n' + '=' * 60 + '\nPostureSync 전체 그룹 비교 분석\n' + '=' * 60)
    previous = None
    for item in data:
        print(f"\n[{item['number']}그룹]")
        print('상태: 보관 완료' if item['archived'] else '상태: 현재 측정 중')
        print(f"측정 횟수: {item['count']}/{GROUP_LIMIT}회")
        print(f"평균 자세 점수: {item['average_score']:.1f}점")
        if item['average_ratio'] is None:
            print('평균 자세 유지율: 기록 없음')
        else:
            print(f"평균 자세 유지율: {item['average_ratio']:.1f}%")
        if previous is not None:
            print('이전 그룹 대비 점수: ' + format_change(
                item['average_score'], previous['average_score'], '점'))
            print('이전 그룹 대비 유지율: ' + format_change(
                item['average_ratio'], previous['average_ratio'], '%p'))
        previous = item
    print('\n※ 측정 횟수가 다른 그룹은 단순 평균 비교입니다.')
    print('※ 기준 자세 설정 전후의 점수는 동일 조건의 비교가 아닐 수 있습니다.')
    print('=' * 60)


def create_comparison_graph(data):
    """전체 그룹 비교(A 메뉴): 막대그래프 2개로 표시."""
    if not data:
        print('비교할 측정 기록이 없습니다.')
        return False
    setup_korean_font()
    numbers = [item['number'] for item in data]
    scores = [item['average_score'] for item in data]
    ratio_items = [item for item in data if item['average_ratio'] is not None]
    fig, axes = plt.subplots(2, 1, figsize=(11, 8))
    try:
        fig.suptitle('PostureSync 전체 그룹 자세 변화 비교', fontsize=17, fontweight='bold')
        ax1 = axes[0]
        bars1 = ax1.bar(numbers, scores, width=0.55, color='royalblue', label='그룹 평균 점수')
        ax1.axhline(80, color='green', linestyle='--', linewidth=1.5, label='정상 기준 (80점)')
        for bar, score in zip(bars1, scores):
            ax1.annotate(f'{score:.1f}점',
                         (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                         textcoords='offset points', xytext=(0, 5),
                         ha='center', fontsize=10)
        ax1.set_title('그룹별 평균 자세 점수')
        ax1.set_ylabel('평균 점수 (점)')
        ax1.set_ylim(0, 110)
        ax1.set_xticks(numbers, [f'{n}그룹' for n in numbers])
        ax1.grid(axis='y', alpha=0.3)
        ax1.set_axisbelow(True)
        ax1.legend(loc='upper right')

        ax2 = axes[1]
        if ratio_items:
            ratio_numbers = [item['number'] for item in ratio_items]
            ratios = [item['average_ratio'] for item in ratio_items]
            bars2 = ax2.bar(ratio_numbers, ratios, width=0.55,
                            color='seagreen', label='그룹 평균 유지율')
            for bar, ratio in zip(bars2, ratios):
                ax2.annotate(f'{ratio:.1f}%',
                             (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                             textcoords='offset points', xytext=(0, 5),
                             ha='center', fontsize=10)
            ax2.legend(loc='upper right')
        else:
            ax2.text(0.5, 0.5, '비교 가능한 유지율 기록이 없습니다.',
                     transform=ax2.transAxes, ha='center', va='center', fontsize=12)
        ax2.set_title('그룹별 평균 바른 자세 유지율')
        ax2.set_xlabel('측정 그룹')
        ax2.set_ylabel('평균 유지율 (%)')
        ax2.set_ylim(0, 110)
        ax2.set_xticks(numbers, [f'{n}그룹' for n in numbers])
        ax2.grid(axis='y', alpha=0.3)
        ax2.set_axisbelow(True)
        fig.text(0.5, 0.018,
                 '주의: 그룹별 측정 횟수와 개인 기준 자세가 다를 수 있으므로 참고용으로 비교하세요.',
                 ha='center', fontsize=10)
        fig.tight_layout(rect=[0, 0.05, 1, 0.94])
        fig.savefig(COMPARISON_GRAPH, dpi=150, bbox_inches='tight')
        print(f'전체 그룹 비교 그래프 저장 완료: {COMPARISON_GRAPH}')
        plt.show()
    finally:
        plt.close(fig)
    return True


def compare_all_groups(groups):
    data = collect_group_statistics(groups)
    if not data:
        print('비교할 측정 기록이 없습니다.')
        return
    print_group_comparison(data)
    try:
        create_comparison_graph(data)
    except (OSError, ValueError) as error:
        print(f'비교 그래프 생성 오류: {error}')


def show_group_menu(groups):
    print('\n' + '=' * 55 + '\nPostureSync 그룹별 측정 기록 조회\n' + '=' * 55)
    for group in groups:
        try:
            count_text = f"{len(load_records(group['csv']))}/{GROUP_LIMIT}회"
        except (OSError, ValueError, csv.Error):
            count_text = '읽기 오류'
        print(f"{group['number']}. {group['name']} [{count_text}]")
    print('\nA. 전체 그룹 비교 분석\n0. 프로그램 종료')
    print('=' * 55)


def view_group(group):
    print(f"\n===== {group['name']} 조회 =====")
    try:
        records = load_records(group['csv'])
        if not records:
            print('아직 측정 기록이 없습니다.')
            return
        stats = calculate_statistics(records)
        print_records(records)
        print_statistics(stats)
        create_graph(records, stats, group['number'], group['graph'], show_window=True)
    except (OSError, ValueError, csv.Error) as error:
        print(f'그룹 조회 오류: {error}')


def main():
    print('\nPostureSync 기록 조회 프로그램 시작')
    generate_archived_graphs()
    while True:
        groups = get_group_list()
        show_group_menu(groups)
        choice = input('조회할 그룹 번호 또는 A를 입력하세요: ').strip()
        if choice == '0':
            print('기록 조회 프로그램을 종료합니다.')
            break
        if choice.upper() == 'A':
            compare_all_groups(groups)
            continue
        if not choice.isdigit():
            print('숫자 또는 A를 입력해주세요.')
            continue
        selected = next((g for g in groups if g['number'] == int(choice)), None)
        if selected is None:
            print('존재하지 않는 그룹 번호입니다.')
            continue
        view_group(selected)


if __name__ == '__main__':
    main()
