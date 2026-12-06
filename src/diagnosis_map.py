# 코스 진단 탭의 지도
# 바탕 지도와 내 코스 층을 따로 그려서, 점을 찍어도 보던 위치·확대가 유지된다
import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from src import impact
from src.course_input import add_clicked_point, click_buttons

SEOUL = (37.5665, 126.9780)  # 서울시청: 아무 코스도 없을 때 지도 가운데
MAP_HEIGHT = 430             # 지도 높이: 지도 아래 정보까지 노트북 한 화면에 들어오게
# 코스 선·점 모양: '대회 둘러보기' 탭 지도(course_map.py)와 같게
LINE_COLOR = '#2563eb'       # 코스 선: 파랑
SHARED_COLOR = '#172554'
LINE_WEIGHT = 4
START_COLOR = '#16803d'      # 출발: 초록
TURN_COLOR = '#dc2626'       # 반환: 빨강
FINISH_COLOR = '#9333ea'     # 도착: 보라
PASS_COLOR = '#64748b'       # 경유: 회색
STOP_COLOR = '#d97706'       # 코스 근처 버스 정류소: 주황
# 그날 다른 대회 코스에 차례로 쓰는 색 (내 코스 파랑과 겹치지 않는 색)
OTHER_COLORS = ['#e6007e', '#008a00', '#ff6a00', '#8e00c9', '#00a3a3', '#7a4a00', '#6b7a00', '#005f73']


def point_style(kind):
    """경유지 구분(출발·반환·도착·경유) → (색, 크기). 대회 둘러보기 지도와 같은 규칙"""
    if '출발' in kind:
        return START_COLOR, 9
    if '도착' in kind:
        return FINISH_COLOR, 6
    if '반환' in kind:
        return TURN_COLOR, 7
    return PASS_COLOR, 3


def kinds_of(course):
    """구분 정보가 없는 코스(지도에 찍은 코스·GPX): 첫 점 출발, 마지막 점 도착, 나머지 경유"""
    kinds = []
    for i in range(len(course)):
        if i == 0:
            kinds.append('출발')
        elif i == len(course) - 1:
            kinds.append('도착')
        else:
            kinds.append('경유')
    return kinds


def other_courses(races, waypoints, date, skip_id):
    """그날 열리는 다른 대회의 코스를 종목별로 모은다. 색을 차례로 붙인다"""
    today = races[(races['날짜'] == str(date)) & (races['대회번호'] != skip_id)]
    result = []
    for _, race in today.iterrows():
        mine = waypoints[waypoints['대회번호'] == race['대회번호']]
        for event in mine['종목'].drop_duplicates():
            points = mine[mine['종목'] == event].sort_values('순서')
            color = OTHER_COLORS[len(result) % len(OTHER_COLORS)]
            result.append({'이름': f"{race['대회명']} ({event})", '색': color,
                           '코스': list(zip(points['위도'], points['경도']))})
    return result


def fit_to(m, points):
    """점들이 모두 한 화면에 들어오도록 지도 범위를 맞춘다"""
    if len(points) < 2:
        return
    lats = []
    lons = []
    for lat, lon in points:
        lats.append(lat)
        lons.append(lon)
    m.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]], padding=(20, 20))


def base_map(others, fit_points):
    """바탕 지도 + 그날 다른 대회 코스(점선)"""
    center = SEOUL
    if fit_points:
        center = fit_points[0]
    m = folium.Map(location=center, zoom_start=13, tiles='OpenStreetMap', control_scale=True)
    for other in others:                                   # 다른 대회: 색 점선이라 내 코스(파랑 실선)와 구별됨
        folium.PolyLine(other['코스'], color=other['색'], weight=4, opacity=0.9, dash_array='8 6',
                        tooltip=other['이름']).add_to(m)
    points = list(fit_points)
    for other in others:
        points = points + other['코스']
    fit_to(m, points)
    return m


def course_layer(courses, near, sections=()):
    """내 코스와 코스 근처 정류소를 '겹쳐 그리는 층' 하나에 담는다"""
    layer = folium.FeatureGroup(name='내 코스')
    for _, row in near.iterrows():                         # 정류소를 먼저 그려야 코스 선 아래에 깔린다
        folium.CircleMarker((row['위도'], row['경도']), radius=4, color=STOP_COLOR, weight=1, fill=True,
                            fill_opacity=0.7, tooltip=f"정류소 {row['정류소명']} ({row['거리m']:.0f}m)").add_to(layer)
    for name, (course, kinds) in courses.items():
        if len(course) >= 2:
            folium.PolyLine(course, color=LINE_COLOR, weight=LINE_WEIGHT, opacity=1,
                            tooltip=f'{name} {impact.course_length_km(course)}km').add_to(layer)
    for section in sections:
        folium.PolyLine(section, color=SHARED_COLOR, weight=7, opacity=1,
                        tooltip='교통통제 대회와 겹친 구간', interactive=False).add_to(layer)
    for course, kinds in courses.values():
        for point, kind in zip(course, kinds):
            color, radius = point_style(kind)
            folium.CircleMarker(point, radius=radius, color='white', weight=1, fill=True, fill_color=color,
                                fill_opacity=1, tooltip=kind).add_to(layer)
    return layer


