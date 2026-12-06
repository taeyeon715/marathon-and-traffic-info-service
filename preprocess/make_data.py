"""원자료(data/raw/)를 화면에서 바로 쓸 수 있는 작은 CSV(data/processed/)로 바꾸는 전처리.

원자료가 바뀌었을 때만 다시 실행하면 된다.
    python preprocess/make_data.py

왜 미리 만드나?
    버스 운행횟수 원자료는 zip 8개(약 110MB)라 화면을 열 때마다 읽으면 느리다.
    그래서 '정류소별 평소 운행 횟수'만 계산해 작은 CSV로 저장해 두고, 화면은 그 CSV만 읽는다.

만드는 파일 (모두 data/processed/)
    stops.csv        정류소ID, 정류소명, 위도, 경도, 자치구
    stop_routes.csv  정류소ID, 노선명
    stations.csv     역명, 호선, 위도, 경도
    races.csv        10~12월 67개 대회 (처리상태, 출발 시각, 교통통제, 운영 시간)
    bus_days.csv     주말·공휴일의 날짜 × 정류소별 05~16시 운행 횟수 (코스 1km 안 정류소만)
    bus_base.csv     정류소 × 요일구분별 05~16시 '평소' 운행 횟수
    road_points.csv  교통량 조사 지점 위치
    road_days.csv    10월 날짜 × 조사 지점별 05~16시 차량 통행량
    road_base.csv    조사 지점 × 요일구분별 05~16시 '평소' 차량 통행량
    race_stops.csv   대회 × 코스 근처 정류소별 평소 운행과 대회 날 실제 운행 (실측·겹침 확인용)
    bus_period.csv   버스 실측이 있는 첫 날과 마지막 날 (화면 안내문용)
    subway_days.csv  9~10월 날짜 × 역별 승차·하차 인원
    shops.csv        음식·소매 가게의 업종과 위치 (카드 ③ 주변 상권)
    race_shops.csv   대회 × 모든 종목 코스 옆 100m 음식·소매 가게 수
"""
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent        # 저장소 최상위 폴더
sys.path.append(str(ROOT))
from src import impact                               # 화면과 같은 계산 함수를 그대로 쓴다

DATA = ROOT / 'data' / 'processed'                   # 앱이 읽는 작은 CSV를 두는 곳
REVIEW = ROOT / 'data' / 'review' / '교통통제_검수표.csv'   # 대회별 교통통제 검수 결과 (O / X / 찾지 못함 / 해당 없음)
RAW = ROOT / 'data' / 'raw'                          # 원자료 (git에 올리지 않음)

HOURS = impact.hour_columns(impact.FIRST_HOUR, impact.LAST_HOUR + 1)   # ['05시', ..., '16시']

EXCLUDE_COURSE_M = 1000   # 그날 대회 코스에서 이 거리 안의 정류소는 그날을 '평소'로 쓰지 않는다 (민감도 분석의 가장 큰 거리와 같게)
EXCLUDE_START_M = 1500    # 코스 좌표가 없는 대회는 출발 장소에서 이 거리 안을 뺀다 (코스가 어디로 뻗는지 몰라 넉넉하게)

# 마라톤 목록에는 없지만 버스가 평소와 달랐던 날·장소 (원인 미확인, 평소에서 뺀다)
EXTRA_EVENTS = [('20261017', 37.5265, 126.9240)]     # 여의도

# 정류소 ARS 번호 앞 두 자리 → 자치구
DISTRICT_CODE = {
    '00': '한강버스', '01': '종로구', '02': '중구', '03': '용산구', '04': '성동구', '05': '광진구',
    '06': '동대문구', '07': '중랑구', '08': '성북구', '09': '강북구', '10': '도봉구', '11': '노원구',
    '12': '은평구', '13': '서대문구', '14': '마포구', '15': '양천구', '16': '강서구', '17': '구로구',
    '18': '금천구', '19': '영등포구', '20': '동작구', '21': '관악구', '22': '서초구', '23': '강남구',
    '24': '송파구', '25': '강동구',
}


def save(table, name):
    """표를 data/processed/에 저장하고 행 수를 알려준다."""
    table.to_csv(DATA / name, index=False, encoding='utf-8-sig')
    print(name, len(table), '행')


def day_type_of(day):
    """'20261011' 같은 날짜 글자 → 요일구분."""
    return impact.day_type(pd.to_datetime(day).date())


