"""코스 진단에 쓰는 계산 함수 모음 (화면 코드 없음).

코스는 언제나 [(위도, 경도), (위도, 경도), ...] 모양의 리스트로 다룬다.
전처리(preprocess/)와 화면(src/diagnosis.py)이 같은 함수를 쓰기 때문에
과거 대회와 새로 입력한 코스가 똑같은 방식으로 계산된다.
"""
import numpy as np
import pandas as pd

# ── 상수: 숫자에 이름을 붙여 두면 "왜 이 값인지" 설명하기 쉽다 ──────────────
M_PER_DEG_LAT = 110540   # 위도 1도 ≈ 110.5 km
M_PER_DEG_LON = 88290    # 경도 1도 ≈ 111.3 km × cos(37.55°) → 서울 위도에서 약 88.3 km
# 정류소 거리는 민감도 분석(preprocess/sensitivity.py)으로 정했다
BUFFER_M = 100           # 코스 근처 정류소: 통제 대회 버스 비율이 100m 0.63 → 300m 0.78 → 1km 0.89로 옅어져 가장 좁은 값
FIRST_HOUR = 5           # 버스 기준값 표의 첫 시간대 (05시: 첫차 무렵)
LAST_HOUR = 16           # 버스 기준값 표의 마지막 시간대 (16시: 풀코스 통제가 오후까지 이어져서)

# 버스 평소 운행 규모 구간의 경계(회). 실측이 있는 과거 대회 39개로 정했다.
# 2,000회 이상인 6개 대회는 모두 버스가 줄었다(중앙값 0.63배). 100과 500은 그 아래 대회를 고르게 나누는 값이다.
BAND_SMALL = 100
BAND_MIDDLE = 500
BAND_LARGE = 2000
DROP_RATIO = 0.9         # 대회 날 버스가 평소의 0.9배 이하(10% 이상 감소)면 '줄었다'고 센다

# 2026년 9월(추석 연휴)~2027년 공휴일. 버스는 공휴일에 일요일 시간표로 다닌다.
# (서울 전체 운행 합: 토요일 약 293만, 일요일 약 283만, 10/3·10/5·10/9는 272만~287만)
HOLIDAYS = {'2026-09-24', '2026-09-25', '2026-09-26', '2026-10-03', '2026-10-05', '2026-10-09', '2026-12-25',
            '2027-01-01', '2027-03-01', '2027-05-05'}

# 종목별 제한시간(분). 공식 홈페이지에 제한시간이 적힌 12개 대회에서 가장 흔한 값이다.
# (5km: 6곳 중 5곳이 1시간, 10km: 10곳 중 7곳이 1시간 30분, 하프: 6곳 중 4곳이 3시간)
# 풀코스는 제한시간 자료가 없어 JTBC 통제표(08:00 출발, 13:35 마지막 해제)를 참고해 5시간으로 둔다.
LIMIT_5KM = 60
LIMIT_10KM = 90
LIMIT_HALF = 180
LIMIT_FULL = 300


# ── 1. 거리 계산 ───────────────────────────────────────────────────────
def point_distance_m(lat1, lon1, lat2, lon2):
    """두 점 사이 직선거리(m). 숫자 하나씩 넣어도, NumPy 배열을 넣어도 된다."""
    dx = (np.array(lon2) - lon1) * M_PER_DEG_LON
    dy = (np.array(lat2) - lat1) * M_PER_DEG_LAT
    return (dx ** 2 + dy ** 2) ** 0.5


def course_length_km(points):
    """코스 총길이(km) = 이웃한 두 점 사이 거리를 모두 더한 값."""
    total = 0
    for i in range(len(points) - 1):
        lat1, lon1 = points[i]
        lat2, lon2 = points[i + 1]
        total = total + point_distance_m(lat1, lon1, lat2, lon2)
    return round(float(total) / 1000, 2)


def distance_to_course_m(lats, lons, points):
    """여러 지점(정류소·역 등)에서 코스까지의 최단거리(m)를 배열로 돌려준다.

    코스는 '선분'의 모음이다. 선분마다 "점에서 선분까지 거리"를 구하고
    그중 가장 작은 값을 남긴다.
    """
    sx = np.array(lons, dtype=float) * M_PER_DEG_LON       # 지점 좌표를 m 단위로
    sy = np.array(lats, dtype=float) * M_PER_DEG_LAT

    if len(points) == 1:                                    # 점이 하나뿐이면 그 점까지 거리
        return point_distance_m(points[0][0], points[0][1], lats, lons)

    best = None
    for i in range(len(points) - 1):                        # 선분 하나씩
        ay = points[i][0] * M_PER_DEG_LAT
        ax = points[i][1] * M_PER_DEG_LON
        by = points[i + 1][0] * M_PER_DEG_LAT
        bx = points[i + 1][1] * M_PER_DEG_LON
        length2 = (bx - ax) ** 2 + (by - ay) ** 2
        if length2 == 0:                                    # 같은 점이 두 번 찍힌 경우
            length2 = 1
        # t: 선분 위에서 지점과 가장 가까운 곳의 위치 (0 = 시작점, 1 = 끝점)
        t = ((sx - ax) * (bx - ax) + (sy - ay) * (by - ay)) / length2
        t[t < 0] = 0                                        # 시작점보다 앞이면 시작점
        t[t > 1] = 1                                        # 끝점보다 뒤면 끝점
        cx = ax + t * (bx - ax)                             # 가장 가까운 곳의 좌표
        cy = ay + t * (by - ay)
        d = ((sx - cx) ** 2 + (sy - cy) ** 2) ** 0.5
        if best is None:
            best = d
        else:
            best = np.where(d < best, d, best)              # 더 가까운 값만 남기기
    return best


