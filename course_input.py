"""코스 입력 세 가지: 기존 대회 코스 불러오기 / 지도 클릭 / GPX 파일.

어떤 방식이든 결과는 똑같은 모양의 리스트다:  [(위도, 경도), (위도, 경도), ...]
그래서 뒤의 계산(impact.py)은 입력 방식을 신경 쓰지 않아도 된다.
"""
import re

import pandas as pd
import streamlit as st


# ── ① 기존 대회 코스 불러오기 (11/9 pandas 마스크 필터) ─────────────────────
def course_from_race(waypoints, race_id, distance):
    """waypoints 표에서 대회 하나·종목 하나를 골라 순서대로 정렬한 좌표 리스트."""
    picked = waypoints[(waypoints['대회번호'] == race_id) & (waypoints['종목'] == distance)].copy()
    picked = picked[picked['위도'].notna()]
    picked['순서'] = pd.to_numeric(picked['순서'], errors='coerce')
    picked = picked.sort_values('순서')
    return list(zip(picked['위도'].astype(float), picked['경도'].astype(float)))


def pick_existing_course(races, waypoints):
    """화면: 대회와 종목을 고르면 그 코스를 돌려준다."""
    has_course = set(waypoints.loc[waypoints['위도'].notna(), '대회번호'])
    choices = races[races['번호'].isin(has_course)]
    labels = [f"{row['날짜']} {row['대회명']}" for _, row in choices.iterrows()]
    label = st.selectbox('불러올 대회', labels)
    race_id = choices.iloc[labels.index(label)]['번호']

    distances = waypoints.loc[(waypoints['대회번호'] == race_id) & waypoints['위도'].notna(), '종목']
    distances = sorted(set(distances.dropna()))                # 집합으로 중복 제거
    distance = st.selectbox('종목', distances)
    return course_from_race(waypoints, race_id, distance)


# ── ② 지도 클릭 (9/23 리스트 append·pop + Streamlit session_state) ──────────
def start_click_course():
    """클릭으로 찍은 점을 보관할 빈 리스트를 처음 한 번만 만든다.

    Streamlit은 버튼을 누르거나 지도를 클릭할 때마다 파일 전체를 위에서부터 다시 실행한다.
    보통 변수는 그때마다 새로 만들어져 사라지므로, 남겨야 할 값은 st.session_state에 넣는다.
    """
    if 'click_course' not in st.session_state:
        st.session_state.click_course = []


def add_clicked_point(map_result):
    """st_folium이 돌려준 결과에서 마지막 클릭 위치를 꺼내 코스에 추가한다."""
    if not map_result:
        return
    click = map_result.get('last_clicked')
    if not click:
        return
    point = (round(click['lat'], 6), round(click['lng'], 6))
    course = st.session_state.click_course
    if len(course) == 0 or course[-1] != point:      # 같은 클릭이 두 번 들어오는 것 막기
        course.append(point)
        st.rerun()                                   # 점이 추가된 지도를 다시 그리기


def click_buttons():
    """되돌리기·처음부터 버튼."""
    col1, col2 = st.columns(2)
    if col1.button('마지막 점 지우기') and st.session_state.click_course:
        st.session_state.click_course.pop()
        st.rerun()
    if col2.button('처음부터 다시'):
        st.session_state.click_course = []
        st.rerun()
    st.caption(f'찍은 점 {len(st.session_state.click_course)}개 · 오른쪽 지도에서 코스 순서대로 클릭하세요')


# ── ③ GPX 파일 (10/7 파일 + 11/2 텍스트 처리 split, re.findall) ───────────────
def read_gpx(text):
    """GPX 글자에서 <trkpt lat=".." lon=".."> 마다 위도·경도를 뽑는다."""
    points = []
    for piece in text.split('<trkpt')[1:]:                 # 점 하나씩 잘라서
        lat = re.findall(r'lat="([-\d.]+)"', piece)        # lat, lon 순서가 바뀌어도 되게 따로 찾기
        lon = re.findall(r'lon="([-\d.]+)"', piece)
        if lat and lon:
            points.append((float(lat[0]), float(lon[0])))
    return points


def upload_gpx():
    """화면: GPX 파일을 올리면 좌표 리스트를 돌려준다."""
    file = st.file_uploader('GPX 파일', type=['gpx'])
    if file is None:
        return []
    text = file.read().decode('utf-8', errors='ignore')
    points = read_gpx(text)
    if not points:
        st.warning('GPX에서 trkpt 좌표를 찾지 못했어요')
    return points
