# 실행: streamlit run app.py
import pandas as pd
import streamlit as st

from src.race_list import show_race_list   # 예린
from src.course_map import show_course_map # 건우
from src.traffic import show_traffic       # 하진
from src.diagnosis import show_diagnosis   # 코스 진단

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

# 2. 탭 2개: 처음 들어오면 맨 앞 탭(대회 둘러보기)이 보인다
tab_browse, tab_diagnosis = st.tabs(['대회 둘러보기', '코스 진단'])

with tab_browse:
    # 왼쪽(목록 + 지도) / 오른쪽(교통통제)
    left, right = st.columns([2, 1])

    with left:
        race = show_race_list(races)  # 클릭한 대회 한 줄 (없으면 None)
        show_course_map(race, waypoints)

    with right:
        show_traffic(race)

    # 하단 질문 영역: 내용은 나중에 채운다 (src/faq.py의 함수는 그대로 두고 여기서 부르지 않는다)
    st.divider()
    st.header('마라톤 데이터 분석 질문')
    st.markdown('---')

with tab_diagnosis:
    show_diagnosis()