# ── 1~3. 정류소, 노선, 지하철역 ─────────────────────────────────────────
def make_stops():
    """정류소 위치 + 자치구."""
    df = pd.read_csv(RAW / '버스/정류소위치/서울시버스정류소위치정보(20261102).csv', dtype=str)
    df = df[df['정류소타입'] != '한강선착장']                   # 한강버스 선착장은 버스가 아니므로 제외
    stops = pd.DataFrame({
        '정류소ID': df['NODE_ID'],
        '정류소명': df['정류소명'],
        '위도': df['Y좌표'].astype(float),
        '경도': df['X좌표'].astype(float),
        '자치구': df['ARS_ID'].str[:2].map(DISTRICT_CODE),
    })
    save(stops, 'stops.csv')
    return stops


def make_stop_routes():
    """정류소마다 지나는 노선 이름."""
    df = pd.read_csv(RAW / '버스/노선별정류소/서울시버스노선별정류소정보(20261102).csv', dtype=str)
    table = pd.DataFrame({'정류소ID': df['NODE_ID'], '노선명': df['노선명']})
    table = table.drop_duplicates()
    save(table, 'stop_routes.csv')


def make_stations():
    """지하철역 위치."""
    df = pd.read_csv(RAW / '지하철/지하철역_GEOM_역사마스터.csv', dtype=str, encoding='utf-8-sig')
    stations = pd.DataFrame({
        '역명': df['역한글명칭'],
        '호선': df['호선명칭'],
        '위도': df['환승역Y좌표'].astype(float),
        '경도': df['환승역X좌표'].astype(float),
    })
    save(stations, 'stations.csv')


# ── 4. 대회 목록 ───────────────────────────────────────────────────────
def load_waypoints():
    return pd.read_csv(DATA / '마라톤_10-12월_최종_경유지.csv', dtype={'대회번호': str})


def course_of(waypoints, race_id, event):
    """대회 하나·종목 하나의 코스를 [(위도, 경도), ...]로 돌려준다."""
    picked = waypoints[(waypoints['대회번호'] == race_id) & (waypoints['종목'] == event)]
    picked = picked.sort_values('순서')
    return list(zip(picked['위도'], picked['경도']))


def events_of(waypoints, race_id):
    """대회 하나에 코스가 있는 종목 목록."""
    picked = waypoints[waypoints['대회번호'] == race_id]
    return list(picked['종목'].drop_duplicates())


def longest_limit(race_id, events, limits):
    """대회의 종목 중 가장 긴 제한시간(분)과 그 근거. 하나도 모르면 (None, '')."""
    best = None
    source = ''
    for event in events:
        official = limits[(limits['대회번호'] == race_id) & (limits['종목'] == event)]
        if len(official) > 0:
            minutes = int(official['제한시간분'].iloc[0])
            note = '공식 제한시간'
        else:
            minutes = impact.limit_minutes(event)
            note = '종목별 제한시간 추정'
        if minutes is not None and (best is None or minutes > best):
            best = minutes
            source = note
    return best, source


def clock_to_minutes(text):
    """'07:30' → 450"""
    hour, minute = text.split(':')
    return int(hour) * 60 + int(minute)


