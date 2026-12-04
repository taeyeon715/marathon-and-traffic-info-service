"""코스 진단 탭: 입력 → 계산(impact.py) → 결과 표시.

화면 흐름
  1. 왼쪽: 코스(기존 대회 불러오기 / 새 코스 올리기)·날짜·운영 시간 입력
  2. 오른쪽: 지도 (내 코스, 그날 열리는 다른 대회 코스, 코스 근처 정류소)
  3. 아래: 진단 결과 카드 세 개 (①②는 어디에 그려도 값이 나오고, ③은 과거 기록이 있는 길에서만 나온다)
       ① 코스 근처 버스: 코스 근처 정류소에 평소 버스가 몇 번 서나 (과거 대회 사분위수로 4단계)
       ② 대신 탈 지하철: 그 정류소 중 지하철역이 500m 안에 있는 곳이 몇 %인가
       ③ 과거 기록: 그 정류소들이 과거 대회 날 실제로 얼마나 줄었나 (감소율 %)
  4. 맨 아래: 10~12월 대회 전체 진단 결과 (src/season.py)

이 파일에서 찾기
  load_data            CSV 읽기
  other_courses, draw_map, show_legend    지도
  default_hours, show_control_note        입력 보조
  show_exposure_card, show_station_card, show_past_card    카드 ①②③
  show_diagnosis       화면 전체 (app.py가 부르는 함수)
"""
import datetime

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from src import impact
from src.season import show_season
from src.course_input import (add_clicked_point, click_buttons, pick_existing_course,
                              start_click_course, upload_gpx)

MODE_EXISTING = '기존 코스로 진단하기'
MODE_NEW = '새로운 코스 올리기'
MY_COLOR = '#000000'      # 내가 입력한 코스: 검정
MY_WEIGHT = 9             # 내 코스 선 굵기 (다른 대회 코스보다 굵게)
OTHER_WEIGHT = 6          # 그날 열리는 다른 대회 코스 선 굵기 (지도를 축소해도 보이게 굵게)
START_RADIUS = 9          # 다른 대회 출발점에 찍는 원 크기 (축소한 지도에서 위치를 찾기 쉽게)
# 다른 대회 코스에 차례로 쓰는 색 (흰 지도 위에서 잘 보이는 진한 색 10개. 코스가 더 많으면 처음부터 다시 쓴다)
OTHER_COLORS = ['#d00000', '#0047ff', '#008a00', '#ff6a00', '#8e00c9',
                '#00a3a3', '#e6007e', '#7a4a00', '#005f73', '#6b7a00']
BAND_COUNT = 4            # 버스 규모 단계 수 (사분위수로 4등분, impact.band_number가 1~4를 돌려준다)


@st.cache_data
def load_data():
    """전처리에서 만든 CSV를 한 번만 읽는다. (st.cache_data: 다시 실행돼도 다시 읽지 않음)"""
    data = {}
    stops = pd.read_csv('data/processed/stops.csv', dtype={'정류소ID': str})
    data['stations'] = pd.read_csv('data/processed/stations.csv')
    data['stops'] = impact.add_station_distance(stops, data['stations'])   # 정류소마다 가까운 역과 거리
    data['bus_base'] = pd.read_csv('data/processed/bus_base.csv', dtype={'정류소ID': str})
    data['stop_routes'] = pd.read_csv('data/processed/stop_routes.csv', dtype={'정류소ID': str})
    data['races'] = pd.read_csv('data/processed/races.csv', dtype={'대회번호': str})
    data['waypoints'] = pd.read_csv('data/processed/마라톤_10-12월_최종_경유지.csv', dtype={'대회번호': str})
    data['race_stops'] = pd.read_csv('data/processed/race_stops.csv', dtype={'대회번호': str, '정류소ID': str})
    data['bus_period'] = pd.read_csv('data/processed/bus_period.csv', dtype=str)
    return data


def period_text(bus_period):
    """버스 실측 기간을 '9/28~11/22' 모양의 글자로 만든다."""
    start = bus_period['시작'].iloc[0]                      # '20260928'
    end = bus_period['끝'].iloc[0]
    return f'{int(start[4:6])}/{int(start[6:])}~{int(end[4:6])}/{int(end[6:])}'


# ── 지도 ───────────────────────────────────────────────────────────────
def other_courses(races, waypoints, date, skip_id):
    """그날 열리는 대회의 코스를 종목별로 모은다. 색을 차례로 붙인다.

    결과: [{'이름': '대회명 · 종목', '색': '#d00000', '코스': [(위도, 경도), ...]}, ...]
    skip_id: 내가 불러온 대회 번호 (내 코스로 이미 그리므로 뺀다)
    """
    today = races[(races['날짜'] == str(date)) & (races['대회번호'] != skip_id)]
    result = []
    for _, race in today.iterrows():
        mine = waypoints[waypoints['대회번호'] == race['대회번호']]
        for event in mine['종목'].drop_duplicates():
            points = mine[mine['종목'] == event].sort_values('순서')
            color = OTHER_COLORS[len(result) % len(OTHER_COLORS)]
            result.append({'이름': f"{race['대회명']} · {event}", '색': color,
                           '코스': list(zip(points['위도'], points['경도']))})
    return result


