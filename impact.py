"""코스 진단에 쓰는 계산 함수 모음 (화면 코드 없음).

강의에서 배운 것만 사용한다.
- 9/16 제어문(if/for), 9/21 함수(def, return, 기본값 인수)
- 9/23 리스트, 9/28 튜플·집합·딕셔너리
- 11/4 NumPy(배열 연산, 불리언 마스크, np.where)
- 11/9 pandas(마스크 필터, groupby, sort_values)

코스는 언제나 [(위도, 경도), (위도, 경도), ...] 모양의 리스트로 다룬다.
"""
import numpy as np
import pandas as pd

# ── 상수: 숫자에 이름을 붙여 두면 "왜 이 값인지" 설명하기 쉽다 ──────────────
M_PER_DEG_LAT = 110540   # 위도 1도 ≈ 110.5 km
M_PER_DEG_LON = 88290    # 경도 1도 ≈ 111.3 km × cos(37.55°) → 서울 위도에서 약 88.3 km
BUFFER_M = 100           # 코스에서 이 거리(m) 안의 정류소를 '코스 근처'로 본다 (파일럿에서 50/100/300m 비교)
STATION_RADIUS_M = 800   # 출발점에서 이 거리 안의 지하철역을 '가까운 역'으로 본다
WALK_M_PER_MIN = 75      # 걷는 속도 (분당 75m, 시속 4.5km)
DETOUR = 1.3             # 직선거리 → 실제 걷는 거리로 바꾸는 계수 (길이 구불구불해서)
SAME_PLACE_M = 500       # 출발점이 이 거리 안이면 '같은 장소'로 본다
NEAR_RACE_M = 3000       # 같은 날 출발점이 이 거리 안이면 '근처 대회'로 본다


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


def distance_to_course_m(stop_lat, stop_lon, points):
    """정류소(여러 개)에서 코스까지의 최단거리(m)를 배열로 돌려준다.

    코스는 '선분'의 모음이다. 선분마다 "점에서 선분까지 거리"를 구하고
    그중 가장 작은 값을 남긴다. (중학교 수학의 정사영과 같은 원리)
    """
    sx = np.array(stop_lon, dtype=float) * M_PER_DEG_LON   # 정류소 좌표를 m 단위로
    sy = np.array(stop_lat, dtype=float) * M_PER_DEG_LAT

    if len(points) == 1:                                    # 점이 하나뿐이면 그 점까지 거리
        return point_distance_m(points[0][0], points[0][1], stop_lat, stop_lon)

    best = None
    for i in range(len(points) - 1):                        # 선분 하나씩
        ay, ax = points[i][0] * M_PER_DEG_LAT, points[i][1] * M_PER_DEG_LON
        by, bx = points[i + 1][0] * M_PER_DEG_LAT, points[i + 1][1] * M_PER_DEG_LON
        length2 = (bx - ax) ** 2 + (by - ay) ** 2
        if length2 == 0:                                    # 같은 점이 두 번 찍힌 경우
            length2 = 1
        # t: 선분 위에서 정류소와 가장 가까운 지점의 위치 (0 = 시작점, 1 = 끝점)
        t = ((sx - ax) * (bx - ax) + (sy - ay) * (by - ay)) / length2
        t[t < 0] = 0                                        # 시작점보다 앞이면 시작점
        t[t > 1] = 1                                        # 끝점보다 뒤면 끝점
        cx = ax + t * (bx - ax)                             # 가장 가까운 지점의 좌표
        cy = ay + t * (by - ay)
        d = ((sx - cx) ** 2 + (sy - cy) ** 2) ** 0.5
        if best is None:
            best = d
        else:
            best = np.where(d < best, d, best)              # 더 가까운 값만 남기기
    return best


# ── 2. 버스 ───────────────────────────────────────────────────────────
def nearby_stops(stops, points, buffer_m=BUFFER_M):
    """코스에서 buffer_m 안에 있는 정류소만 골라 '거리m' 열을 붙여 돌려준다."""
    result = stops.copy()
    result['거리m'] = distance_to_course_m(result['위도'], result['경도'], points)
    result = result[result['거리m'] <= buffer_m]            # 불리언 마스크로 필터
    return result.sort_values('거리m')


def day_type(date):
    """날짜(datetime.date) → 버스 기준값을 고를 요일 구분."""
    holidays = {'2026-10-03', '2026-10-05', '2026-10-09', '2026-12-25',
                '2027-01-01', '2027-03-01', '2027-05-05'}  # 필요하면 공휴일을 더 넣는다
    if str(date) in holidays or date.weekday() == 6:
        return '일요일·공휴일'
    if date.weekday() == 5:
        return '토요일'
    return '평일'


