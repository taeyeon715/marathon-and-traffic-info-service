"""코스 진단에 쓰는 계산 함수 모음 (화면 코드 없음).

코스는 언제나 [(위도, 경도), (위도, 경도), ...] 모양의 리스트로 다룬다.
전처리(preprocess/)와 화면(src/diagnosis.py)이 같은 함수를 쓰기 때문에
과거 대회와 새로 입력한 코스가 똑같은 방식으로 계산된다.

이 파일에서 찾기 (어느 화면이 쓰나)
  1. 거리 계산        코스 근처 정류소 고르기                (지도, 카드 ①②③)
  2. 버스             평소 버스 정차 횟수, 지나는 노선        (카드 ①)
  3. 운영 시간 추정   출발 시각 + 제한시간, 교통통제 구분     (입력 칸)
  4. 과거 대회와 비교 버스 단계(1~4), 대회 날 감소율          (카드 ①③)
  5. 대신 탈 지하철   정류소에서 역까지 거리, 역 근처 비율    (카드 ②, 10~12월 전체 결과)
  6. 같은 날 대회     그날 열리는 다른 대회와 겹치는 정류소   (진단 결과 위 한 줄)
  7. 같은 길 대회     코스 좌표끼리 비교해 겹친 길이(km)      (지도의 겹친 구간)
  8. 주변 상권        코스 옆 음식·소매 가게 수, 3단계         (카드 ③)
"""
import numpy as np
import pandas as pd

# ── 상수: 숫자에 이름을 붙여 두면 "왜 이 값인지" 설명하기 쉽다 ──────────────
M_PER_DEG_LAT = 110540   # 위도 1도 ≈ 110.5 km
M_PER_DEG_LON = 88290    # 경도 1도 ≈ 111.3 km × cos(37.55°) → 서울 위도에서 약 88.3 km
# 정류소 거리는 민감도 분석(preprocess/sensitivity.py)으로 정했다
BUFFER_M = 100           # 코스 근처 정류소: 통제 대회 버스 비율이 100m 0.69 → 300m 0.74 → 500m 0.79 → 1km 0.94로 옅어져 가장 좁은 값
FIRST_HOUR = 5           # 버스 기준값 표의 첫 시간대 (05시: 첫차 무렵)
LAST_HOUR = 16           # 버스 기준값 표의 마지막 시간대 (16시: 풀코스 통제가 오후까지 이어져서)

# 버스 규모 단계: 실측이 있는 과거 대회를 '평소 버스 정차 횟수' 순으로 줄 세워 4등분(사분위수)한다.
# 경계값을 사람이 고르지 않고 데이터에서 계산하므로, 과거 대회가 늘면 경계도 함께 바뀐다.
BAND_QUANTILES = [0.25, 0.5, 0.75]
DROP_RATIO = 0.9         # 대회 날 버스가 평소의 0.9배 이하(10% 이상 감소)면 '줄었다'고 센다
# 과거 실측의 평소 정차 횟수가 이보다 적으면 %를 보여주지 않는다.
# 대회가 없던 주말에도 평소 80회 미만이면 10~19%의 날이 '10% 이상 감소'로 보였고, 80회 이상부터 5% 아래였다
SMALL_SAMPLE = 80
# 대신 탈 지하철: 서울 정류소 11,215곳에서 가장 가까운 역까지 거리의 중앙값이 483m라서,
# 500m로 자르면 서울 정류소가 거의 반반(52%)으로 나뉜다
STATION_WALK_M = 500
# 근처 정류소가 이보다 적으면 비율 대신 개수로 보여준다.
# 서울 평균(52%)인 곳이라도 우연히 0%나 100%가 나올 확률: 3곳 25%, 5곳 6%, 10곳 0.2% (0.52ⁿ + 0.48ⁿ)
MIN_STOPS = 10
# 같은 길 대회: 코스 좌표끼리 직접 비교한다 (버스 정류장을 거치지 않음)
OVERLAP_STEP_M = 50      # 내 코스를 이 간격의 점으로 나눠서 하나씩 본다 (점 하나 = 길 50m)
OVERLAP_M = 30           # 다른 대회 코스 선과 이 거리 안이면 같은 길 (왕복 8차로 도로 폭 ≈ 30m, 손으로 찍은 좌표 오차 감안)
MIN_OVERLAP_KM = 0.5     # 이만큼 이상 겹쳐야 '같은 길을 지나간 대회'로 센다 (교차로에서 엇갈리기만 하면 약 60m)
# 주변 상권: 코스 옆 음식·소매 가게 수. 길을 막으면 손님 발길이 끊기는 업종만 센다 (사무실 등은 뺀다)
SHOP_M = 100             # 코스 옆 정류장과 같은 거리 기준 (BUFFER_M)
SHOP_QUANTILES = [1 / 3, 2 / 3]   # 지난 대회를 가게 수 순으로 3등분 → 적음·보통·많음 (경계를 사람이 고르지 않는다)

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


