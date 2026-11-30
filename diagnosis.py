"""코스 진단 탭: 입력 → 계산(impact.py) → 결과 표시.

화면 흐름
  1. 왼쪽: 날짜·시간·참가자·코스 입력
  2. 오른쪽: 지도 (코스, 근처 정류소, 지하철역, 같은 날 다른 대회)
  3. 아래: 결과 카드와 상세 표·그래프
"""
import folium
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

import impact
from course_input import (add_clicked_point, click_buttons, pick_existing_course,
                          start_click_course, upload_gpx)

plt.rcParams['font.family'] = ['Malgun Gothic', 'AppleGothic', 'Noto Sans CJK KR']  # 윈도·맥·리눅스 한글 글꼴
plt.rcParams['axes.unicode_minus'] = False


@st.cache_data
def load_data():
    """전처리에서 만든 CSV를 한 번만 읽는다. (st.cache_data: 다시 실행돼도 다시 읽지 않음)"""
    stops = pd.read_csv('data/stops.csv', dtype={'정류소ID': str})
    bus_base = pd.read_csv('data/bus_base.csv', dtype={'정류소ID': str})
    stop_routes = pd.read_csv('data/stop_routes.csv', dtype={'정류소ID': str})
    stations = pd.read_csv('data/stations.csv')
    races = pd.read_csv('data/races_all.csv', dtype={'번호': str})
    waypoints = pd.read_csv('data/waypoints.csv', dtype={'대회번호': str})
    past = pd.read_csv('data/past_summary.csv', dtype={'번호': str})
    return stops, bus_base, stop_routes, stations, races, waypoints, past


def draw_map(course, near, near_stations, others, uses_road):
    """folium 지도 하나에 코스·정류소·역·다른 대회를 겹쳐 그린다."""
    if course:
        center = course[0]
    else:
        center = (37.5665, 126.9780)                       # 서울시청
    m = folium.Map(location=center, zoom_start=13, tiles='OpenStreetMap')

    if uses_road:
        color = '#dc2626'                                  # 빨강 = 차도
    else:
        color = '#2563eb'                                  # 파랑 = 공원·보행로
    if len(course) >= 2:
        folium.PolyLine(course, color=color, weight=5, tooltip='입력한 코스').add_to(m)
    for lat, lon in course:
        folium.CircleMarker((lat, lon), radius=3, color=color, fill=True).add_to(m)

    for _, row in near.iterrows():                         # 근처 정류소: 주황 원
        folium.CircleMarker((row['위도'], row['경도']), radius=5, color='#d97706', fill=True,
                            fill_opacity=0.8, tooltip=f"정류소 {row['정류소명']} ({row['거리m']:.0f}m)").add_to(m)

    for _, row in near_stations.iterrows():                # 지하철역: 초록 원
        folium.CircleMarker((row['위도'], row['경도']), radius=7, color='#15803d', fill=True,
                            tooltip=f"{row['역명']} ({row['호선']}, 도보 약 {row['도보분']:.0f}분)").add_to(m)

    for _, row in others.iterrows():                       # 같은 날 다른 대회 출발점: 회색
        if pd.notna(row['출발위도']):
            folium.Marker((row['출발위도'], row['출발경도']), tooltip=f"같은 날: {row['대회명']}",
                          icon=folium.Icon(color='gray')).add_to(m)
    return m


def show_hourly_chart(profile, start_hour, end_hour):
    """시간대별 평소 버스 운행을 막대그래프로. 통제 시간대는 빨간색. (11/23 Matplotlib)"""
    hours = [int(name[:2]) for name in profile.index]
    colors = []
    for h in hours:
        if start_hour <= h < end_hour:
            colors.append('#dc2626')
        else:
            colors.append('#9ca3af')
    fig, ax = plt.subplots(figsize=(7, 2.8))
    ax.bar([f'{h}시' for h in hours], profile.values, color=colors)
    ax.set_ylabel('평소 운행 횟수')
    ax.set_title('코스 근처 정류소를 지나는 평소 버스 (빨강 = 통제 시간대)')
    st.pyplot(fig)


