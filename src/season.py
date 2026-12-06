"""'10~12월 대회 비교' 탭.

코스 진단 카드 ①②와 같은 계산을 수집한 대회 전체에 적용하고,
코스 진단 탭에서 진단한 코스가 있으면 그 위치를 ★로 함께 보여준다.
계산은 impact.py에 있고 이 파일은 화면만 그린다.

이 파일에서 찾기
  show_findings   한 줄 해석 세 개
  draw_chart      산점도 (가로: 평소 버스 정차 횟수, 세로: 지하철역 근처 정류소 비율, ★ 내 코스)
  show_table      대회별 표
  show_season     탭 전체 (app.py가 부르는 함수)
"""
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


def kind_share(data, table, kind):
    """검수 결과가 kind인 대회들의 코스 근처 정류소(중복 없이) 수와 그중 역 근처 비율(%)."""
    race_ids = set(table.loc[table['교통통제검수'] == kind, '대회번호'])
    race_stops = data['race_stops']
    stop_ids = set(race_stops.loc[race_stops['대회번호'].isin(race_ids), '정류소ID'])
    stops = data['stops'][data['stops']['정류소ID'].isin(stop_ids)]
    count, share = impact.station_share(stops)
    return len(stops), share


def show_findings(data, table, seoul_share):
    """전체 결과를 세 줄로 해석한다. 숫자는 모두 표에서 계산한다."""
    results = impact.race_results(data['race_stops'])       # 버스 실측이 있는 대회
    dropped = results[results['비율'] <= impact.DROP_RATIO]
    controlled_ids = set(table.loc[table['교통통제검수'] == 'O', '대회번호'])
    dropped_controlled = int(dropped['대회번호'].isin(controlled_ids).sum())
    st.markdown(f'- 버스 실측 대회 {len(results)}개 중 **{len(dropped)}개**가 대회 날 버스 10% 이상 감소, '
                f'그중 교통통제 대회 {dropped_controlled}개')

    o_stops, o_share = kind_share(data, table, 'O')
    x_stops, x_share = kind_share(data, table, 'X')
    # '**86%**가'처럼 % 뒤에 바로 글자가 오면 굵은 글씨가 깨져서, 숫자를 문장 끝에 둔다
    st.markdown(f'- 교통통제 대회 코스 근처 정류소 {o_stops}곳 중 지하철역 {impact.STATION_WALK_M}m 안: '
                f'**{o_share}%** (통제 없는 대회 {x_stops}곳 중 {x_share}%, 서울 전체 {seoul_share}%)')

    # 정류소가 충분한 대회 중 대신 탈 지하철이 서울 평균보다 적은 대회
    enough = table[table['정류소'] >= impact.MIN_STOPS]
    weak = enough[enough['역근처비율'] < seoul_share]
    names = ', '.join(weak['대회명'])
    if names == '':
        names = '없음'
    st.markdown(f'- 정류소 {impact.MIN_STOPS}곳 이상 대회 {len(enough)}개 중 역 근처 정류소가 서울 평균보다 적은 대회 '
                f'{len(weak)}개: **{names}**')


def draw_chart(table, edges, seoul_share, exposure, near):
    """대회마다 점 하나: 가로 = 평소 버스 정차 횟수, 세로 = 지하철역 근처 정류소 비율. 내 코스는 ★."""
    shown = table[(table['평소'] > 0) & (table['정류소'] >= impact.MIN_STOPS)]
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
    ax.axhline(seoul_share, color='gray', linestyle='--')  # 서울 전체 정류소의 비율
    ax.set_xscale('log')                                 # 대회마다 수십 회~수만 회라 로그 눈금
    ax.set_xlabel('평소 버스 정차 횟수 (회, 로그 눈금)')
    ax.set_ylabel(f'지하철역 {impact.STATION_WALK_M}m 안 정류소 (%)')
    ax.set_ylim(-5, 105)
    ax.legend(fontsize=9, loc='upper left', markerscale=0.6)
    fig.tight_layout()
    return fig


def drop_text(usual, today):
    """표의 '대회 날 감소' 칸에 넣을 글자."""
    if pd.isna(usual):
        return '실측 없음'
    if not impact.enough_sample(usual):
        return '기록 적음'
    return f'{impact.drop_percent(usual, today)}%'


def show_table(table):
    """대회별 값을 표로 보여준다."""
    view = pd.DataFrame({'날짜': table['날짜'], '대회명': table['대회명'], '교통통제': table['교통통제검수'],
                         '근처 정류소': table['정류소'], '역 근처 정류소': table['역근처'],
                         '평소 버스': table['평소'], '대회 날 버스': table['대회날']})
    drops = []
    for usual, today in zip(table['평소'], table['대회날']):
        drops.append(drop_text(usual, today))
    view['대회 날 감소'] = drops
    st.dataframe(view, hide_index=True, width='stretch')


def show_season(data, near=None, exposure=0):
    """탭 전체. near: 코스 진단 탭에서 진단한 코스 근처 정류소 (없으면 None), exposure: 그 코스의 평소 버스 정차 횟수."""
    if near is None:
        near = data['stops'].iloc[0:0]
    table = impact.season_table(data['race_stops'], data['stops'], data['races'])
    edges = impact.band_edges(impact.race_results(data['race_stops']))
    seoul_count, seoul_share = impact.station_share(data['stops'])

    with st.container(border=True):
        st.markdown('#### 10~12월 대회와 비교')
        st.caption(f'지난 대회 {len(table)}개에 코스 진단 카드 ①②와 같은 계산 적용. ★: 코스 진단 탭에서 진단한 코스')
        col1, col2 = st.columns([1.6, 1], gap='large')
        with col1:
            st.pyplot(draw_chart(table, edges, seoul_share, exposure, near))
            st.caption(f'오른쪽 아래일수록 버스는 많고 대신 탈 지하철은 적은 코스. 가로 점선은 서울 평균 {seoul_share}%, '
                       f'세로 점선은 버스 단계 경계. 이름은 4단계 대회만 적음')
        with col2:
            st.markdown('**지난 대회에서 나온 결과**')
            show_findings(data, table, seoul_share)
        with st.expander('대회별 표'):
            show_table(table)