def control_label(traffic_control, time_basis, review=''):
    """대회의 교통통제 정보를 네 가지로 나눠 표시한다.

    traffic_control: races.csv의 교통통제 값 (1 = 검수 결과 O, 빈 값 = 그 밖)
    time_basis: races.csv의 운영시간근거
    review: races.csv의 교통통제검수 값 (O / X / 찾지 못함 / 해당 없음)
    """
    if time_basis == '공식 통제 시간':
        return '공식 통제 시간'
    if traffic_control == 1:
        return '통제 대상, 시간 미공지'
    if review == 'X':
        return '교통통제 없음'
    return '교통통제 정보 없음'               # 찾지 못했을 뿐, '통제 없음'이라는 뜻이 아니다


def minutes_to_clock(minutes):
    """450 → '07:30'"""
    return f'{int(minutes) // 60:02d}:{int(minutes) % 60:02d}'


# ── 4. 과거 대회와 비교 (가중치 없음) ───────────────────────────────────
def band_edges(results):
    """과거 대회들의 평소 버스 정차 횟수를 4등분하는 경계 3개(1사분위수, 중앙값, 3사분위수)."""
    return [int(round(results['평소'].quantile(q))) for q in BAND_QUANTILES]


def band_number(value, edges):
    """버스 정차 횟수 → 단계(1~4). 경계값과 같으면 위 단계로 넣는다."""
    stage = 1
    for edge in edges:
        if value >= edge:
            stage += 1
    return stage


def drop_percent(usual, today):
    """평소 운행과 대회 날 운행 → 줄어든 비율(%). 늘었으면 0."""
    if usual <= 0 or today >= usual:
        return 0
    return int(round((1 - today / usual) * 100))


def enough_sample(usual):
    """평소 정차 횟수가 SMALL_SAMPLE 이상이면 True. 적으면 % 감소를 믿기 어렵다."""
    return usual >= SMALL_SAMPLE


def band_label(stage, edges):
    """단계 번호 → '1단계 (88회 미만)' 같은 이름."""
    if stage == 1:
        return f'1단계 ({edges[0]:,}회 미만)'
    if stage == len(edges) + 1:
        return f'{stage}단계 ({edges[-1]:,}회 이상)'
    return f'{stage}단계 ({edges[stage - 2]:,}~{edges[stage - 1]:,}회)'


def rank_among(value, results):
    """과거 대회 중 몇 번째 규모인가 (1 = 가장 큼)."""
    return int((results['평소'] > value).sum()) + 1


def race_results(race_stops):
    """버스 실측이 있는 과거 대회마다 평소 운행·대회 날 운행·비율·단계(1~4)를 구한다."""
    measured = race_stops[race_stops['평소'].notna()]
    table = measured.groupby(['대회번호', '대회명', '날짜'])[['평소', '대회날']].sum().reset_index()
    table = table[table['평소'] > 0].copy()
    table['비율'] = (table['대회날'] / table['평소']).round(2)
    edges = band_edges(table)
    table['단계'] = [band_number(value, edges) for value in table['평소']]
    return table.sort_values('평소', ascending=False)


def band_summary(results, controlled_ids):
    """단계마다 대회 수, 비율 중앙값, 버스가 10% 이상 줄어든 대회 수와 그중 교통통제 대회 수를 센다.

    controlled_ids: 교통통제 대상 대회 번호 집합
    """
    edges = band_edges(results)
    rows = []
    for stage in range(1, len(edges) + 2):
        part = results[results['단계'] == stage]
        dropped = part[part['비율'] <= DROP_RATIO]
        rows.append({'단계': band_label(stage, edges), '과거 대회 수': len(part),
                     '대회 날 버스 (중앙값)': part['비율'].median(),
                     '10% 이상 줄어든 대회': len(dropped),
                     '그중 교통통제 대회': int(dropped['대회번호'].isin(controlled_ids).sum())})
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


