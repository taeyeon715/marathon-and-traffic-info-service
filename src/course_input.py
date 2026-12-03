"""코스 입력 세 가지: 기존 대회 코스 불러오기 / 지도 클릭 / GPX 파일.

어떤 방식이든 결과는 똑같은 모양의 리스트다:  [(위도, 경도), (위도, 경도), ...]
그래서 뒤의 계산(impact.py)은 입력 방식을 신경 쓰지 않아도 된다.
"""
import re

import streamlit as st


# ── ① 기존 대회 코스 불러오기 ───────────────────────────────────────────
def course_from_race(waypoints, race_id, distance):
    """경유지 표에서 대회 하나·종목 하나를 골라 순서대로 정렬한 좌표 리스트."""
    picked = waypoints[(waypoints['대회번호'] == race_id) & (waypoints['종목'] == distance)]
    picked = picked.sort_values('순서')
    return list(zip(picked['위도'], picked['경도']))


def pick_existing_course(races, waypoints, measured_ids, near_stop_ids):
    """화면: 대회와 종목을 고르면 (코스, 고른 대회 한 줄)을 돌려준다. 아직 안 골랐으면 ([], None).

    measured_ids: 대회 날 버스 실측이 있는 대회 번호 집합. 실측이 없는 대회만 이름 끝에 표시를 붙인다.
    near_stop_ids: 코스 근처에 정류소가 하나라도 있는 대회 번호 집합. 없으면 '근처 정류소 없음'으로 표시한다.
    """
    # 코스 좌표가 있는 대회만 목록에 넣는다 (취소·코스 미제공·코스 미수집 대회는 빠진다)
    choices = races[races['대회번호'].isin(set(waypoints['대회번호']))]
    labels = []
    for _, race in choices.iterrows():
        label = f"{race['날짜']} {race['대회명']}"
        if race['대회번호'] not in near_stop_ids:
            label = label + '  [근처 정류소 없음]'
        elif race['대회번호'] not in measured_ids and race['운영시간근거'] == '추정 불가':
            label = label + '  [제한시간 정보 없음]'   # 버스 기록은 있어도 비교할 시간대를 못 정함
        elif race['대회번호'] not in measured_ids:
            label = label + '  [버스 기록 X]'
        labels.append(label)
    # index=None: 처음에는 아무 대회도 골라져 있지 않게 한다
    label = st.selectbox('불러올 대회', labels, index=None, placeholder='대회 선택')
    if label is None:
        return [], None
    race = choices.iloc[labels.index(label)]

    mine = waypoints[waypoints['대회번호'] == race['대회번호']]
    distance = st.selectbox('종목', mine['종목'].drop_duplicates().tolist())
    return course_from_race(waypoints, race['대회번호'], distance), race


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
    st.caption(f'찍은 점 {len(st.session_state.click_course)}개 · 오른쪽 지도에서 코스 순서대로 클릭')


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
        st.warning('GPX에서 trkpt 좌표를 찾지 못함')
    return points
