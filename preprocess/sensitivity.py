"""거리 기준 민감도 분석: 거리 기준을 바꾸면 '대회 날 ÷ 평소' 비율이 어떻게 달라지나.

    python preprocess/sensitivity.py      (make_data.py를 먼저 실행해 둔다)

세 가지를 같은 방식으로 본다. 비율 1.0 = 평소와 같음.
    버스   코스에서 100/300/500/1000m 안 정류소의 운영 시간대 운행 횟수    (10/3~11/22 대회)
    도로   코스에서 100/300/500/1000m 안 조사 지점의 운영 시간대 차량 통행량 (10월 대회)
    지하철 출발점에서 300/500/800/1000m 안 역의 하루 하차 인원             (10월 대회)

만드는 파일 (data/processed/)
    sensitivity_bus.csv, sensitivity_road.csv, sensitivity_subway.csv   대회 × 거리별 값
    sensitivity_summary.csv                                             유형 × 거리별 중앙값
    sensitivity.png                                                     그래프
"""
import matplotlib.pyplot as plt
import pandas as pd

import make_data
from make_data import DATA, impact

plt.rcParams['font.family'] = 'Malgun Gothic'        # 윈도 한글 글꼴
plt.rcParams['axes.unicode_minus'] = False

COURSE_DISTANCES = [100, 300, 500, 1000]             # 정류소·도로 지점: 코스에서의 거리(m)
STATION_DISTANCES = [300, 500, 800, 1000]            # 지하철역: 출발점에서의 거리(m)
SAME_START_M = 1000                                  # 출발점이 이 거리 안인 대회가 열린 날은 역의 '평소'에서 뺀다


def race_type(race):
    """races.csv의 교통통제검수 값(O / X / 찾지 못함)으로 유형을 나눈다.

    '찾지 못함'은 자료를 못 찾았다는 뜻이지 '통제 없음'(X)이 아니므로 따로 센다.
    """
    review = race['교통통제검수']
    if review == 'O':
        return '통제 대상'
    if review == 'X':
        return '통제 없음'
    return review                                    # '찾지 못함' (취소 대회의 '해당 없음'은 분석 대상이 아님)


def analyze_course(races, waypoints, places, id_column, days, base, distances):
    """대회마다, 거리마다 '대회 날 합 ÷ 평소 합'을 구한다 (버스와 도로가 같이 쓴다).

    days: 날짜 × 곳별 시간대 값,  base: 곳 × 요일구분별 평소 값
    """
    last_day = days['날짜'].max()
    rows = []
    for _, race in races.iterrows():
        day = race['날짜'].replace('-', '')
        if race['코스종목'] == '' or pd.isna(race['운영시작분']) or day > last_day:
            continue
        start_hour, end_hour = impact.operating_hours(int(race['운영시작분']), int(race['운영종료분']))
        columns = impact.hour_columns(start_hour, end_hour)
        kind = make_data.day_type_of(day)
        distance = make_data.distance_to_race(places, waypoints, race['대회번호'])
        for limit in distances:
            ids = set(places.loc[distance <= limit, id_column])
            today = days[(days['날짜'] == day) & days[id_column].isin(ids)]
            usual = base[(base['요일구분'] == kind) & base[id_column].isin(ids)]
            today_sum = today[columns].sum().sum()
            usual_sum = usual[columns].sum().sum()
            ratio = None
            if usual_sum > 0:
                ratio = round(today_sum / usual_sum, 3)
            rows.append({'대회번호': race['대회번호'], '대회명': race['대회명'], '날짜': race['날짜'],
                         '유형': race_type(race), '운영시간대': f'{start_hour}~{end_hour}시',
                         '거리m': limit, '곳수': len(ids), '평소': round(usual_sum),
                         '대회날': round(today_sum), '비율': ratio})
    return pd.DataFrame(rows)