def make_races(waypoints):
    """대회현황(67개)에 출발 시각·교통통제·운영 시간을 붙여 races.csv를 만든다."""
    status = pd.read_csv(DATA / '마라톤_10-12월_대회현황.csv', dtype={'대회번호': str})
    nov = pd.read_csv(DATA / 'marathons_raw.csv', dtype={'번호': str})          # 11~12월 목록
    oct_ = pd.read_csv(DATA / 'marathons_2026_10.csv', dtype={'번호': str})     # 10월 목록
    limits = pd.read_csv(DATA / 'time_limits.csv', dtype={'대회번호': str})
    controls = pd.read_csv(DATA / 'control_times.csv', dtype={'대회번호': str})
    # 교통통제 검수 결과: O / X / 찾지 못함 / 해당 없음 (대회마다 공식 자료로 확인한 값)
    review = pd.read_csv(REVIEW, dtype={'대회번호': str}, keep_default_na=False)
    review = dict(zip(review['대회번호'], review['교통통제']))

    # 두 목록에서 필요한 열만 골라 위아래로 붙인다
    info_columns = ['번호', '대회일시', '주최단체', '접수기간', '홈페이지', '기타소개']
    info = pd.concat([oct_[info_columns], nov[info_columns]])
    races = status.merge(info, left_on='대회번호', right_on='번호', how='left')

    # 출발 장소: 10월 목록의 임시 좌표를 먼저 넣고, 코스가 있는 대회는 실제 코스의 출발점으로 바꾼다
    races = races.merge(oct_[['번호', '출발위도', '출발경도']], on='번호', how='left')
    races['출발좌표'] = '임시(같은 장소 대회·근처 정류소)'
    races.loc[races['출발위도'].isna(), '출발좌표'] = '없음'

    rows = []
    for _, race in races.iterrows():
        race_id = race['대회번호']
        events = events_of(waypoints, race_id)
        row = race.to_dict()
        row['처리상태'] = race['처리상태'].split(' (')[0]          # '경유지 마킹 완료 (최종 CSV 포함)' → 앞부분만
        row['코스종목'] = ','.join(events)

        if len(events) > 0:
            mine = waypoints[waypoints['대회번호'] == race_id]
            start = mine[mine['구분'] == '출발'].iloc[0]
            row['출발위도'] = start['위도']
            row['출발경도'] = start['경도']
            row['출발좌표'] = '코스 출발점'

        # 교통통제: 검수 결과가 O면 1 (계산·필터에 쓰는 값), 검수 결과 글자는 화면 표시용으로 따로 둔다
        row['교통통제검수'] = review.get(race_id, '찾지 못함')
        if row['교통통제검수'] == 'O':
            row['교통통제'] = 1

        # 운영 시간: 공식 통제 시간이 있으면 그것, 없으면 출발 시각 + 가장 긴 종목의 제한시간
        start_minutes = impact.parse_start_minutes(race['대회일시'])
        limit, limit_source = longest_limit(race_id, events, limits)
        official = controls[controls['대회번호'] == race_id]
        if len(official) > 0:
            row['운영시작분'] = clock_to_minutes(official['통제시작'].iloc[0])
            row['운영종료분'] = clock_to_minutes(official['통제종료'].iloc[0])
            row['운영시간근거'] = '공식 통제 시간'
        elif start_minutes is not None and limit is not None:
            row['운영시작분'] = start_minutes
            row['운영종료분'] = start_minutes + limit
            row['운영시간근거'] = '추정: 출발 시각 + ' + limit_source
        else:
            row['운영시간근거'] = '추정 불가'
        row['출발시각분'] = start_minutes
        rows.append(row)

    columns = ['대회번호', '대회명', '날짜', '대회종목', '대회장소', '처리상태', '코스종목', '교통통제', '교통통제검수',
               '출발위도', '출발경도', '출발좌표', '출발시각분', '운영시작분', '운영종료분', '운영시간근거',
               '대회일시', '주최단체', '접수기간', '홈페이지', '기타소개']
    result = pd.DataFrame(rows).reindex(columns=columns)
    result = result.sort_values(['날짜', '대회번호'])
    save(result, 'races.csv')
    return result


# ── 5. 대회 날 영향 정류소 ──────────────────────────────────────────────
def race_day_places(places, id_column, races, waypoints):
    """날짜별로 '그날 대회 영향이 있었을 수 있는 곳(정류소·도로 지점)' 집합을 만든다.

    결과: {'20261011': {ID, ...}, ...}
    places: 위도·경도 열이 있는 표, id_column: 그 표에서 곳을 구분하는 열 이름
    코스가 있는 대회는 모든 종목의 코스 1km 안, 코스가 없는 대회는 출발 장소 1.5km 안.
    """
    affected = {}
    for _, race in races.iterrows():
        if race['처리상태'] == '대회 취소':
            continue
        day = race['날짜'].replace('-', '')
        ids = set()
        events = events_of(waypoints, race['대회번호'])
        for event in events:
            course = course_of(waypoints, race['대회번호'], event)
            d = impact.distance_to_course_m(places['위도'], places['경도'], course)
            ids = ids | set(places.loc[d <= EXCLUDE_COURSE_M, id_column])
        if len(events) == 0 and pd.notna(race['출발위도']):
            d = impact.point_distance_m(race['출발위도'], race['출발경도'], places['위도'], places['경도'])
            ids = set(places.loc[d <= EXCLUDE_START_M, id_column])
        affected[day] = affected.get(day, set()) | ids
    for day, lat, lon in EXTRA_EVENTS:
        d = impact.point_distance_m(lat, lon, places['위도'], places['경도'])
        affected[day] = affected.get(day, set()) | set(places.loc[d <= EXCLUDE_START_M, id_column])
    return affected