def draw_map(course, others, near):
    """folium 지도 하나에 다른 대회 코스 → 내 코스 → 근처 정류소 순서로 겹쳐 그린다."""
    if course:
        center = course[0]
    elif others:
        center = others[0]['코스'][0]
    else:
        center = (37.5665, 126.9780)                       # 서울시청
    m = folium.Map(location=center, zoom_start=13, tiles='OpenStreetMap')

    for other in others:                                   # 그날 다른 대회 코스: 대회·종목마다 다른 진한 색
        folium.PolyLine(other['코스'], color=other['색'], weight=OTHER_WEIGHT, opacity=1,
                        tooltip=other['이름']).add_to(m)
        # 출발점에 같은 색 큰 원을 찍는다 (흰 테두리라 선 위에서도 눈에 띈다)
        folium.CircleMarker(other['코스'][0], radius=START_RADIUS, color='white', weight=2, fill=True,
                            fill_color=other['색'], fill_opacity=1,
                            tooltip='출발: ' + other['이름']).add_to(m)

    if len(course) >= 2:                                   # 내 코스: 굵은 검정 (나중에 그려야 위에 보인다)
        folium.PolyLine(course, color=MY_COLOR, weight=MY_WEIGHT, opacity=1, tooltip='입력한 코스').add_to(m)
    for lat, lon in course:
        folium.CircleMarker((lat, lon), radius=2, color=MY_COLOR, fill=True).add_to(m)

    for _, row in near.iterrows():                         # 근처 정류소: 주황 원
        folium.CircleMarker((row['위도'], row['경도']), radius=5, color='#d97706', fill=True, fill_opacity=0.8,
                            tooltip=f"정류소 {row['정류소명']} ({row['거리m']:.0f}m)").add_to(m)

    # 내 코스와 다른 대회 코스가 모두 한 화면에 들어오도록 지도 범위를 맞춘다
    points = list(course)
    for other in others:
        points = points + other['코스']
    if len(points) >= 2:
        lats = []
        lons = []
        for lat, lon in points:
            lats.append(lat)
            lons.append(lon)
        m.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]], padding=(20, 20))
    return m


def show_legend(others):
    """지도 아래에 '색 = 어느 대회·종목'을 적는다."""
    if not others:
        return
    lines = []
    for other in others:
        lines.append(f"<span style='color:{other['색']}'>●━━</span> {other['이름']}")
    st.markdown('**이 날 열리는 다른 대회 코스** (선에 마우스를 올려도 이름이 나옴)<br>' + '<br>'.join(lines),
                unsafe_allow_html=True)


# ── 입력 보조 ──────────────────────────────────────────────────────────
def default_hours(race):
    """불러온 대회의 운영 시간을 슬라이더 처음 값으로 쓴다. 모르면 7~10시."""
    if race is None or pd.isna(race['운영시작분']):
        return (7, 10)
    start_hour, end_hour = impact.operating_hours(int(race['운영시작분']), int(race['운영종료분']))
    return (max(start_hour, 4), min(end_hour, 17))


def show_control_note(race):
    """불러온 대회의 교통통제 정보를 네 가지 구분으로 알려준다."""
    label = impact.control_label(race['교통통제'], race['운영시간근거'], race['교통통제검수'])
    if pd.isna(race['운영시작분']):
        st.caption(f'교통통제: **{label}** · 운영 시간을 추정할 자료가 없음')
        return
    hours = f"{impact.minutes_to_clock(race['운영시작분'])}~{impact.minutes_to_clock(race['운영종료분'])}"
    if label == '공식 통제 시간':
        st.caption(f'교통통제: **공식 통제 시간 {hours}**')
    else:
        st.caption(f"교통통제: **{label}** · 예상 운영 시간 {hours} ({race['운영시간근거']})")


