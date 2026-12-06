"""코스 진단 탭: 화면 배치와 흐름 (지도는 diagnosis_map.py, 카드·팝업은 cards.py, 계산은 impact.py).

화면 흐름
  0. 처음 화면: 큰 버튼 두 개 (왼쪽 '기존 대회 코스 진단', 오른쪽 '새로운 코스 올리기')
     누른 쪽을 st.session_state.diag_mode에 적어 두고, 그 작업 화면을 보여준다.
  1. 작업 화면 (두 방식 모두 같은 배치, 스크롤 없이 한 화면에)
       왼쪽: 지도 + 그 아래 날짜·시간·코스 정보와 범례
       오른쪽(테두리 상자): 대회 이름 → 카드 세 개 (각 제목 옆에 '자세히' 버튼)
  2. 진단한 코스는 session_state에 남겨, '10~12월 대회 비교' 탭(season.py) 그래프에 ★로 표시한다.

기존 대회는 입력이 대회 하나뿐이다. 날짜·운영 시간은 대회 자료에서 가져오고,
종목은 고르지 않고 버스와 지하철은 전체 종목, 겹친 구간은 {longest} 기준한다 (지난 대회 분석과 같은 방식).

이 파일에서 찾기
  load_data                       CSV 읽기
  choose_mode, back_row           처음 화면 큰 버튼 두 개, 작업 화면 맨 위 줄
  race_hours, race_courses_with_kinds, remember_course   기존 대회 준비, 비교 탭에 넘기기
  show_existing, show_new         두 작업 화면
  show_diagnosis                  탭 전체 (app.py가 부르는 함수)
"""
import datetime

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from src import impact
from src.cards import no_strike, same_day_info, shared_info, show_cards
from src.course_input import pick_race, race_courses, start_click_course, upload_gpx
from src.diagnosis_map import (MAP_HEIGHT, base_map, course_layer, kinds_of, near_stops_of, other_courses,
                               show_click_map, show_legend)

MODE_EXISTING = 'existing'
MODE_NEW = 'new'
METHOD_CLICK = '지도에 직접 찍기'
METHOD_GPX = 'GPX 파일 올리기'
DEFAULT_HOURS = (7, 10)      # 운영 시간을 모를 때 쓰는 시간 (대부분 대회가 7~8시 출발)
WEEKDAYS = ['월', '화', '수', '목', '금', '토', '일']

# 화면 모양 (Streamlit은 key를 준 위젯에 'st-key-이름' 칸을 붙여서 CSS로 고를 수 있다)
#   처음 화면 큰 버튼: 아이콘을 위, 글자를 아래로 쌓는다
#   결과 카드: 숫자를 조금 작게 해서 카드 세 개가 지도 옆에 한 번에 들어오게 한다
#   카드 막대 색: ① 빨강(기본), ② 파랑, ③ 초록
SCREEN_CSS = """
<style>
.st-key-pick_existing button, .st-key-pick_new button { min-height: 190px; border-radius: 14px; }
.st-key-pick_existing button > div > span, .st-key-pick_new button > div > span {
    display: flex; flex-direction: column; align-items: center; gap: 14px;
}
.st-key-pick_existing button p, .st-key-pick_new button p { font-size: 1.3rem; font-weight: 700; }
.st-key-pick_existing [data-testid="stIconMaterial"], .st-key-pick_new [data-testid="stIconMaterial"] {
    font-size: 3.6rem;
}
[data-testid="stMetricValue"] { font-size: 1.45rem; }
[data-testid="stMetricLabel"] p { font-size: 0.8rem; }
.st-key-result_box [data-testid="stVerticalBlock"] { gap: 0.45rem; }
[class*="st-key-card_"] { padding: 0.55rem 0.9rem !important; }
[class*="st-key-card_"] button { min-height: 2rem; padding: 0.1rem 0.6rem; }
.st-key-card_station [data-testid="stProgressBarTrack"] > div { background-color: #2563eb; }
.st-key-card_shop [data-testid="stProgressBarTrack"] > div { background-color: #16a34a; }
</style>
"""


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
    data['shops'] = pd.read_csv('data/processed/shops.csv')              # 음식·소매 가게 위치 (카드 ③)
    data['race_shops'] = pd.read_csv('data/processed/race_shops.csv', dtype={'대회번호': str})
    return data