def show_diagnosis():
    stops, bus_base, stop_routes, stations, races, waypoints, past = load_data()
    start_click_course()

    st.subheader('코스 진단')
    st.caption('코스와 날짜를 넣으면, 서울에서 실제로 열린 과거 대회와 비교해 버스·지하철·겹치는 대회를 보여줘요')

    left, right = st.columns([1, 2])

    # ── 1. 입력 ─────────────────────────────────────────────
    with left:
        date = st.date_input('대회 날짜', value=pd.Timestamp('2026-12-13').date())
        start_hour, end_hour = st.slider('예상 통제 시간', 4, 15, (7, 10), format='%d시')
        people = st.number_input('예상 참가자 수', min_value=0, max_value=100000, value=3000, step=500)
        uses_road = st.checkbox('차도를 쓰는 코스예요 (교통통제 필요)', value=True)
        method = st.radio('코스 입력 방식', ['기존 대회 코스 불러오기', '지도 클릭으로 그리기', 'GPX 파일 올리기'])

        if method == '기존 대회 코스 불러오기':
            course = pick_existing_course(races, waypoints)
        elif method == '지도 클릭으로 그리기':
            click_buttons()
            course = st.session_state.click_course
        else:
            course = upload_gpx()

        if len(course) >= 2:
            st.metric('코스 길이', f'{impact.course_length_km(course)} km')

    # ── 2. 계산 ─────────────────────────────────────────────
    if len(course) >= 2:
        near = impact.nearby_stops(stops, course)
        near_stations = impact.nearby_stations(stations, course[0][0], course[0][1])
        others = impact.same_day_races(races, date, course[0][0], course[0][1])
    else:
        near = stops.iloc[0:0]                                  # 빈 표
        near_stations = stations.iloc[0:0]
        others = races.iloc[0:0]

    # ── 지도 ────────────────────────────────────────────────
    with right:
        m = draw_map(course, near, near_stations, others, uses_road)
        result = st_folium(m, height=520, use_container_width=True, key='diagnosis_map',
                           returned_objects=['last_clicked'])
        if method == '지도 클릭으로 그리기':
            add_clicked_point(result)
        st.caption('빨강/파랑 선: 입력 코스 · 주황: 코스 100m 안 정류소 · 초록: 출발점 800m 안 지하철역 · 회색: 같은 날 다른 대회')

    if len(course) < 2:
        st.info('코스 점이 2개 이상 있어야 진단할 수 있어요')
        return

    # ── 3. 결과 카드 ────────────────────────────────────────
    kind = impact.day_type(date)
    if kind == '평일':
        st.warning('평일 버스 기준값은 아직 없어서 토요일 기준으로 계산했어요')
        kind = '토요일'
    exposure = impact.bus_exposure(near, bus_base, kind, start_hour, end_hour)
    routes = impact.routes_through(near, stop_routes)
    order = int((past['버스노출'] > exposure).sum()) + 1     # 과거 대회 중 몇 번째로 큰가 (마스크 + 합계)
    top = round(order / len(past) * 100)                   # 상위 몇 %
    districts = impact.district_count(near)
    same_place = impact.same_place_races(races, course[0][0], course[0][1])
    others_today = others                                     # 같은 날 열리는 모든 대회 (출발점 좌표가 없으면 거리 빈칸)

    st.divider()
    st.markdown(f'#### 진단 결과 · {date} ({kind}) · {start_hour}시~{end_hour}시')
    c1, c2, c3, c4 = st.columns(4)
    c1.metric('버스 영향 (평소 운행)', f'{exposure:,}회', f'과거 {len(past)}개 중 {order}번째 (상위 {top}%)',
              delta_color='off')
    c2.metric('코스 근처 노선', f'{len(routes)}개', f'정류소 {len(near)}곳', delta_color='off')
    if near_stations.empty:
        c3.metric('가까운 지하철역', '800m 안 없음')
    else:
        first = near_stations.iloc[0]
        c3.metric('가까운 지하철역', first['역명'], f"도보 약 {first['도보분']:.0f}분", delta_color='off')
    c4.metric('같은 날 다른 대회', f'{len(others_today)}개', f'같은 장소 사용 {len(same_place)}회(10~12월)',
              delta_color='off')

    if not uses_road:
        st.success('공원·한강 코스로 표시했어요. 과거 공원·한강형 대회 22건은 대회 날에도 '
                   '근처 버스 운행이 평소와 같았어요 (근거 탭). 위 버스 숫자는 "근처를 지나는 평소 운행"이라는 참고값이에요.')

    a, b, c = st.columns(3)
    size = impact.size_class(people)
    a.info(f'**규모: {size}** ({people:,}명)' + ('\n\n1,000명 이상 → 2027.4.21부터 안전관리계획 지자체 사전 통보 대상'
                                               if people >= 1000 else ''))
    hours = end_hour - start_hour if uses_road else 0
    b.info(f'**통제 시간: {impact.control_class(hours)}** ({hours}시간, 입력값 기준)')
    if len(districts) >= 2:
        c.warning(f"**광역 교통통제 해당** (2개 구 이상)\n\n{', '.join(districts)}")
    else:
        c.info(f"**지나는 자치구** {', '.join(districts) if districts else '-'}")

    # ── 4. 상세 ─────────────────────────────────────────────
    t1, t2, t3, t4 = st.tabs(['버스', '지하철', '같은 날 대회', '같은 장소 이력'])
    with t1:
        show_hourly_chart(impact.hourly_profile(near, bus_base, kind), start_hour, end_hour)
        st.dataframe(routes, hide_index=True, width='stretch')
        st.caption('평소 운행 = 근처에 대회가 없던 같은 요일(10~11월)의 중앙값. 백분위는 11~12월 대회 33개와 비교')
    with t2:
        st.dataframe(near_stations[['역명', '호선', '거리m', '도보분']].round(0), hide_index=True,
                     width='stretch')
        st.caption('도보분 = 직선거리 × 1.3 ÷ 분당 75m (추정)')
    with t3:
        st.dataframe(others_today[['날짜', '대회명', '대회장소', '출발점거리km']], hide_index=True,
                     width='stretch')
    with t4:
        st.dataframe(same_place[['날짜', '대회명', '대회장소']], hide_index=True, width='stretch')
        st.caption('출발점 500m 안에서 열린 10~12월 대회 (10월은 출발 장소 기준 좌표)')