# ── 진단 결과 카드 세 개 ───────────────────────────────────────────────
def show_exposure_card(data, near, kind, start_hour, end_hour):
    """① 코스 근처 버스: 운영 시간 동안 코스 근처 정류소에 평소 버스가 서는 횟수와 그 단계(1~4)."""
    exposure = impact.bus_exposure(near, data['bus_base'], kind, start_hour, end_hour)
    routes = impact.routes_through(near, data['stop_routes'])
    results = impact.race_results(data['race_stops'])       # 실측이 있는 과거 대회들
    edges = impact.band_edges(results)
    stage = impact.band_number(exposure, edges)
    rank = impact.rank_among(exposure, results)
    same = results[results['단계'] == stage]
    dropped = same[same['비율'] <= impact.DROP_RATIO]
    controlled_ids = set(data['races'].loc[data['races']['교통통제'] == 1, '대회번호'])
    dropped_controlled = int(dropped['대회번호'].isin(controlled_ids).sum())

    st.markdown('##### ① 코스 근처 버스')
    col1, col2 = st.columns(2)
    col1.metric('근처 정류소', f'{len(near)}곳')
    col2.metric('지나는 노선', f'{len(routes)}개')
    st.metric(f'평소 버스 정차 횟수 ({start_hour}~{end_hour}시)', f'{exposure:,}회')
    st.caption('정류소마다 버스가 선 횟수를 더한 값 (버스 1대가 정류소 3곳에 서면 3회)')
    if rank > len(results):                                # 과거 어느 대회보다도 작음
        rank_text = f'과거 대회 {len(results)}개보다 모두 작음'
    else:
        rank_text = f'과거 대회 {len(results)}개 중 {rank}번째 규모'
    st.progress(stage / BAND_COUNT, text=f'{impact.band_label(stage, edges)} · {rank_text}')
    st.caption(f'같은 단계 과거 대회 {len(same)}개 중 {len(dropped)}개가 버스 10% 이상 감소 '
               f'(그중 교통통제 대회 {dropped_controlled}개)')
    with st.expander('단계 산정 기준'):
        st.dataframe(impact.band_summary(results, controlled_ids), hide_index=True, width='stretch')
        st.caption(f'버스 실측이 있는 과거 대회 {len(results)}개를 평소 버스 정차 횟수 순으로 4등분(사분위수)')
    with st.expander('근처를 지나는 버스 노선'):
        st.dataframe(routes, hide_index=True, width='stretch')


def show_station_card(data, near, course):
    """② 대신 탈 지하철: 코스 근처 정류소 중 지하철역이 걸어갈 거리 안에 있는 곳의 비율."""
    limit = impact.STATION_WALK_M
    count, share = impact.station_share(near)
    seoul_count, seoul_share = impact.station_share(data['stops'])
    st.markdown('##### ② 대신 탈 지하철')
    label = f'지하철역 {limit}m 안 정류소'
    if near.empty:
        st.metric(label, '정류소 없음')
        st.progress(0, text='코스 근처에 버스 정류소가 없음')
    elif not impact.enough_stops(len(near)):
        # 정류소가 적으면 한두 곳 차이로 0%·100%가 되므로 개수만 보여준다
        st.metric(label, f'{len(near)}곳 중 {count}곳')
        st.progress(0, text=f'정류소 {impact.MIN_STOPS}곳 미만은 비율을 내지 않음')
    else:
        st.metric(label, f'{share}%', f'{len(near)}곳 중 {count}곳', delta_color='off')
        st.progress(share / 100, text=f'서울 전체 정류소는 {seoul_share}%')
    name, distance = impact.nearest_station(course[0][0], course[0][1], data['stations'])
    st.caption(f'출발점에서 가장 가까운 역: {name} {distance:,}m')
    st.caption('버스가 줄거나 길이 막혀도 걸어서 지하철을 탈 수 있는 정류소의 비율임. 거리는 직선거리')
    far = near[near['역거리m'] > limit]
    with st.expander(f'역에서 먼 정류소 {len(far)}곳'):
        st.dataframe(far[['정류소명', '가까운역', '역거리m']], hide_index=True, width='stretch')


def show_past_card(data, near):
    """③ 과거 기록: 내 코스 근처 정류소가 과거 대회 날 실제로 몇 % 줄었나."""
    st.markdown('##### ③ 과거 기록')
    past = impact.past_results(near, data['race_stops'])
    if past.empty:
        st.metric('과거 대회 날 버스', '기록 없음')
        st.progress(0, text='이 코스 근처 정류소는 과거 대회 코스 근처였던 적이 없음')
        return
    usual = past['평소'].sum()
    today = past['대회날'].sum()
    counts = f'평소 {int(usual):,}회 → 대회 날 {int(today):,}회'
    detail = f"과거 대회 {len(past)}건 · 정류소 {int(past['겹친정류소수'].max())}곳"
    if not impact.enough_sample(usual):
        # 평소 횟수가 적으면 대회가 없는 날에도 크게 흔들려서 %를 보여주지 않는다
        st.metric('과거 대회 날 버스', '기록 적음', detail, delta_color='off')
        st.progress(0, text=counts)
        st.caption(f'{impact.SMALL_SAMPLE}회 미만은 대회 없는 날에도 크게 흔들림')
    else:
        percent = impact.drop_percent(usual, today)
        st.metric('과거 대회 날 버스', f'{percent}% 감소', detail, delta_color='off')
        st.progress(percent / 100, text=counts)
        st.caption('내 코스 근처 정류소가 과거 대회 코스 근처이기도 했던 날의 실제 기록임. 예측이 아님')
    with st.expander('기록 출처 대회'):
        table = past[['날짜', '대회명', '겹친정류소수', '평소', '대회날', '비율']]
        st.dataframe(table.round({'평소': 0, '대회날': 0}), hide_index=True, width='stretch')
        st.caption('비율 1.0 = 평소와 같음. 겹친정류소수가 적으면 값이 크게 흔들릴 수 있음')