# ── 6. 버스 ───────────────────────────────────────────────────────────
def read_bus_days():
    """버스 zip을 모두 읽어 '날짜 × 정류소'별 05~16시 운행 횟수 표를 만든다."""
    raw_hours = []
    for h in HOURS:
        raw_hours.append('버스운행횟수_' + h)
    parts = []
    for zip_path in sorted((RAW / '버스/시간대별_운행횟수').glob('*.zip')):
        with zipfile.ZipFile(zip_path) as zf:
            name = zf.namelist()[0]
            df = pd.read_csv(zf.open(name), dtype=str, encoding='cp949',
                             usecols=['기준_날짜', '정류장_ID'] + raw_hours)
        for column in raw_hours:
            df[column] = pd.to_numeric(df[column], errors='coerce').fillna(0)   # 빈칸 = 운행 없음
        # 같은 정류소를 지나는 여러 노선의 운행 횟수를 정류소 단위로 더한다
        parts.append(df.groupby(['기준_날짜', '정류장_ID'])[raw_hours].sum().reset_index())
        print(' ', zip_path.name, '읽음')
    bus = pd.concat(parts)
    bus.columns = ['날짜', '정류소ID'] + HOURS
    # 실측이 며칠부터 며칠까지 있는지 적어 둔다. 새 zip을 넣고 다시 돌리면 화면 안내문도 따라 바뀐다
    period = pd.DataFrame({'시작': [bus['날짜'].min()], '끝': [bus['날짜'].max()]})
    save(period, 'bus_period.csv')
    return bus


def make_bus_base(bus, stops, affected):
    """정류소별 '평소' 운행 횟수 = 근처에 대회가 없던 날들의 중앙값.

    요일구분을 셋으로 나누는 이유: 버스는 평일·토요일·일요일(공휴일) 시간표가 다르다.
    67개 대회가 모두 토·일 또는 공휴일(10/5 대체공휴일, 10/9 한글날)에 열렸으므로
    대회 날과 비교할 '평소'는 대회가 없던 주말·공휴일이다. 평일은 대회가 없어 뺄 날이 없다.
    """
    bus = bus[bus['정류소ID'].isin(set(stops['정류소ID']))].copy()   # 서울 시내버스 정류소만

    kinds = {}                                                       # 날짜 → 요일구분
    for day in bus['날짜'].drop_duplicates():
        kinds[day] = day_type_of(day)
    bus['요일구분'] = bus['날짜'].map(kinds)

    # 이 정류소가 그날 대회 영향권이었는지 표시하고, 영향권인 날은 뺀다
    marks = []
    for day, stop in zip(bus['날짜'], bus['정류소ID']):
        marks.append(stop in affected.get(day, set()))
    bus['대회영향'] = marks
    clean = bus[~bus['대회영향']]

    # 중앙값: 평균보다 이상한 날 하나에 덜 흔들린다
    groups = clean.groupby(['정류소ID', '요일구분'])
    base = groups[HOURS].median().round(1)
    base['기준일수'] = groups['날짜'].count()          # 며칠로 평소 값을 만들었는지 (적으면 덜 믿을 만함)
    base = base.reset_index()
    save(base, 'bus_base.csv')
    return bus


def make_bus_days(bus, stops, races, waypoints):
    """주말·공휴일의 날짜별 운행 횟수를 코스 1km 안 정류소만 남겨 저장한다 (과거 대회 분석용).

    대회 날만 남기지 않는다. 대회가 없던 주말이 비교 기준이라 필요하다.
    데이터 양은 '코스 근처 정류소'와 '05~16시'만 남기는 방식으로 줄인다.
    """
    near_ids = set()
    for _, race in races.iterrows():
        for event in events_of(waypoints, race['대회번호']):
            course = course_of(waypoints, race['대회번호'], event)
            d = impact.distance_to_course_m(stops['위도'], stops['경도'], course)
            near_ids = near_ids | set(stops.loc[d <= EXCLUDE_COURSE_M, '정류소ID'])
    days = bus[(bus['요일구분'] != '평일') & bus['정류소ID'].isin(near_ids)]
    save(days[['날짜', '요일구분', '정류소ID', '대회영향'] + HOURS], 'bus_days.csv')


