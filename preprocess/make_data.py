"""원자료(공공데이터)를 화면에서 바로 쓸 수 있는 작은 CSV로 바꾸는 전처리 스크립트.

한 번만 실행하면 된다. 결과는 data/ 폴더에 저장된다.
    python preprocess/make_data.py "C:/.../마라톤_공공데이터"

왜 미리 만드나?
    버스 운행횟수 원자료는 zip 7개(약 95MB)라 화면을 열 때마다 읽으면 느리다.
    그래서 '정류소별 평소 운행 횟수'만 계산해 작은 CSV(bus_base.csv)로 저장해 두고,
    화면(app)은 그 CSV만 읽는다. (10/7 파일 수업: 계산 결과를 파일로 남기기)

만드는 파일
    data/stops.csv        정류소ID, 정류소명, 위도, 경도, 자치구
    data/stop_routes.csv  정류소ID, 노선명  (어떤 노선이 그 정류소를 지나는지)
    data/stations.csv     역명, 호선, 위도, 경도
    data/bus_base.csv     정류소ID, 요일구분, 05시~14시 평소 운행 횟수
    data/races_all.csv    10~12월 대회 (출발 좌표, 출발 시각 포함)
    data/past_summary.csv 11~12월 대회별 버스 노출·근처 정류소 수 (백분위 비교용)
"""
import sys
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent      # 저장소 최상위 폴더
sys.path.append(str(ROOT))
import impact                                        # 화면과 같은 계산 함수를 그대로 쓴다

DATA = ROOT / 'data'
HOURS = [f'{h:02d}시' for h in range(5, 15)]         # 05시 ~ 14시만 쓴다 (마라톤은 오전 행사)

# 정류소 ARS 번호 앞 두 자리 → 자치구 (정류소별 노선현황 파일의 '구분' 표와 같음)
DISTRICT_CODE = {
    '00': '한강버스', '01': '종로구', '02': '중구', '03': '용산구', '04': '성동구', '05': '광진구',
    '06': '동대문구', '07': '중랑구', '08': '성북구', '09': '강북구', '10': '도봉구', '11': '노원구',
    '12': '은평구', '13': '서대문구', '14': '마포구', '15': '양천구', '16': '강서구', '17': '구로구',
    '18': '금천구', '19': '영등포구', '20': '동작구', '21': '관악구', '22': '서초구', '23': '강남구',
    '24': '송파구', '25': '강동구',
}

# 평소 기준값을 만들 후보 날짜 (버스 자료 기간 9/28~11/15 안의 주말·공휴일)
SUNDAY_LIKE = ['20261004', '20261005', '20261011', '20261018', '20261025',
               '20261101', '20261108', '20261115']           # 일요일 + 10/5(월, 대체공휴일)
SATURDAY_LIKE = ['20261003', '20261009', '20261010', '20261017', '20261024',
                 '20261031', '20261107', '20261114']         # 토요일 + 10/3·10/9 (운행 규모가 토요일과 비슷)

# 마라톤 목록에는 없지만 버스가 평소와 달랐던 날·장소 (TOPIS 공지로 원인 확인 필요)
EXTRA_EVENTS = [('20261017', 37.5265, 126.9240, '여의도, 원인 미확인')]

EXCLUDE_COURSE_M = 1000   # 그날 대회 코스에서 이 거리 안의 정류소는 그날을 '평소'로 쓰지 않는다
EXCLUDE_START_M = 1500    # 코스 좌표가 없는 대회(10월)는 출발점에서 이 거리 안을 제외한다


def make_stops(raw):
    """1단계: 정류소 위치 + 자치구."""
    df = pd.read_excel(raw / '버스/정류소위치/서울시버스정류소위치정보(20261102).xlsx', dtype=str)
    df = df[df['정류소타입'] != '한강선착장']                   # 한강버스 선착장은 버스가 아니므로 제외
    stops = pd.DataFrame({
        '정류소ID': df['NODE_ID'],
        '정류소명': df['정류소명'],
        '위도': df['Y좌표'].astype(float),
        '경도': df['X좌표'].astype(float),
        '자치구': df['ARS_ID'].str[:2].map(DISTRICT_CODE),
    })
    stops.to_csv(DATA / 'stops.csv', index=False, encoding='utf-8-sig')
    print('stops.csv', len(stops), '행')
    return stops