# ── 화면 전체 ──────────────────────────────────────────────────────────
def show_diagnosis():
    data = load_data()
    races = data['races']
    start_click_course()
    bus_period = period_text(data['bus_period'])
    # 대회 날 버스 실측이 있는 대회 번호 (불러올 대회 목록에 표시하려고)
    measured = data['race_stops'][data['race_stops']['평소'].notna()]
    measured_ids = set(measured['대회번호'])
    near_stop_ids = set(data['race_stops']['대회번호'])   # 코스 근처(100m)에 정류소가 하나라도 있는 대회

    st.subheader('코스 진단')
    mode = st.radio('진단할 코스', [MODE_EXISTING, MODE_NEW], horizontal=True, label_visibility='collapsed')

    left, right = st.columns([1, 2])

    # ── 1. 입력 ─────────────────────────────────────────────
    with left:
        race = None                                        # 불러온 대회 (새 코스면 None)
        method = ''
        if mode == MODE_EXISTING:
            course, race = pick_existing_course(races, data['waypoints'], measured_ids, near_stop_ids)
            if race is not None:
                show_control_note(race)
        else:
            method = st.radio('코스 넣는 방법', ['지도에 직접 찍기', 'GPX 파일 올리기'])
            if method == '지도에 직접 찍기':
                click_buttons()
                course = st.session_state.click_course
            else:
                course = upload_gpx()

        if race is None:
            first_day = None                               # 처음에는 날짜도 비워 둔다 (지도에 아무것도 안 그림)
            race_id = ''
        else:
            first_day = datetime.date.fromisoformat(race['날짜'])
            race_id = race['대회번호']
        # key에 대회 번호를 넣어서, 다른 대회를 불러오면 날짜와 시간이 그 대회 값으로 바뀌게 한다
        date = st.date_input('대회 날짜', value=first_day, key=f'date_{race_id}')
        start_hour, end_hour = st.slider('예상 운영 시간', 4, 17, default_hours(race), format='%d시',
                                         key=f'hours_{race_id}')
        if len(course) >= 2:
            st.metric('코스 길이', f'{impact.course_length_km(course)} km')

    # ── 2. 계산 ─────────────────────────────────────────────
    if date is None:
        others = []                                        # 날짜를 고르기 전에는 다른 대회 코스를 그리지 않는다
    else:
        others = other_courses(races, data['waypoints'], date, race_id)
    if len(course) >= 2:
        near = impact.nearby_stops(data['stops'], course)
    else:
        near = data['stops'].iloc[0:0]                     # 빈 표

    # ── 지도 ────────────────────────────────────────────────
    with right:
        result = st_folium(draw_map(course, others, near), height=520, use_container_width=True,
                           key='diagnosis_map', returned_objects=['last_clicked'])
        if method == '지도에 직접 찍기':
            add_clicked_point(result)
        st.caption(f'굵은 검정 선: 입력한 코스 · 색 선과 큰 원: 그날 다른 대회 코스와 출발점 · '
                   f'주황: 코스 {impact.BUFFER_M}m 안 정류소')
        show_legend(others)

    if len(course) < 2:
        return
    if date is None:
        st.info('대회 날짜 선택 필요')
        return

    # ── 3. 진단 결과 카드 세 개 ──────────────────────────────
    kind = impact.day_type(date)
    st.divider()
    st.markdown(f'#### 진단 결과 · {date} ({kind}) · {start_hour}시~{end_hour}시')
    col1, col2, col3 = st.columns(3)
    with col1:
        with st.container(border=True):
            show_exposure_card(data, near, kind, start_hour, end_hour)
    with col2:
        with st.container(border=True):
            show_station_card(data, near, course)
    with col3:
        with st.container(border=True):
            show_past_card(data, near)
    st.caption(f'버스 실측 기간은 {bus_period}. 평소 운행은 근처에 대회가 없던 같은 요일구분({kind}) 날들의 중앙값임')

    # ── 4. 10~12월 대회 전체 진단 결과 (src/season.py) ────────
    exposure = impact.bus_exposure(near, data['bus_base'], kind, start_hour, end_hour)
    show_season(data, near, exposure)