def period_text(bus_period):
    """버스 실측 기간을 '9/28~11/22' 모양의 글자로 만든다."""
    start = bus_period['시작'].iloc[0]                      # '20260928'
    end = bus_period['끝'].iloc[0]
    return f'{int(start[4:6])}/{int(start[6:])}~{int(end[4:6])}/{int(end[6:])}'


def date_text(date):
    """2026-11-08 → '11월 8일 (일)'"""
    return f'{date.month}월 {date.day}일 ({WEEKDAYS[date.weekday()]})'


def choose_mode():
    """어떤 코스를 진단할지 고른다. 고른 방식을 돌려준다 (아직 안 골랐으면 None)."""
    if 'diag_mode' not in st.session_state:
        st.session_state.diag_mode = None
    if st.session_state.diag_mode is not None:
        return st.session_state.diag_mode

    st.markdown('#### 어떤 코스를 진단할까요?')
    col1, col2 = st.columns(2, gap='large')
    with col1:
        if st.button('기존 대회 코스 진단', key='pick_existing', icon=':material/directions_run:', width='stretch'):
            st.session_state.diag_mode = MODE_EXISTING
            st.rerun()
        st.caption('10~12월 서울 대회 52개 중 하나를 골라, 그 대회 코스가 버스에 준 영향을 봄')
    with col2:
        if st.button('새로운 코스 올리기', key='pick_new', icon=':material/add_location_alt:', width='stretch'):
            st.session_state.diag_mode = MODE_NEW
            st.rerun()
        st.caption('지도에 코스를 직접 찍거나 GPX 파일을 올려, 대회를 열기 전에 영향을 미리 봄')
    return None


def back_row():
    """작업 화면 맨 위 줄: 처음으로 버튼 + 오른쪽 칸 (대회 고르기 등을 넣을 자리)을 돌려준다."""
    col1, col2 = st.columns([1, 7], gap='small', vertical_alignment='bottom')
    if col1.button('처음으로', icon=':material/arrow_back:'):
        st.session_state.diag_mode = None
        st.rerun()
    return col2


# ── 기존 대회 코스 진단 ─────────────────────────────────────────────────
def race_hours(race):
    """불러온 대회의 운영 시간 (시작 시, 끝 시)과 설명 글자. 모르면 7~10시로 두고 그렇게 적는다."""
    if pd.isna(race['운영시작분']):
        return DEFAULT_HOURS, f'운영 시간 정보 없음 ({DEFAULT_HOURS[0]}~{DEFAULT_HOURS[1]}시로 가정)'
    start_hour, end_hour = impact.operating_hours(int(race['운영시작분']), int(race['운영종료분']))
    clock = f"{impact.minutes_to_clock(race['운영시작분'])}~{impact.minutes_to_clock(race['운영종료분'])}"
    if race['운영시간근거'] == '공식 통제 시간':
        return (start_hour, end_hour), f'공식 통제 시간 {clock}'
    return (start_hour, end_hour), f'예상 운영 시간 {clock} (출발 시각과 제한시간으로 추정)'


def race_courses_with_kinds(waypoints, race_id):
    """대회의 종목별 코스와 경유지 구분. {'10km': ([(위도, 경도), ...], ['출발', '경유', ...]), ...}"""
    courses = race_courses(waypoints, race_id)
    result = {}
    for event, course in courses.items():
        rows = waypoints[(waypoints['대회번호'] == race_id) & (waypoints['종목'] == event)].sort_values('순서')
        result[event] = (course, list(rows['구분'].fillna('경유')))
    return result