# ── 5. 대신 탈 지하철 ──────────────────────────────────────────────────
def nearest_station(lat, lon, stations):
    """한 점에서 가장 가까운 지하철역의 이름과 직선거리(m)."""
    d = point_distance_m(lat, lon, stations['위도'], stations['경도'])
    i = d.argmin()                                          # 가장 가까운 역의 위치
    return stations['역명'].iloc[i], int(round(d[i]))


def add_station_distance(stops, stations):
    """정류소 표에 '가까운역', '역거리m' 열을 붙인다."""
    names = []
    distances = []
    for lat, lon in zip(stops['위도'], stops['경도']):
        name, distance = nearest_station(lat, lon, stations)
        names.append(name)
        distances.append(distance)
    result = stops.copy()
    result['가까운역'] = names
    result['역거리m'] = distances
    return result


def station_share(near):
    """정류소 중 지하철역이 걸어갈 거리(STATION_WALK_M) 안에 있는 곳의 수와 비율(%)."""
    if len(near) == 0:
        return 0, 0
    count = int((near['역거리m'] <= STATION_WALK_M).sum())
    return count, int(round(count / len(near) * 100))


def enough_stops(count):
    """정류소가 MIN_STOPS곳 이상이면 True. 적으면 한두 곳 차이로 비율이 0%·100%가 된다."""
    return count >= MIN_STOPS


def season_table(race_stops, stops, races):
    """10~12월 대회마다 코스 근처 정류소 수, 그중 역 근처 정류소 수, 평소·대회 날 버스를 한 표로 모은다.

    버스 실측이 없는 대회(실측 기간 뒤에 열리는 대회)는 평소·대회날이 빈 값이다.
    """
    merged = race_stops.merge(stops[['정류소ID', '역거리m']], on='정류소ID')
    merged['역근처'] = merged['역거리m'] <= STATION_WALK_M
    groups = merged.groupby(['대회번호', '대회명', '날짜'])
    table = groups[['평소', '대회날']].sum(min_count=1)       # min_count=1: 값이 하나도 없으면 0이 아니라 빈 값
    table['정류소'] = groups['정류소ID'].count()
    table['역근처'] = groups['역근처'].sum()
    table = table.reset_index()
    table['역근처비율'] = (table['역근처'] / table['정류소'] * 100).round()
    table = table.merge(races[['대회번호', '교통통제검수']], on='대회번호')
    return table.sort_values('정류소', ascending=False)


# ── 6. 같은 날 대회 ────────────────────────────────────────────────────
def same_day_races(races, race_stops, date, skip_id, near_ids):
    """그날 열리는 다른 대회마다 내 코스 근처 정류소와 몇 곳이 겹치는지 센다.

    race_stops: 대회 × 그 대회 코스 100m 안 정류소 (전처리에서 만든 표)
    skip_id: 내가 불러온 대회 번호 (자기 자신은 뺀다)
    near_ids: 내 코스 근처 정류소ID 집합
    결과 열: 대회명, 교통통제(검수 결과), 코스(있음 / 없음), 겹친정류소 (코스가 없으면 빈 값)
    """
    today = races[(races['날짜'] == str(date)) & (races['대회번호'] != skip_id)
                  & (races['처리상태'] != '대회 취소')]
    rows = []
    for _, race in today.iterrows():
        theirs = set(race_stops.loc[race_stops['대회번호'] == race['대회번호'], '정류소ID'])
        has_course = isinstance(race['코스종목'], str) and race['코스종목'] != ''
        row = {'대회명': race['대회명'], '교통통제': race['교통통제검수'], '코스': '있음' if has_course else '없음',
               '겹친정류소': None}
        if has_course:
            row['겹친정류소'] = len(theirs & set(near_ids))   # 집합의 교집합: 두 코스 모두 근처인 정류소
        rows.append(row)
    return pd.DataFrame(rows, columns=['대회명', '교통통제', '코스', '겹친정류소'])