def hour_columns(start_hour, end_hour):
    """시간창(예: 7시~10시)을 기준값 표의 열 이름 목록(['07시','08시','09시'])으로 바꾼다."""
    columns = []
    for h in range(start_hour, end_hour):
        if 5 <= h <= 14:                                    # 기준값 표에는 05시~14시만 있다
            columns.append(f'{h:02d}시')
    return columns


def bus_exposure(near, bus_base, kind, start_hour, end_hour):
    """코스 근처 정류소를 지나는 '평소' 버스 운행 횟수의 합.

    bus_base: 정류소ID × 요일구분별 05시~14시 평소 운행 횟수 (전처리에서 만든 표)
    kind: '일요일·공휴일' 또는 '토요일'
    """
    columns = hour_columns(start_hour, end_hour)
    if not columns or near.empty:
        return 0
    base = bus_base[bus_base['요일구분'] == kind]
    base = base[base['정류소ID'].isin(set(near['정류소ID']))]
    return int(base[columns].sum().sum())


def hourly_profile(near, bus_base, kind):
    """시간대별(05~14시) 평소 운행 합. 막대그래프용."""
    base = bus_base[bus_base['요일구분'] == kind]
    base = base[base['정류소ID'].isin(set(near['정류소ID']))]
    columns = hour_columns(5, 15)
    return base[columns].sum()


def routes_through(near, stop_routes):
    """근처 정류소를 지나는 노선별로 정류소 몇 개를 지나는지 센다."""
    picked = stop_routes[stop_routes['정류소ID'].isin(set(near['정류소ID']))]
    table = picked.groupby('노선명')['정류소ID'].count().reset_index()
    table.columns = ['노선명', '코스 근처 정류소 수']
    return table.sort_values('코스 근처 정류소 수', ascending=False)


def district_count(near):
    """코스 근처 정류소가 속한 자치구 목록. 2개 이상이면 '광역 교통통제' 기준에 해당."""
    names = set(near['자치구'].dropna())
    names.discard('한강버스')
    return sorted(names)


# ── 3. 지하철 ─────────────────────────────────────────────────────────
def nearby_stations(stations, lat, lon, radius_m=STATION_RADIUS_M):
    """출발점에서 radius_m 안의 지하철역 (가까운 순). 걷는 시간(분)도 붙인다."""
    result = stations.copy()
    result['거리m'] = point_distance_m(lat, lon, result['위도'], result['경도'])
    result['도보분'] = (result['거리m'] * DETOUR / WALK_M_PER_MIN).round()
    result = result[result['거리m'] <= radius_m]
    return result.sort_values('거리m')


# ── 4. 겹치는 대회·같은 장소 반복 ───────────────────────────────────────
def same_day_races(races, date, lat, lon):
    """같은 날 열리는 대회 목록과 출발점 사이 거리(km). races에는 출발위도·출발경도 열이 있어야 한다."""
    found = races[races['날짜'] == str(date)].copy()
    found['출발점거리km'] = (point_distance_m(lat, lon, found['출발위도'], found['출발경도']) / 1000).round(1)
    return found.sort_values('출발점거리km')


def same_place_races(races, lat, lon, radius_m=SAME_PLACE_M):
    """출발점이 radius_m 안인 과거·예정 대회 (같은 장소를 몇 번 쓰는지)."""
    found = races.copy()
    found['출발점거리m'] = point_distance_m(lat, lon, found['출발위도'], found['출발경도'])
    found = found[found['출발점거리m'] <= radius_m]
    return found.sort_values('날짜')


# ── 5. 등급 (가중치 없음) ──────────────────────────────────────
def size_class(people):
    """참가자 수 → 규모 등급. 1,000명은 국민체육진흥법상 안전관리계획 사전 통보 기준."""
    if people < 1000:
        return '소규모'
    elif people < 10000:
        return '중규모'
    elif people < 30000:
        return '대규모'
    else:
        return '초대형'


def control_class(hours):
    """통제 시간(시간) → 등급. 서울 사례: 여성마라톤 1.7h, 서울하프 5.5h, 서울마라톤 9.5h."""
    if hours <= 0:
        return '통제 없음'
    elif hours < 2:
        return '짧음'
    elif hours < 5:
        return '보통'
    elif hours < 8:
        return '김'
    else:
        return '매우 김'


def parse_start_hour(text, default=8):
    """'2026년11월1일 출발시간:08:00', '9시 30분', 'AM 10:00' 같은 글자에서 출발 '시'만 뽑는다."""
    if not isinstance(text, str) or '출발시간' not in text:
        return default
    part = text.split('출발시간:')[-1]
    digits = ''
    for ch in part:                      # 앞에서부터 숫자만 모으다가 숫자가 끝나면 멈춘다
        if ch.isdigit():
            digits = digits + ch
        elif digits:
            break
    if digits == '':
        return default
    hour = int(digits[:2]) if len(digits) >= 3 else int(digits)   # '0730' 같은 경우 앞 두 자리
    if 'PM' in part.upper() and hour < 12:
        hour = hour + 12
    return hour