# ── 상권 (카드 ③) ─────────────────────────────────────────────────────
SHOP_KINDS = ['음식', '소매']     # 길을 막으면 손님 발길이 끊기는 업종만 (사무실·학원 등은 뺀다)


def make_shops():
    """소상공인시장진흥공단 상가 정보(서울)에서 음식·소매 가게의 업종과 위치만 남긴다."""
    path = list((RAW / '상권').glob('*.csv'))[0]
    shops = pd.read_csv(path, dtype=str, usecols=['상권업종대분류명', '위도', '경도'])
    shops = shops[shops['상권업종대분류명'].isin(SHOP_KINDS)]
    shops.columns = ['업종', '경도', '위도']                # 원자료 열 순서: 업종, 경도, 위도
    shops['위도'] = pd.to_numeric(shops['위도'], errors='coerce').round(6)
    shops['경도'] = pd.to_numeric(shops['경도'], errors='coerce').round(6)
    shops = shops.dropna()[['업종', '위도', '경도']]
    save(shops, 'shops.csv')
    return shops


def make_race_shops(shops, races, waypoints):
    """대회마다 모든 종목 코스 옆(100m) 음식·소매 가게 수를 센다 (카드 ③의 적음·보통·많음 기준)."""
    rows = []
    for race_id in waypoints['대회번호'].drop_duplicates():
        courses = []
        for event in events_of(waypoints, race_id):
            courses.append(course_of(waypoints, race_id, event))
        near = impact.shops_near_courses(shops, courses)
        name = races.loc[races['대회번호'] == race_id, '대회명'].iloc[0]
        rows.append({'대회번호': race_id, '대회명': name, '가게수': len(near),
                     '음식': int((near['업종'] == '음식').sum()), '소매': int((near['업종'] == '소매').sum())})
    save(pd.DataFrame(rows), 'race_shops.csv')


# ── 7. 도로 교통량 ─────────────────────────────────────────────────────
def make_road(races, waypoints):
    """교통량 조사 지점 위치, 10월 날짜별 통행량(유입+유출 합), 지점별 평소 통행량. (민감도 분석용)"""
    points = pd.read_csv(RAW / '도로/교통량_수집지점(2026-10).csv')
    points['지점번호'] = points['지점번호'].ffill()               # 유출 행은 지점번호가 비어 있어 윗줄 값으로 채운다
    points = points.drop_duplicates('지점번호')
    points = points[['지점번호', '지점명칭', '위도', '경도']]
    save(points, 'road_points.csv')

    volume = pd.read_csv(RAW / '도로/교통량_시간대별(2026-10).csv')
    names = {}
    for h in range(impact.FIRST_HOUR, impact.LAST_HOUR + 1):      # '5시' → '05시' (버스 표와 열 이름 맞추기)
        names[f'{h}시'] = f'{h:02d}시'
    volume = volume.rename(columns=names)
    volume['날짜'] = volume['일자'].astype(str)
    days = volume.groupby(['날짜', '지점번호'])[HOURS].sum().reset_index()
    kinds = []
    for day in days['날짜']:
        kinds.append(day_type_of(day))
    days['요일구분'] = kinds
    save(days[['날짜', '요일구분', '지점번호'] + HOURS], 'road_days.csv')

    # 평소 통행량: 버스와 같은 규칙 (근처에 대회가 있던 날은 빼고 중앙값)
    affected = race_day_places(points, '지점번호', races, waypoints)
    keep = []
    for day, point in zip(days['날짜'], days['지점번호']):
        keep.append(point not in affected.get(day, set()))
    clean = days[keep]
    base = clean.groupby(['지점번호', '요일구분'])[HOURS].median().round().reset_index()
    save(base, 'road_base.csv')