# ── 7. 같은 길 대회 (코스 좌표끼리 비교) ────────────────────────────────
def split_course(points, step_m=OVERLAP_STEP_M):
    """코스를 약 step_m 간격의 점들로 나눈다. 점마다 '그 점이 맡은 길 길이(m)'도 함께 돌려준다.

    선분을 같은 길이 조각으로 나누고 조각 끝마다 점을 둔다. 손으로 찍은 경유지는 50m보다 촘촘할 때가 많아서,
    점 하나를 무조건 50m로 세면 길이가 부풀려진다. 그래서 조각의 실제 길이를 적어 둔다.
    결과: ([(위도, 경도), ...], [길이m, ...])  (첫 점은 길이 0)
    """
    result = [points[0]]
    lengths = [0.0]
    for i in range(len(points) - 1):
        lat1, lon1 = points[i]
        lat2, lon2 = points[i + 1]
        length = float(point_distance_m(lat1, lon1, lat2, lon2))
        pieces = max(1, round(length / step_m))          # 이 선분을 몇 조각으로 나눌까 (반올림: 999.9m도 20조각)
        for k in range(1, pieces + 1):
            result.append((lat1 + (lat2 - lat1) * k / pieces, lon1 + (lon2 - lon1) * k / pieces))
            lengths.append(length / pieces)
    return result, lengths


def shared_roads(my_course, other_courses):
    total, shared, per_race, _ = shared_road_sections(my_course, other_courses)
    return total, shared, per_race


def shared_road_sections(my_course, other_courses):
    """내 코스와 다른 대회들이 겹친 길을 센다.

    my_course: 내 코스 [(위도, 경도), ...]
    other_courses: {대회번호: [코스, 코스, ...]} (대회마다 종목별 코스 목록)
    결과: (내 코스 길이 km, 어느 대회와든 겹친 길이 km, {대회번호: 그 대회와 겹친 길이 km})
          대회별 값은 MIN_OVERLAP_KM 이상인 대회만 넣는다.
    """
    points, lengths = split_course(my_course)
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    lengths = np.array(lengths) / 1000                     # km
    any_hit = np.zeros(len(points), dtype=bool)            # 점마다 '어느 대회와든 겹쳤나'
    per_race = {}
    for race_id, courses in other_courses.items():
        hit = np.zeros(len(points), dtype=bool)
        for course in courses:
            if len(course) >= 2:
                hit = hit | (distance_to_course_m(lats, lons, course) <= OVERLAP_M)
        km = round(float(lengths[hit].sum()), 1)
        if km >= MIN_OVERLAP_KM:
            per_race[race_id] = km
            any_hit = any_hit | hit
    # 조각의 끝점에 저장한 판정을 지도에 그릴 선으로 바꾼다.
    sections = []
    for i in range(1, len(points)):
        if any_hit[i]:
            if i == 1 or not any_hit[i - 1]:
                sections.append([points[i - 1]])
            sections[-1].append(points[i])
    return round(float(lengths.sum()), 1), round(float(lengths[any_hit].sum()), 1), per_race, sections


# ── 8. 주변 상권 ───────────────────────────────────────────────────────
def nearby_shops(shops, points, limit_m=SHOP_M):
    """코스에서 limit_m 안에 있는 가게. shops: 업종·위도·경도 표 (전처리에서 음식·소매만 남긴 것)

    가게가 24만 곳이라 전부 거리를 재면 느리다. 먼저 코스를 둘러싼 네모(여유 limit_m) 밖 가게를 빼고 잰다.
    """
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    pad_lat = limit_m / M_PER_DEG_LAT
    pad_lon = limit_m / M_PER_DEG_LON
    box = shops[(shops['위도'] >= min(lats) - pad_lat) & (shops['위도'] <= max(lats) + pad_lat)
                & (shops['경도'] >= min(lons) - pad_lon) & (shops['경도'] <= max(lons) + pad_lon)]
    if len(box) == 0:
        return box
    return box[distance_to_course_m(box['위도'], box['경도'], points) <= limit_m]


def shops_near_courses(shops, courses):
    """여러 코스(한 대회의 종목들) 중 하나라도 limit 안인 가게. 두 코스에 다 가까운 가게는 한 번만 센다."""
    parts = []
    for course in courses:
        if len(course) >= 2:
            parts.append(nearby_shops(shops, course))
    if not parts:
        return shops.iloc[0:0]
    near = pd.concat(parts)
    return near[~near.index.duplicated()]                   # 같은 가게(같은 행 번호)는 한 번만


def shop_edges(race_shops):
    """지난 대회들의 코스 옆 가게 수를 3등분하는 경계 2개."""
    return [int(round(race_shops['가게수'].quantile(q))) for q in SHOP_QUANTILES]

