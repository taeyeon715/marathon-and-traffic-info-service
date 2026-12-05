"""코스 입력 세 가지: 기존 대회 불러오기 / 지도 클릭 / GPX 파일.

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


def race_label(race, measured_ids, near_stop_ids):
    """불러올 대회 목록에 쓸 이름. 버스 비교가 안 되는 대회는 이유를 뒤에 붙인다."""
    label = f"{race['날짜']} {race['대회명']}"
    if race['대회번호'] not in near_stop_ids:
        return label + '  [근처 정류소 없음]'
    if race['대회번호'] not in measured_ids and race['운영시간근거'] == '추정 불가':
        return label + '  [제한시간 정보 없음]'   # 버스 기록은 있어도 비교할 시간대를 못 정함
    if race['대회번호'] not in measured_ids:
        return label + '  [버스 기록 X]'
    return label


def pick_race(races, waypoints, measured_ids, near_stop_ids):
    """화면: 대회를 고르면 그 대회 한 줄을 돌려준다. 아직 안 골랐으면 None.

    종목은 고르지 않는다. 진단은 그 대회의 모든 종목 코스를 합쳐서 한다
    (지난 대회 분석과 같은 방식이라, 불러온 대회의 결과가 지난 대회 표의 값과 똑같이 나온다).
    measured_ids: 대회 날 버스 실측이 있는 대회 번호 집합
    near_stop_ids: 코스 근처에 정류소가 하나라도 있는 대회 번호 집합
    """
    # 코스 좌표가 있는 대회만 목록에 넣는다 (취소·코스 미제공·코스 미수집 대회는 빠진다)
    choices = races[races['대회번호'].isin(set(waypoints['대회번호']))]
    labels = []
    for _, race in choices.iterrows():
        labels.append(race_label(race, measured_ids, near_stop_ids))
    # index=None: 처음에는 아무 대회도 골라져 있지 않게 한다
    # 이름표는 숨기고 안내 글자만 칸 안에 보여준다 ('처음으로' 버튼 바로 옆에 붙어 보이게)
    label = st.selectbox('불러올 대회', labels, index=None, placeholder='불러올 대회를 골라 주세요', key='race_pick',
                         label_visibility='collapsed')
    if label is None:
        return None
    return choices.iloc[labels.index(label)]


def race_courses(waypoints, race_id):
    """대회 하나의 종목별 코스. {'10km': [(위도, 경도), ...], '하프': [...]}"""
    mine = waypoints[waypoints['대회번호'] == race_id]
    courses = {}
    for event in mine['종목'].drop_duplicates():
        courses[event] = course_from_race(waypoints, race_id, event)
    return courses


# ── ② 지도 클릭 (9/23 리스트 append·pop + Streamlit session_state) ──────────
def start_click_course():
    """클릭으로 찍은 점을 보관할 값들을 처음 한 번만 만든다.

    Streamlit은 버튼을 누르거나 지도를 클릭할 때마다 파일을 위에서부터 다시 실행한다.
    보통 변수는 그때마다 새로 만들어져 사라지므로, 남겨야 할 값은 st.session_state에 넣는다.
      click_course     지금까지 찍은 점 리스트
      diagnosed_course '진단하기'를 누른 순간의 코스 (결과 카드는 이 코스로 계산)
      last_click       마지막으로 처리한 클릭 (같은 클릭을 두 번 넣지 않으려고)
    """
    if 'click_course' not in st.session_state:
        st.session_state.click_course = []
    if 'diagnosed_course' not in st.session_state:
        st.session_state.diagnosed_course = []
    if 'last_click' not in st.session_state:
        st.session_state.last_click = None


def add_clicked_point(map_result):
    """st_folium이 돌려준 마지막 클릭 위치를 코스에 추가한다. 새 점을 넣었으면 True.

    지도는 '마지막 클릭'을 계속 기억해서 다시 실행될 때마다 같은 값을 돌려준다.
    그래서 직전에 처리한 클릭과 같으면 넣지 않는다.
    (이렇게 해야 '마지막 점 지우기'를 누른 뒤 지운 점이 다시 들어오지 않는다)
    """
    if not map_result:
        return False
    click = map_result.get('last_clicked')
    if not click:
        return False
    point = (round(click['lat'], 6), round(click['lng'], 6))
    if point == st.session_state.last_click:
        return False
    st.session_state.last_click = point
    st.session_state.click_course.append(point)
    return True


def click_buttons():
    """점 지우기·다시 찍기·진단하기 버튼 3개. 무엇을 눌렀는지 (지우기, 처음부터, 진단) 세 값으로 돌려준다.

    점을 지우거나 비우는 일은 지도를 그리는 쪽(diagnosis.show_click_map)이 한다.
    """
    col1, col2, col3 = st.columns([1, 1, 1.3])
    undo = col1.button('점 지우기', icon=':material/undo:', width='stretch')
    reset = col2.button('다시 찍기', icon=':material/restart_alt:', width='stretch')
    ready = len(st.session_state.click_course) >= 2
    diagnose = col3.button('진단하기', type='primary', width='stretch', disabled=not ready)
    return undo, reset, diagnose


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