def show_legend(with_turn=True, with_others=False, sections=()):
    """지도 아래 범례: 왼쪽에 실제 모양(선·점), 오른쪽에 뜻. 한 줄에 하나씩"""
    def line(color, dashed=False):
        style = 'dashed' if dashed else 'solid'
        return f"<span style='display:inline-block; width:26px; border-top:4px {style} {color}; margin-right:8px; vertical-align:middle'></span>"

    def dot(color):
        return f"<span style='display:inline-block; width:11px; height:11px; border-radius:50%; background:{color}; margin:0 8px 0 7px; vertical-align:middle'></span>"

    rows = [line(LINE_COLOR) + '내 코스']
    if sections:
        rows.append(line(SHARED_COLOR) + '교통통제 대회와 겹친 구간')
    if with_turn:                                          # 기존 대회 코스: 출발·반환·도착
        rows.append(dot(START_COLOR) + '출발 ' + dot(TURN_COLOR) + '반환 ' + dot(FINISH_COLOR) + '도착')
    else:                                                  # 새 코스: 첫 점 출발, 마지막 점 도착
        rows.append(dot(START_COLOR) + '출발 ' + dot(FINISH_COLOR) + '도착')
    rows.append(dot(STOP_COLOR) + f'코스 옆 {impact.BUFFER_M}m 안 버스 정류장')
    if with_others:
        rows.append(line(OTHER_COLORS[0], dashed=True) + '그날 다른 대회 코스')
    st.markdown("<div style='font-size:0.85rem; color:#4b5563; line-height:1.9'>" + '<br>'.join(rows) + '</div>',
                unsafe_allow_html=True)


def near_stops_of(stops, courses):
    """여러 코스 중 하나라도 100m 안에 있는 정류소 (정류소마다 가장 가까운 거리)"""
    parts = []
    for course, kinds in courses.values():
        if len(course) >= 2:
            parts.append(impact.nearby_stops(stops, course))
    if not parts:
        return stops.iloc[0:0].assign(거리m=[])
    near = pd.concat(parts).sort_values('거리m')
    return near.drop_duplicates('정류소ID')


@st.fragment
def show_click_map(stops, sections):
    """지도에 직접 찍기 (이 함수 안쪽만 다시 실행되는 @st.fragment)"""
    course = st.session_state.click_course
    courses = {'내 코스': (course, kinds_of(course))}
    near = near_stops_of(stops, courses)
    # 바탕 지도는 범위를 내 코스에 맞추지 않는다 → 점을 찍어도 보던 위치·확대가 그대로
    result = st_folium(base_map([], []), height=MAP_HEIGHT, use_container_width=True,
                       key='click_map', returned_objects=['last_clicked'],
                       feature_group_to_add=course_layer(courses, near, sections))
    changed = add_clicked_point(result)

    # 지도 바로 아래: 지금 코스 길이 (점을 찍자마자 보인다) + 버튼 세 개
    col1, col2 = st.columns([1, 3], vertical_alignment='center')
    col1.metric('지금 코스', f'{impact.course_length_km(course)} km' if len(course) >= 2 else '-')
    with col2:
        undo, reset, diagnose = click_buttons()
    if undo and course:
        course.pop()
        changed = True
    if reset:
        st.session_state.click_course = []
        st.session_state.diagnosed_course = []
        st.rerun()                                         # 오른쪽 결과도 지우려고 앱 전체 다시 실행
    if diagnose:
        st.session_state.diagnosed_course = list(st.session_state.click_course)
        st.rerun()                                         # 앱 전체 다시 실행 → 결과 계산
    if changed:
        if st.session_state.diagnosed_course:              # 이미 진단했으면 결과도 지금 코스로 바꾼다
            st.session_state.diagnosed_course = list(st.session_state.click_course)
            st.rerun()
        st.rerun(scope='fragment')                         # 진단 전이면 지도 부분만 다시 그리기
    if len(course) == 0:
        st.caption('지도를 클릭해 출발점부터 찍어 주세요')
    show_legend(with_turn=False, sections=sections)