def make_stop_routes(raw):
    """2단계: 정류소마다 지나는 노선 이름."""
    df = pd.read_excel(raw / '버스/노선별정류소/서울시버스노선별정류소정보(20261102).xlsx', dtype=str)
    table = pd.DataFrame({'정류소ID': df['NODE_ID'], '노선명': df['노선명']}).drop_duplicates()
    table.to_csv(DATA / 'stop_routes.csv', index=False, encoding='utf-8-sig')
    print('stop_routes.csv', len(table), '행')


def make_stations(raw):
    """3단계: 지하철역 위치."""
    df = pd.read_csv(raw / '지하철/지하철역_GEOM_역사마스터.csv', dtype=str, encoding='utf-8-sig')
    stations = pd.DataFrame({
        '역명': df['역한글명칭'],
        '호선': df['호선명칭'],
        '위도': df['환승역Y좌표'].astype(float),
        '경도': df['환승역X좌표'].astype(float),
    })
    stations.to_csv(DATA / 'stations.csv', index=False, encoding='utf-8-sig')
    print('stations.csv', len(stations), '행')


def make_races_all():
    """4단계: 10월 목록 + 11~12월 목록을 하나로 합치고 출발 좌표·출발 시각을 붙인다."""
    nov = pd.read_csv(DATA / 'marathons_raw.csv', dtype={'번호': str})
    oct_ = pd.read_csv(DATA / 'marathons_2026_10.csv', dtype={'번호': str})
    waypoints = pd.read_csv(DATA / 'waypoints.csv', dtype={'대회번호': str})

    # 11~12월은 waypoints의 '출발' 지점을 출발 좌표로 쓴다
    starts = waypoints[waypoints['구분'] == '출발'].groupby('대회번호')[['위도', '경도']].first()
    nov['출발위도'] = nov['번호'].map(starts['위도'])
    nov['출발경도'] = nov['번호'].map(starts['경도'])
    nov['출발좌표출처'] = 'waypoints.csv'

    columns = ['번호', '대회명', '날짜', '대회일시', '대회종목', '대회장소', '교통통제',
               '출발위도', '출발경도', '출발좌표출처']
    races = pd.concat([oct_[columns], nov[columns]])             # 11/9 pandas: concat으로 위아래로 붙이기
    races['출발시'] = races['대회일시'].apply(impact.parse_start_hour)
    races = races.sort_values('날짜')
    races.to_csv(DATA / 'races_all.csv', index=False, encoding='utf-8-sig')
    print('races_all.csv', len(races), '행')
    return races, waypoints


def course_of(waypoints, race_id):
    """대회 하나의 가장 긴 종목 코스를 [(위도, 경도), ...]로 돌려준다. 없으면 빈 리스트."""
    course = waypoints[(waypoints['대회번호'] == race_id) & waypoints['위도'].notna()]
    if course.empty:
        return []
    longest = course['종목'].value_counts().index[0]               # 경유지가 가장 많은 종목
    course = course[course['종목'] == longest].copy()
    course['순서'] = pd.to_numeric(course['순서'], errors='coerce')
    course = course.sort_values('순서')
    return list(zip(course['위도'].astype(float), course['경도'].astype(float)))


def race_day_stops(stops, races, waypoints):
    """5단계: 날짜별로 '그날 대회 영향이 있었을 수 있는 정류소' 집합을 만든다.

    결과: {'20261011': {정류소ID, ...}, ...}  (9/28 딕셔너리 + 집합)
    """
    affected = {}
    for _, race in races.iterrows():
        day = race['날짜'].replace('-', '')
        course = course_of(waypoints, race['번호'])
        if len(course) >= 2:
            d = impact.distance_to_course_m(stops['위도'], stops['경도'], course)
            ids = set(stops.loc[d <= EXCLUDE_COURSE_M, '정류소ID'])
        elif pd.notna(race['출발위도']):
            d = impact.point_distance_m(race['출발위도'], race['출발경도'], stops['위도'], stops['경도'])
            ids = set(stops.loc[d <= EXCLUDE_START_M, '정류소ID'])
        else:
            ids = set()                                            # 좌표가 없는 대회는 제외 못 함
        affected[day] = affected.get(day, set()) | ids
    for day, lat, lon, note in EXTRA_EVENTS:
        d = impact.point_distance_m(lat, lon, stops['위도'], stops['경도'])
        affected[day] = affected.get(day, set()) | set(stops.loc[d <= EXCLUDE_START_M, '정류소ID'])
    return affected


