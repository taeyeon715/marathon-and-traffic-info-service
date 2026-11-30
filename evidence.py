"""근거 탭: "가까우면 다 영향이 있을까?"를 과거 버스 실측으로 보여준다.

데이터 (분석_파일럿 폴더의 계산 결과를 옮긴 것)
  data/evidence_types.csv   대회별 출발지 1km 정류소의 07~10시 버스 운행 비율 (1.0 = 평소)
  data/evidence_hourly.csv  도심 도로형 대회 날의 시간대별 버스 운행 비율
"""
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

plt.rcParams['font.family'] = ['Malgun Gothic', 'AppleGothic', 'Noto Sans CJK KR']
plt.rcParams['axes.unicode_minus'] = False

TYPE_ORDER = ['교통통제 확인된 도로형', '도로 사용 여부 확인 필요', '공원·한강형']
TYPE_COLOR = {'교통통제 확인된 도로형': '#c0392b', '도로 사용 여부 확인 필요': '#d68910', '공원·한강형': '#1f7a4d'}


def show_types_chart(types):
    """유형별 점 그래프 + 중앙값 막대. (11/23 Matplotlib scatter)"""
    fig, ax = plt.subplots(figsize=(8, 3.2))
    for i, name in enumerate(TYPE_ORDER):
        values = types[types['유형'] == name]['버스비율_07to10시'].tolist()
        ys = []
        for k in range(len(values)):                        # 점이 겹치지 않게 위아래로 조금씩 흩기
            ys.append(i + ((k % 5) - 2) * 0.06)
        ax.scatter(values, ys, color=TYPE_COLOR[name], s=30)
        middle = sorted(values)[len(values) // 2]          # 중앙값
        ax.plot([middle, middle], [i - 0.25, i + 0.25], color='black', linewidth=2)
        ax.text(1.12, i, f'{len(values)}건 · 중앙값 {middle:.2f}', va='center')
    ax.axvline(1.0, color='gray', linestyle=':')
    ax.set_yticks(range(len(TYPE_ORDER)))
    ax.set_yticklabels(TYPE_ORDER)
    ax.set_xlim(0.45, 1.3)
    ax.invert_yaxis()
    ax.set_xlabel('대회 날 출발지 1km 정류소 버스 운행 비율 (07~10시, 1.0 = 평소)')
    st.pyplot(fig)


def show_hourly_chart(hourly):
    """시간대별 선 그래프. (11/23 Matplotlib plot)"""
    fig, ax = plt.subplots(figsize=(8, 3.2))
    for name in hourly['대회'].drop_duplicates():
        part = hourly[hourly['대회'] == name]
        style = '--' if '*' in name or '10/' in name else '-'   # 10월 대회(코스 좌표 없음)는 점선
        ax.plot(part['시'], part['비율'], style, marker='o', label=name)
    ax.axhline(1.0, color='gray')
    ax.set_xlabel('시')
    ax.set_ylabel('평소 대비 버스 운행 비율')
    ax.legend(fontsize=8, ncol=3)
    st.pyplot(fig)


def show_evidence():
    st.subheader('근거: 과거 대회 날 버스는 실제로 어떻게 변했나')
    st.markdown(
        '**질문**: 코스 근처라면 대회 날 버스가 다 영향을 받을까?  \n'
        '**방법**: 서울시 버스 시간대별 운행횟수(9/28~11/15) 위에 우리가 수집한 대회 날짜·출발지·코스 좌표를 얹어 비교. '
        '같은 요일 중 그 장소에 대회가 없던 날을 "평소"로 삼았다.')

    types = pd.read_csv('data/evidence_types.csv')
    hourly = pd.read_csv('data/evidence_hourly.csv')

    st.markdown('##### 1. 가깝다 ≠ 영향')
    show_types_chart(types)
    st.caption('공원·한강형 대회는 정류소가 바로 옆이어도 버스 운행이 평소와 같았다. 도심 도로형 대회만 크게 줄었다.')

    st.markdown('##### 2. 도심 도로형 대회는 통제 시간대에만 줄고 곧 회복')
    show_hourly_chart(hourly)
    st.caption('광화문 2km 안, 코스 100m 이내 정류소 기준. 10월 대회는 코스 좌표가 아직 없어 도심 정류소 전체로 계산해 감소폭이 작게 보인다.')

    with st.expander('대회별 값 보기'):
        st.dataframe(types, hide_index=True, width='stretch')

    st.markdown('##### 한계')
    st.markdown('- 코스 경유지를 직선으로 이었다 (종목당 경유지 중앙값 6개)\n'
                '- "평소" 날짜가 장소마다 2~8일뿐이다\n'
                '- 10월 대회는 출발지 1km만 봤다 (코스 좌표 수집 중)\n'
                '- 여의도 10/17(토)은 목록에 대회가 없는데 버스가 줄었다 → 다른 행사 가능성, 평소 날짜에서 뺐다')