def analyze_subway(races, stations, subway_days):
    """대회마다, 거리마다 출발점 근처 역의 '대회 날 하차 ÷ 평소 하차'를 구한다."""
    last_day = subway_days['날짜'].max()
    has_start = races[races['출발위도'].notna() & (races['처리상태'] != '대회 취소')]
    rows = []
    for _, race in races.iterrows():
        day = race['날짜'].replace('-', '')
        if race['출발좌표'] != '코스 출발점' or day > last_day:
            continue
        kind = make_data.day_type_of(day)
        # 이 출발점 근처에서 (이 대회를 포함해) 대회가 열린 날은 평소에서 뺀다
        d = impact.point_distance_m(race['출발위도'], race['출발경도'], has_start['출발위도'], has_start['출발경도'])
        busy_days = set(has_start.loc[d <= SAME_START_M, '날짜'].str.replace('-', ''))
        for limit in STATION_DISTANCES:
            near = impact.near_course(stations, [(race['출발위도'], race['출발경도'])], limit)
            names = set(near['역명'])
            mine = subway_days[subway_days['역명'].isin(names)]
            daily = mine.groupby(['날짜', '요일구분'])['하차'].sum().reset_index()
            today = daily[daily['날짜'] == day]['하차'].sum()
            usual_days = daily[(daily['요일구분'] == kind) & ~daily['날짜'].isin(busy_days)]
            usual = None
            ratio = None
            if len(usual_days) > 0 and usual_days['하차'].median() > 0:
                usual = usual_days['하차'].median()
                ratio = round(today / usual, 3)
            rows.append({'대회번호': race['대회번호'], '대회명': race['대회명'], '날짜': race['날짜'],
                         '유형': race_type(race), '거리m': limit, '곳수': len(names),
                         '기준일수': len(usual_days), '평소': usual, '대회날': today, '비율': ratio})
    return pd.DataFrame(rows)


def summarize(table, name):
    """유형 × 거리별로 대회 수와 비율의 중앙값·최솟값을 구한다. 근처에 아무것도 없는 대회는 뺀다."""
    valid = table[table['비율'].notna()]
    groups = valid.groupby(['유형', '거리m'])
    summary = pd.DataFrame({'대회수': groups['비율'].count(),
                            '곳수_중앙값': groups['곳수'].median(),
                            '비율_중앙값': groups['비율'].median().round(3),
                            '비율_최솟값': groups['비율'].min(),
                            '비율_최댓값': groups['비율'].max()}).reset_index()
    summary.insert(0, '분석', name)
    return summary


def draw(summary):
    """분석(버스·도로·지하철)마다 거리별 비율 중앙값을 선으로 그린다."""
    names = ['버스', '도로', '지하철']
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.8))
    for ax, name in zip(axes, names):
        part = summary[summary['분석'] == name]
        for kind in part['유형'].drop_duplicates():
            line = part[part['유형'] == kind]
            ax.plot(line['거리m'], line['비율_중앙값'], marker='o', label=kind)
        ax.axhline(1.0, color='gray', linestyle=':')
        ax.set_title(name + ': 대회 날 ÷ 평소 (중앙값)')
        ax.set_xlabel('거리 기준 (m)')
        ax.set_xticks(sorted(part['거리m'].drop_duplicates()))
        ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(DATA / 'sensitivity.png', dpi=130)


if __name__ == '__main__':
    waypoints = make_data.load_waypoints()
    races = pd.read_csv(DATA / 'races.csv', dtype={'대회번호': str})
    races['코스종목'] = races['코스종목'].fillna('')

    stops = pd.read_csv(DATA / 'stops.csv', dtype={'정류소ID': str})
    bus_days = pd.read_csv(DATA / 'bus_days.csv', dtype={'정류소ID': str, '날짜': str})
    bus_base = pd.read_csv(DATA / 'bus_base.csv', dtype={'정류소ID': str})
    bus = analyze_course(races, waypoints, stops, '정류소ID', bus_days, bus_base, COURSE_DISTANCES)
    make_data.save(bus, 'sensitivity_bus.csv')

    points = pd.read_csv(DATA / 'road_points.csv')
    road_days = pd.read_csv(DATA / 'road_days.csv', dtype={'날짜': str})
    road_base = pd.read_csv(DATA / 'road_base.csv')
    road = analyze_course(races, waypoints, points, '지점번호', road_days, road_base, COURSE_DISTANCES)
    make_data.save(road, 'sensitivity_road.csv')

    stations = pd.read_csv(DATA / 'stations.csv')
    subway_days = pd.read_csv(DATA / 'subway_days.csv', dtype={'날짜': str})
    subway = analyze_subway(races, stations, subway_days)
    make_data.save(subway, 'sensitivity_subway.csv')

    summary = pd.concat([summarize(bus, '버스'), summarize(road, '도로'), summarize(subway, '지하철')])
    make_data.save(summary, 'sensitivity_summary.csv')
    draw(summary)
    print(summary.to_string(index=False))
