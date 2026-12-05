# 실행: streamlit run app.py
#
# 화면의 어느 부분이 어느 파일에 있나
#   [대회 둘러보기 탭]
#     대회 목록·검색·대회 정보      src/race_list.py
#     코스 지도                     src/course_map.py
#     교통통제 정보                 src/traffic.py
#   [코스 진단 탭]
#     화면 배치·흐름                src/diagnosis.py
#     지도 (지도에 직접 찍기 포함)  src/diagnosis_map.py
#     카드 ①②③과 자세히 팝업      src/cards.py
#     코스 넣기(불러오기·찍기·GPX)  src/course_input.py
#   [10~12월 대회 비교 탭]
#     해석, 산점도(★ 내 코스), 표   src/season.py
#     계산 함수 (화면 코드 없음)    src/impact.py
#   [앱이 읽는 CSV 만들기]          preprocess/make_data.py
import pandas as pd
import streamlit as st

from src.race_list import show_race_list, show_race_detail   # 예린
from src.course_map import show_course_map # 건우
from src.traffic import show_traffic       # 하진
from src.diagnosis import show_diagnosis, load_data   # 코스 진단
from src.season import show_season         # 10~12월 대회 비교

st.set_page_config(page_title='코스체크', layout='wide')

# Streamlit은 제목·소제목에 마우스를 올리면 링크 아이콘을 보여준다. 쓰지 않으므로 화면 전체에서 숨긴다.
st.markdown("<style>[data-testid='stHeaderActionElements'] {display: none;}</style>", unsafe_allow_html=True)

# 데이터 불러오기 (대회번호는 글자로 읽어야 앞자리가 안 깨짐)
races = pd.read_csv('data/processed/races.csv', dtype={'대회번호': str})
waypoints = pd.read_csv('data/processed/마라톤_10-12월_최종_경유지.csv', dtype={'대회번호': str})

# 1. 서비스 이름과 한 줄 설명 (가운데)
st.markdown("<div style='text-align:center; font-size:2.8rem; font-weight:700; padding-top:0.5rem'>코스체크</div>"
            "<div style='text-align:center; color:#6b7280; padding-bottom:1rem'>마라톤 코스 진단 & 교통 정보</div>",
            unsafe_allow_html=True)

# 2. 탭 3개: 처음 들어오면 맨 앞 탭(대회 둘러보기)이 보인다
tab_browse, tab_diagnosis, tab_compare = st.tabs(['대회 둘러보기', '코스 진단', '10~12월 대회 비교'])

with tab_browse:
    # 1행: 왼쪽 대회 목록 / 오른쪽 코스 지도
    left, right = st.columns([1, 1])

    with left:
        race = show_race_list(races)  # 클릭한 대회 한 줄 (없으면 None)

    with right:
        show_course_map(race, waypoints)

    # 2행: 고른 대회의 세부 정보 (마라톤 온라인 수집 정보), 가로로 길게
    if race is not None:
        show_race_detail(race)

    # 3행: 교통통제 정보 (TOPIS)
    show_traffic(race)

with tab_diagnosis:
    show_diagnosis()

with tab_compare:
    # 코스 진단 탭에서 진단한 코스가 있으면 ★로 표시 (탭은 위에서부터 차례로 그려져서, 진단 결과가 먼저 저장된다)
    data = load_data()
    mine = st.session_state.get('my_course')
    if mine:
        near = data['stops'][data['stops']['정류소ID'].isin(set(mine['near_ids']))]
        show_season(data, near, mine['exposure'])
    else:
        show_season(data)