def remember_course(data, near, date, start_hour, end_hour):
    """'10~12월 대회 비교' 탭에서 지금 진단한 코스를 ★로 보여주려고 session_state에 남긴다."""
    exposure = impact.bus_exposure(near, data['bus_base'], impact.day_type(date), start_hour, end_hour)
    st.session_state.my_course = {'near_ids': list(near['정류소ID']), 'exposure': exposure}


def show_existing(data, measured_ids, near_stop_ids, bus_period):
    races = data['races']
    with back_row():
        race = pick_race(races, data['waypoints'], measured_ids, near_stop_ids)
    left, right = st.columns([1, 1.15], gap='medium')

    if race is None:
        with left:
            st_folium(base_map([], []), height=MAP_HEIGHT, use_container_width=True, key='empty_map',
                      returned_objects=[])
        with right:
            st.info('위에서 대회를 고르면 왼쪽 지도에 코스가 나오고, 여기에 진단 결과가 나옴')
        return

    courses = race_courses_with_kinds(data['waypoints'], race['대회번호'])
    near = near_stops_of(data['stops'], courses)
    date = datetime.date.fromisoformat(race['날짜'])
    (start_hour, end_hour), hours_text = race_hours(race)
    all_points = []
    for course, kinds in courses.values():
        all_points = all_points + course
    # 같은 길 비교는 가장 긴 종목 코스로 (종목끼리 대부분 같은 길이라, 긴 코스가 다른 종목을 거의 덮는다)
    longest = None
    for event in courses:
        if longest is None or impact.course_length_km(courses[event][0]) > impact.course_length_km(courses[longest][0]):
            longest = event

    overlap = shared_info(data, courses[longest][0], longest, race['대회번호'], date)
    same_day, shared_text = same_day_info(data, near, date, race['대회번호'])
    with_course = int((same_day['코스'] == '있음').sum()) if not same_day.empty else 0

    with right:
        with st.container(border=True, key='result_box'):
            st.markdown(f"#### {race['대회명']}")
            on = st.toggle(f'이 날 열리는 다른 대회 코스도 같이 보기 ({with_course}개)', value=False,
                           key=f"others_{race['대회번호']}", disabled=with_course == 0)
            if shared_text:
                st.caption(shared_text)
            show_cards(data, near, courses[longest][0], date, start_hour, end_hour, bus_period,
                       [c for c, kinds in courses.values()])

    others = []
    if on:
        others = other_courses(races, data['waypoints'], date, race['대회번호'])
    with left:
        st_folium(base_map(others, all_points), height=MAP_HEIGHT, use_container_width=True,
                  key='diagnosis_map', returned_objects=[],              # 클릭해도 앱을 다시 실행하지 않음
                  feature_group_to_add=course_layer(courses, near, overlap['sections']))
        # 기존 대회는 코스 길이를 보여주지 않는다 (좌표를 직선으로 이어 공식 거리와 다를 수 있고,
        # 여기서 보려는 것은 길이가 아니라 코스 근처 정류장과 버스 영향이라서). 종목 이름만 적는다
        events = list(courses.keys())
        control = impact.control_label(race['교통통제'], race['운영시간근거'], race['교통통제검수'])
        if control == '공식 통제 시간':
            control = '교통통제 대상'                       # 시간 쪽에 이미 '공식 통제 시간'이라고 적혀 있음
        st.markdown(no_strike(f':material/calendar_today: **{date_text(date)}** &nbsp; '
                              f':material/schedule: **{hours_text}**  \n'
                              f':material/location_on: {race["대회장소"]} &nbsp; :material/traffic: {control}  \n'
                              f':material/route: {", ".join(events)} (버스·지하철·상권은 전체 종목, 겹친 구간은 {longest} 기준)'))
        show_legend(with_others=bool(others), sections=overlap['sections'])

    remember_course(data, near, date, start_hour, end_hour)


