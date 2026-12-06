# 10~12월 대회 비교 탭: 카드 ①②와 같은 계산을 10~12월 대회 전체에 적용, 진단한 코스는 ★
import datetime

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from src import impact

# 한글 글꼴: 윈도(맑은 고딕) → 맥(애플고딕) → 리눅스(나눔·노토) 순서로 있는 것을 쓴다
plt.rcParams['font.family'] = ['Malgun Gothic', 'AppleGothic', 'NanumGothic', 'Noto Sans CJK KR']
plt.rcParams['axes.unicode_minus'] = False

# 교통통제 검수 결과별 이름과 점 색 ('찾지 못함'은 '통제 없음'이 아니라서 따로 둔다)
KIND_NAMES = {'O': '교통통제 대회', 'X': '통제 없는 대회', '찾지 못함': '통제 정보 찾지 못함'}
KIND_COLORS = {'O': '#d00000', 'X': '#0047ff', '찾지 못함': '#6b7280'}
NAME_LENGTH = 9                                      # 그래프 점 옆에 적는 대회명 글자 수
# 이름을 다 적으면 겹쳐서 읽을 수 없다. 버스 규모 4단계(상위 25%) 대회만 이름을 적고, 위·아래로 번갈아 놓는다
LABEL_OFFSETS = [(6, 8), (6, -14)]


def usual_for_chart(data, table):
    """그래프 가로축에 쓸 대회별 평소 정차 횟수. 버스 실측이 없는 대회도 평소 값은 계산할 수 있어서 채운다.
    운영 시간을 모르는 대회는 계산할 수 없으므로 비워 둔다"""
    races = data['races']
    race_stops = data['race_stops']
    values = []
    for race_id, value in zip(table['대회번호'], table['평소']):
        race = races[races['대회번호'] == race_id].iloc[0]
        if pd.isna(value) and not pd.isna(race['운영시작분']):
            near = race_stops[race_stops['대회번호'] == race_id]
            start_hour, end_hour = impact.operating_hours(int(race['운영시작분']), int(race['운영종료분']))
            kind = impact.day_type(datetime.date.fromisoformat(race['날짜']))
            value = impact.bus_exposure(near, data['bus_base'], kind, start_hour, end_hour)
        values.append(value)
    return values


def draw_chart(shown, edges, seoul_share, exposure, near):
    """대회마다 점 하나: 가로 = 평소 버스 정차 횟수, 세로 = 지하철역 근처 정류장 비율. 내 코스는 ★"""
    fig, ax = plt.subplots(figsize=(9, 4.6))
    for kind in KIND_NAMES:
        part = shown[shown['교통통제검수'] == kind]
        ax.scatter(part['평소'], part['역근처비율'], color=KIND_COLORS[kind], label=KIND_NAMES[kind], s=70)
    big = shown[shown['평소'] >= edges[-1]].sort_values('평소')       # 4단계 대회만 이름 표시
    for i, (_, row) in enumerate(big.iterrows()):
        ax.annotate(row['대회명'][:NAME_LENGTH], (row['평소'], row['역근처비율']), fontsize=8,
                    xytext=LABEL_OFFSETS[i % len(LABEL_OFFSETS)], textcoords='offset points')
    if impact.enough_stops(len(near)) and exposure > 0:
        count, share = impact.station_share(near)
        ax.scatter([exposure], [share], color='black', marker='*', s=500, label='내 코스')
    for edge in edges:                                   # 버스 단계 경계 (사분위수)
        ax.axvline(edge, color='gray', linestyle=':')
    ax.axhline(seoul_share, color='gray', linestyle='--')  # 서울 전체 정류장의 비율
    ax.set_xscale('log')                                 # 대회마다 수십 회~수만 회라 로그 눈금
    ax.set_xlabel('평소 버스 정차 횟수 (회, 로그 눈금)')
    ax.set_ylabel(f'지하철역 {impact.STATION_WALK_M}m 안 정류장 (%)')
    ax.set_ylim(-5, 105)
    ax.legend(fontsize=9, loc='upper left', markerscale=0.6)
    fig.tight_layout()
    return fig


def drop_text(usual, today):
    """표의 '대회 날 감소' 칸에 넣을 글자"""
    if pd.isna(usual):
        return '실측 없음'
    if not impact.enough_sample(usual):
        return '기록 적음'
    return f'{impact.drop_percent(usual, today)}%'


def show_table(table):
    """대회별 값을 표로 보여준다"""
    view = pd.DataFrame({'날짜': table['날짜'], '대회명': table['대회명'], '교통통제': table['교통통제검수'],
                         '근처 정류장': table['정류소'], '역 근처 정류장': table['역근처'],
                         '평소 버스': table['평소'], '대회 날 버스': table['대회날']})
    drops = []
    for usual, today in zip(table['평소'], table['대회날']):
        drops.append(drop_text(usual, today))
    view['대회 날 감소'] = drops
    st.dataframe(view, hide_index=True, width='stretch')


def show_season(data, near=None, exposure=0):
    """탭 전체. near: 코스 진단 탭에서 진단한 코스 근처 정류장 (없으면 None), exposure: 그 코스의 평소 버스 정차 횟수"""
    diagnosed = near is not None
    if near is None:
        near = data['stops'].iloc[0:0]
    table = impact.season_table(data['race_stops'], data['stops'], data['races'])
    edges = impact.band_edges(impact.race_results(data['race_stops']))
    seoul_count, seoul_share = impact.station_share(data['stops'])
    # 그래프에는 정류장이 충분한 대회만 찍는다 (적으면 비율이 0%·100%로 쏠린다)
    chart = table[table['정류소'] >= impact.MIN_STOPS].copy()
    chart['평소'] = usual_for_chart(data, chart)
    shown = chart[chart['평소'] > 0]

    with st.container(border=True):
        st.markdown('#### 10~12월 대회와 비교')
        side1, middle, side2 = st.columns([1, 4, 1])      # 그래프를 가운데에 둔다
        with middle:
            st.pyplot(draw_chart(shown, edges, seoul_share, exposure, near))
            st.caption(f'정류장 {impact.MIN_STOPS}곳 이상인 대회 {len(shown)}개. '
                       f'가로 점선: 서울 평균 {seoul_share}% · 세로 점선: 버스 단계 경계')
            # 진단한 코스가 그래프 조건에 못 미치면 ★이 없는 이유를 적는다
            if diagnosed and not impact.enough_stops(len(near)):
                st.caption(f'진단한 코스는 정류장 {impact.MIN_STOPS}곳 미만이라 ★ 없음')
            elif diagnosed and exposure == 0:
                st.caption('진단한 코스는 평소 버스 기록이 없어 ★ 없음')
        with st.expander('대회별 표'):
            show_table(table)