def read_bus_days(raw, days):
    """버스 zip 7개에서 필요한 날짜만 읽어 '정류소×날짜'별 시간대 운행 합을 만든다."""
    wanted_cols = ['기준_날짜', '정류장_ID'] + [f'버스운행횟수_{h}' for h in HOURS]
    parts = []
    for zip_path in sorted((raw / '버스/시간대별_운행횟수').glob('*.zip')):
        with zipfile.ZipFile(zip_path) as zf:
            name = zf.namelist()[0]
            try:
                df = pd.read_csv(zf.open(name), dtype=str, usecols=wanted_cols, encoding='utf-8-sig')
            except UnicodeDecodeError:                            # 파일마다 인코딩이 달라서 (10/7 예외 처리)
                df = pd.read_csv(zf.open(name), dtype=str, usecols=wanted_cols, encoding='cp949')
        df = df[df['기준_날짜'].isin(days)]
        for h in HOURS:
            df[h] = pd.to_numeric(df[f'버스운행횟수_{h}'], errors='coerce').fillna(0)
        # 같은 정류소를 지나는 여러 노선의 운행 횟수를 정류소 단위로 더한다
        parts.append(df.groupby(['기준_날짜', '정류장_ID'])[HOURS].sum().reset_index())
        print(' ', zip_path.name, '읽음')
    bus = pd.concat(parts)
    bus.columns = ['날짜', '정류소ID'] + HOURS
    return bus


def make_bus_base(raw, stops, races, waypoints):
    """6단계: 정류소별 '평소' 운행 횟수 = 근처에 대회가 없던 날들의 중앙값."""
    affected = race_day_stops(stops, races, waypoints)
    bus = read_bus_days(raw, SUNDAY_LIKE + SATURDAY_LIKE)
    bus = bus[bus['정류소ID'].isin(set(stops['정류소ID']))]       # 서울 시내버스 정류소만 남긴다

    # 이 정류소가 그날 대회 영향권이었는지 표시하고, 영향권인 날은 뺀다
    bus['대회영향'] = [stop in affected.get(day, set()) for day, stop in zip(bus['날짜'], bus['정류소ID'])]
    clean = bus[~bus['대회영향']].copy()
    clean['요일구분'] = '토요일'
    clean.loc[clean['날짜'].isin(SUNDAY_LIKE), '요일구분'] = '일요일·공휴일'

    # 중앙값: 평균보다 이상한 날 하나에 덜 흔들린다
    base = clean.groupby(['정류소ID', '요일구분'])[HOURS].median().round(1).reset_index()
    # 몇 개 날짜로 평소 값을 만들었는지도 남긴다 (같은 묶음 순서라 그대로 붙일 수 있다)
    base['기준일수'] = clean.groupby(['정류소ID', '요일구분'])['날짜'].count().values
    base.to_csv(DATA / 'bus_base.csv', index=False, encoding='utf-8-sig')
    print('bus_base.csv', len(base), '행 (정류소×요일구분)')
    return base


def make_past_summary(stops, races, waypoints, base):
    """7단계: 11~12월 대회마다 같은 계산을 해 두고, 새 코스와 비교(백분위)할 때 쓴다."""
    stations = pd.read_csv(DATA / 'stations.csv')
    stop_routes = pd.read_csv(DATA / 'stop_routes.csv', dtype=str)
    rows = []
    for _, race in races.iterrows():
        course = course_of(waypoints, race['번호'])
        if len(course) < 2:
            continue
        date = pd.to_datetime(race['날짜']).date()
        kind = impact.day_type(date)
        if kind == '평일':
            kind = '토요일'
        start = int(race['출발시'])
        near = impact.nearby_stops(stops, course)
        near_stations = impact.nearby_stations(stations, course[0][0], course[0][1])
        rows.append({
            '번호': race['번호'], '대회명': race['대회명'], '날짜': race['날짜'],
            '교통통제': race['교통통제'],
            '코스길이km': impact.course_length_km(course),
            '근처정류소수': len(near),
            '노선수': len(impact.routes_through(near, stop_routes)),
            '버스노출': impact.bus_exposure(near, base, kind, start, start + 3),
            '800m역수': len(set(near_stations['역명'])),
            '자치구수': len(impact.district_count(near)),
        })
    summary = pd.DataFrame(rows)
    summary.to_csv(DATA / 'past_summary.csv', index=False, encoding='utf-8-sig')
    print('past_summary.csv', len(summary), '행')


if __name__ == '__main__':
    raw = Path(sys.argv[1])            # 마라톤_공공데이터 폴더 경로
    stops = make_stops(raw)
    make_stop_routes(raw)
    make_stations(raw)
    races, waypoints = make_races_all()
    base = make_bus_base(raw, stops, races, waypoints)
    make_past_summary(stops, races, waypoints, base)
    print('끝')