def near_course(table, points, limit_m):
    """표(위도·경도 열이 있는 정류소·역·도로 지점)에서 코스 limit_m 안의 행만 고른다."""
    result = table.copy()
    result['거리m'] = distance_to_course_m(result['위도'], result['경도'], points)
    result = result[result['거리m'] <= limit_m]             # 불리언 마스크로 필터
    return result.sort_values('거리m')


# ── 2. 버스 ───────────────────────────────────────────────────────────
def nearby_stops(stops, points, buffer_m=BUFFER_M):
    """코스에서 buffer_m 안에 있는 정류소."""
    return near_course(stops, points, buffer_m)


def day_type(date):
    """날짜(datetime.date) → 버스 기준값을 고를 요일 구분."""
    if str(date) in HOLIDAYS or date.weekday() == 6:        # weekday(): 월 0 … 토 5, 일 6
        return '일요일·공휴일'
    if date.weekday() == 5:
        return '토요일'
    return '평일'


def hour_columns(start_hour, end_hour):
    """시간창(예: 7시~10시)을 기준값 표의 열 이름 목록(['07시','08시','09시'])으로 바꾼다."""
    columns = []
    for h in range(start_hour, end_hour):
        if FIRST_HOUR <= h <= LAST_HOUR:                    # 표에 있는 시간대만
            columns.append(f'{h:02d}시')
    return columns


def bus_exposure(near, bus_base, kind, start_hour, end_hour):
    """코스 근처 정류소를 지나는 '평소' 버스 운행 횟수의 합.

    bus_base: 정류소 × 요일구분별 05시~16시 평소 운행 횟수 (전처리에서 만든 표)
    kind: '일요일·공휴일', '토요일', '평일' 중 하나
    """
    columns = hour_columns(start_hour, end_hour)
    if not columns or near.empty:
        return 0
    picked = bus_base[bus_base['요일구분'] == kind]
    picked = picked[picked['정류소ID'].isin(set(near['정류소ID']))]
    return int(picked[columns].sum().sum())


def routes_through(near, stop_routes):
    """근처 정류소를 지나는 노선별로 정류소 몇 개를 지나는지 센다."""
    picked = stop_routes[stop_routes['정류소ID'].isin(set(near['정류소ID']))]
    table = picked.groupby('노선명')['정류소ID'].count().reset_index()
    table.columns = ['노선명', '코스 근처 정류소 수']
    return table.sort_values('코스 근처 정류소 수', ascending=False)


# ── 3. 운영 시간 추정 ──────────────────────────────────────────────────
def parse_start_minutes(text):
    """'2026년11월1일 출발시간:08:00', '9시 30분', 'AM 10:00' → 자정부터 센 분(480, 570, 600).

    출발 시각을 못 읽으면 None을 돌려준다.
    """
    if not isinstance(text, str) or '출발시간:' not in text:
        return None
    part = text.split('출발시간:')[-1]
    numbers = []                         # 글자 속 숫자 덩어리를 차례로 모은다: '9시 30분' → ['9', '30']
    digits = ''
    for ch in part:
        if ch.isdigit():
            digits = digits + ch
        elif digits != '':
            numbers.append(digits)
            digits = ''
    if digits != '':
        numbers.append(digits)
    if len(numbers) == 0:
        return None
    if len(numbers[0]) >= 3:             # '0730'처럼 붙여 쓴 경우
        hour = int(numbers[0][:2])
        minute = int(numbers[0][2:])
    else:
        hour = int(numbers[0])
        minute = 0
        if len(numbers) >= 2:
            minute = int(numbers[1])
    if 'PM' in part.upper() and hour < 12:
        hour = hour + 12
    return hour * 60 + minute


def event_km(event):
    """종목 이름 → 거리(km). '풀' 42.195, '하프' 21.1, '10km' 10, '35K' 35. 모르면 None."""
    if event == '풀':
        return 42.195
    if event == '하프':
        return 21.1
    text = event.upper().replace('KM', '').replace('K', '')
    try:
        return float(text)
    except ValueError:
        return None