# ── 새로운 코스 올리기 ──────────────────────────────────────────────────
def show_new(data, bus_period):
    with back_row():
        col1, col2, col3 = st.columns([1.4, 1, 1.4], vertical_alignment='bottom')
        method = col1.segmented_control('코스 넣는 방법', [METHOD_CLICK, METHOD_GPX], default=METHOD_CLICK,
                                        key='new_method')
        date = col2.date_input('대회 날짜', value=None, key='new_date')
        start_hour, end_hour = col3.slider('예상 운영 시간', 4, 17, DEFAULT_HOURS, format='%d시', key='new_hours')
    left, right = st.columns([1, 1.15], gap='medium')

    with left:
        if method == METHOD_GPX:
            course = upload_gpx()
            overlap = shared_info(data, course, '새 코스', 'new', date)
            courses = {'내 코스': (course, kinds_of(course))}
            near = near_stops_of(data['stops'], courses)
            st_folium(base_map([], course), height=MAP_HEIGHT, use_container_width=True,
                      key='gpx_map', returned_objects=[], feature_group_to_add=course_layer(courses, near, overlap['sections']))
            if len(course) >= 2:
                st.markdown(f':material/route: 코스 길이 **{impact.course_length_km(course)} km**')
            show_legend(with_turn=False, sections=overlap['sections'])
        else:
            overlap = shared_info(data, st.session_state.diagnosed_course, '새 코스', 'new', date)
            show_click_map(data['stops'], overlap['sections'])
            course = st.session_state.diagnosed_course      # 결과는 '진단하기'를 누른 코스로
            courses = {'내 코스': (course, kinds_of(course))}
            near = near_stops_of(data['stops'], courses)

    with right:
        with st.container(border=True, key='result_box'):
            title, info = st.columns([1, 1.6], vertical_alignment='center')
            title.markdown('#### 새 코스 진단')
            if len(course) < 2:
                if method == METHOD_GPX:
                    st.info('왼쪽에서 GPX 파일을 올리면 여기에 진단 결과가 나옴')
                else:
                    st.info('**진단하기** 누르면 결과 출력')
                return
            if date is None:
                st.info('위에서 대회 날짜를 고르면 진단 결과가 나옴')
                return
            same_day, shared_text = same_day_info(data, near, date, 'new')
            # 제목 오른쪽에 작게: 날짜·시간·길이, 같은 날 겹치는 대회
            # (HTML 칸 안이라 '~' 취소선 걱정이 없고, 줄바꿈은 <br>로 한다)
            small = f'{date_text(date)}, {start_hour}~{end_hour}시, {impact.course_length_km(course)}km'
            if shared_text:
                small = small + '<br>' + shared_text.replace(':material/warning: ', '⚠ ')
            info.markdown(f"<div style='text-align:right; font-size:0.8rem; color:#6b7280'>{small}</div>",
                          unsafe_allow_html=True)
            show_cards(data, near, course, date, start_hour, end_hour, bus_period, [course])

    remember_course(data, near, date, start_hour, end_hour)


# ── 탭 전체 ────────────────────────────────────────────────────────────
def show_diagnosis():
    data = load_data()
    start_click_course()
    bus_period = period_text(data['bus_period'])
    # 대회 날 버스 실측이 있는 대회 번호 (불러올 대회 목록에 표시하려고)
    measured = data['race_stops'][data['race_stops']['평소'].notna()]
    measured_ids = set(measured['대회번호'])
    near_stop_ids = set(data['race_stops']['대회번호'])   # 코스 근처(100m)에 정류소가 하나라도 있는 대회

    st.markdown(SCREEN_CSS, unsafe_allow_html=True)
    st.session_state.my_course = None                    # 진단 결과가 나오면 remember_course가 다시 채운다
    mode = choose_mode()
    if mode == MODE_EXISTING:
        show_existing(data, measured_ids, near_stop_ids, bus_period)
    elif mode == MODE_NEW:
        show_new(data, bus_period)