# ── 8. 지하철 승하차 ───────────────────────────────────────────────────
def make_subway_days():
    """9~10월 날짜 × 역별 승차·하차 인원. 호선이 여러 개인 역은 합친다."""
    parts = []
    for month in ['202609', '202610']:
        path = RAW / f'지하철_승하차/CARD_SUBWAY_MONTH_{month}.csv'
        parts.append(pd.read_csv(path, dtype=str, encoding='utf-8-sig', index_col=False))
    df = pd.concat(parts)
    df['역명'] = df['역명'].str.split('(').str[0]                  # '삼각지(전쟁기념관)' → '삼각지' (역 위치 표와 이름 맞추기)
    df['승차'] = df['승차총승객수'].astype(int)
    df['하차'] = df['하차총승객수'].astype(int)
    days = df.groupby(['사용일자', '역명'])[['승차', '하차']].sum().reset_index()
    days = days.rename(columns={'사용일자': '날짜'})
    kinds = []
    for day in days['날짜']:
        kinds.append(day_type_of(day))
    days['요일구분'] = kinds
    save(days[['날짜', '요일구분', '역명', '승차', '하차']], 'subway_days.csv')


# ── 9. 대회별 근처 정류소와 요약 ────────────────────────────────────────
def distance_to_race(places, waypoints, race_id):
    """표의 각 곳에서 그 대회의 모든 종목 코스까지 가장 가까운 거리(m)."""
    best = None
    for event in events_of(waypoints, race_id):
        course = course_of(waypoints, race_id, event)
        d = impact.distance_to_course_m(places['위도'], places['경도'], course)
        if best is None:
            best = d
        else:
            best = np.minimum(best, d)               # 종목마다 잰 거리 중 더 가까운 값
    return best


def sum_by_stop(table, columns):
    """정류소마다 고른 시간대 열을 더해 {정류소ID: 합} 딕셔너리로 만든다."""
    totals = table[columns].sum(axis=1)              # 행마다 시간대 열을 가로로 더한다
    return dict(zip(table['정류소ID'], totals))


def make_race_stops(stops, races, waypoints, bus):
    """대회마다 코스 근처(100m) 정류소를 적고, 버스 실측이 있는 날이면 평소·대회 날 운행도 적는다.

    화면에서 두 가지에 쓴다.
      실측: 내 코스 근처 정류소가 과거 대회 날 실제로 얼마나 줄었나
      겹침: 내 코스 근처 정류소가 같은 날 다른 대회 코스 근처이기도 한가
    """
    base = pd.read_csv(DATA / 'bus_base.csv', dtype={'정류소ID': str})
    last_day = bus['날짜'].max()                      # 버스 실측이 있는 마지막 날
    rows = []
    for _, race in races.iterrows():
        if len(events_of(waypoints, race['대회번호'])) == 0:
            continue
        distance = distance_to_race(stops, waypoints, race['대회번호'])
        near_ids = list(stops.loc[distance <= impact.BUFFER_M, '정류소ID'])
        day = race['날짜'].replace('-', '')
        usual = {}
        today = {}
        has_data = pd.notna(race['운영시작분']) and day <= last_day
        if has_data:
            start_hour, end_hour = impact.operating_hours(int(race['운영시작분']), int(race['운영종료분']))
            columns = impact.hour_columns(start_hour, end_hour)
            kind = day_type_of(day)
            usual = sum_by_stop(base[(base['요일구분'] == kind) & base['정류소ID'].isin(near_ids)], columns)
            today = sum_by_stop(bus[(bus['날짜'] == day) & bus['정류소ID'].isin(near_ids)], columns)
        for stop in near_ids:
            row = {'대회번호': race['대회번호'], '대회명': race['대회명'], '날짜': race['날짜'], '정류소ID': stop}
            if has_data and stop in usual:
                row['평소'] = usual[stop]
                row['대회날'] = today.get(stop, 0)    # 그날 기록이 없으면 한 대도 안 지나간 것
            rows.append(row)
    table = pd.DataFrame(rows).reindex(columns=['대회번호', '대회명', '날짜', '정류소ID', '평소', '대회날'])
    save(table, 'race_stops.csv')


if __name__ == '__main__':
    stops = make_stops()
    make_stop_routes()
    make_stations()
    waypoints = load_waypoints()
    races = make_races(waypoints)
    affected = race_day_places(stops, '정류소ID', races, waypoints)
    bus = read_bus_days()
    bus = make_bus_base(bus, stops, affected)
    make_bus_days(bus, stops, races, waypoints)
    make_road(races, waypoints)
    make_subway_days()
    make_race_stops(stops, races, waypoints, bus)
    make_race_shops(make_shops(), races, waypoints)
    print('끝')