def limit_minutes(event):
    """종목 → 제한시간(분) 추정값. 풀코스보다 긴 종목은 근거가 없어 None."""
    km = event_km(event)
    if km is None or km > 42.195:
        return None
    if km <= 5:
        return LIMIT_5KM
    if km <= 10:
        return LIMIT_10KM
    if km <= 21.1:
        return LIMIT_HALF
    return LIMIT_FULL


def operating_hours(start_minutes, end_minutes):
    """운영 시간(분) → 버스 표에서 볼 시간대 (시작 시, 끝 시). 예: 08:30~10:00 → (8, 10)

    끝 시각이 10:00처럼 정각이면 10시대는 넣지 않고, 10:01이면 10시대까지 넣는다.
    """
    start_hour = start_minutes // 60
    end_hour = (end_minutes + 59) // 60
    return start_hour, end_hour


def control_label(traffic_control, time_basis):
    """대회의 교통통제 정보를 세 가지로 나눠 표시한다.

    traffic_control: 최종 경유지 CSV의 교통통제 값 (1 = 공식 근거 있음, 빈 값 = 미확인)
    time_basis: races.csv의 운영시간근거
    """
    if time_basis == '공식 통제 시간':
        return '공식 통제 시간'
    if traffic_control == 1:
        return '통제 대상, 시간 미공지'
    return '공식 통제 정보 없음(미확인)'      # 근거가 없을 뿐, '통제 없음'이라는 뜻이 아니다


def minutes_to_clock(minutes):
    """450 → '07:30'"""
    return f'{int(minutes) // 60:02d}:{int(minutes) % 60:02d}'


# ── 4. 과거 대회와 비교 (가중치 없음) ───────────────────────────────────
def band_number(value):
    """버스 평소 운행 횟수 → 단계(1~4). 숫자가 클수록 과거에 버스가 실제로 줄어든 대회가 많았던 규모다."""
    if value < BAND_SMALL:
        return 1
    if value < BAND_MIDDLE:
        return 2
    if value < BAND_LARGE:
        return 3
    return 4


def drop_percent(usual, today):
    """평소 운행과 대회 날 운행 → 줄어든 비율(%). 늘었으면 0."""
    if usual <= 0 or today >= usual:
        return 0
    return int(round((1 - today / usual) * 100))


def band_label(value):
    """버스 평소 운행 횟수 → 규모 구간 이름."""
    if value < BAND_SMALL:
        return f'{BAND_SMALL:,}회 미만'
    if value < BAND_MIDDLE:
        return f'{BAND_SMALL:,}~{BAND_MIDDLE:,}회'
    if value < BAND_LARGE:
        return f'{BAND_MIDDLE:,}~{BAND_LARGE:,}회'
    return f'{BAND_LARGE:,}회 이상'


def race_results(race_stops):
    """버스 실측이 있는 과거 대회마다 평소 운행·대회 날 운행·비율·규모 구간을 구한다."""
    measured = race_stops[race_stops['평소'].notna()]
    table = measured.groupby(['대회번호', '대회명', '날짜'])[['평소', '대회날']].sum().reset_index()
    table = table[table['평소'] > 0].copy()
    table['비율'] = (table['대회날'] / table['평소']).round(2)
    bands = []
    for value in table['평소']:
        bands.append(band_label(value))
    table['구간'] = bands
    return table.sort_values('평소', ascending=False)


def band_summary(results):
    """규모 구간마다 대회 수, 비율 중앙값, 버스가 10% 이상 줄어든 대회 수를 센다."""
    rows = []
    for name in [band_label(0), band_label(BAND_SMALL), band_label(BAND_MIDDLE), band_label(BAND_LARGE)]:
        part = results[results['구간'] == name]
        rows.append({'버스 평소 운행': name, '과거 대회 수': len(part),
                     '대회 날 버스 (중앙값)': part['비율'].median(),
                     '10% 이상 줄어든 대회': int((part['비율'] <= DROP_RATIO).sum())})
    return pd.DataFrame(rows)


def past_results(near, race_stops):
    """내 코스 근처 정류소가 과거 대회 날 실제로 어땠는지 대회별로 모은다.

    race_stops: 대회 × 그 대회 코스 근처 정류소별 평소·대회날 운행 (전처리에서 만든 표)
    결과 열: 대회명, 날짜, 겹친정류소수, 평소, 대회날, 비율 (1.0 = 평소와 같음)
    """
    picked = race_stops[race_stops['정류소ID'].isin(set(near['정류소ID']))]
    picked = picked[picked['평소'].notna()]                 # 버스 실측이 있는 대회만
    groups = picked.groupby(['대회번호', '대회명', '날짜'])
    table = groups[['평소', '대회날']].sum()
    table['겹친정류소수'] = groups['정류소ID'].count()
    table = table.reset_index()
    table = table[table['평소'] > 0].copy()
    table['비율'] = (table['대회날'] / table['평소']).round(2)
    return table.sort_values('겹친정류소수', ascending=False)
