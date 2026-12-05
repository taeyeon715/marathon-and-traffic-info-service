"""코스 진단 결과 카드 세 개와 '자세히' 팝업 (화면 배치는 diagnosis.py, 계산은 impact.py).

  ① 이 코스가 버스에 미치는 영향   bus_card, bus_dialog
       코스 옆 100m 정류장에 대회 시간 동안 평소 버스가 서는 횟수.
       지난 대회 39개를 이 횟수로 4등분해 영향 크기를 작음·보통·큼·매우 큼으로 표시 (사분위수, 가중치 없음).
       예전 대회 날 같은 정류장의 실제 버스 감소도 함께 (실제 기록).
  ② 500m 내 버스 대신 이용할 수 있는 지하철   station_card, station_dialog
       코스 옆 정류장 중 걸어서 7분(500m) 안에 지하철역이 있는 곳의 수와 비율.
  ③ 교통통제 대회와 겹친 구간   shared_card, shared_dialog
       내 코스 좌표와 다른 대회 코스 좌표를 직접 비교한다 (버스 자료를 쓰지 않음).
       가장 많이 겹친 교통통제 대회를 지도에 표시하고, 팝업에서는 대회별 겹친 길이를 비교한다.

각 카드 제목 옆의 '자세히' 버튼을 누르면 해당 팝업이 열린다.

이 파일에서 찾기
  no_strike, lines, stage_range, ratio_text, short_date   글자 만들기 도우미
  stage_bar, past_lines                                    팝업 안 그림·목록
  bus_dialog, station_dialog, shared_dialog                '자세히' 팝업 (@st.dialog)
  bus_card, station_card, shared_card                      카드 ①②③
  other_race_courses, same_day_info                        같은 길·같은 날 대회 준비
  show_cards                                               카드 세 개 + 버튼 세 개 (diagnosis.py가 부르는 함수)
"""
import pandas as pd
import streamlit as st

from src import impact
from src.course_input import race_courses

BAND_COUNT = 4               # 버스 규모 단계 수 (사분위수로 4등분)
WALK_M_PER_MIN = 75          # 걷는 속도: 1분에 약 75m (시속 4.5km). 500m ≈ 7분
# 버스 영향 크기 이름 (지난 대회를 버스 정차 횟수 순으로 4등분한 단계 1~4를 쉬운 말로)
STAGE_NAMES = ['작음', '보통', '큼', '매우 큼']


def no_strike(text):
    """Streamlit 글자에서 '~'가 두 번 나오면 그 사이에 취소선이 그어진다 ('6~10시, 9/28~11/22').
    '~' 앞에 '\\'를 붙여 그냥 글자로 보이게 한다."""
    return text.replace('~', '\\~')


def lines(items, limit=8):
    """물음표 설명에 넣을 목록: 앞에서 limit개만, 한 줄에 하나씩 (나머지는 '외 ○개')."""
    text = '  \n'.join(items[:limit])
    if len(items) > limit:
        text = text + f'  \n외 {len(items) - limit}개'
    return text


def stage_range(stage, edges):
    """단계 → '830번 이상' 같은 범위 글자."""
    if stage == 1:
        return f'{edges[0]:,}번 미만'
    if stage == len(edges) + 1:
        return f'{edges[-1]:,}번 이상'
    return f'{edges[stage - 2]:,}~{edges[stage - 1]:,}번'


def ratio_text(ratio):
    """대회 날 ÷ 평소 → '거의 그대로', '29% 감소' 같은 쉬운 말."""
    drop = round((1 - ratio) * 100)
    if drop < 5:
        return '거의 그대로'
    return f'{drop}% 감소'


def short_date(day):
    """'2026-11-08' → '11/08'"""
    return day[5:].replace('-', '/')


def stage_bar(summary, edges, stage):
    """막대 하나를 네 칸(작음~매우 큼)으로 나누고 내 칸만 진하게 그린다 (HTML).
    칸 안: 이름과 버스 범위, 칸 아래: 그 묶음 대회들의 대회 날 버스 변화."""
    cells = []
    notes = []
    for i, row in summary.iterrows():
        number = i + 1
        if number == stage:
            style = 'background:#c0392b; color:white; font-weight:700'
            note_style = 'color:#c0392b; font-weight:700'
        else:
            style = 'background:#e2e8f0; color:#475569'
            note_style = 'color:#64748b'
        cells.append(f"<div style='flex:1; text-align:center; padding:8px 2px; {style}'>"
                     f"{STAGE_NAMES[i]}<br><span style='font-size:0.75rem'>{stage_range(number, edges)}</span></div>")
        notes.append(f"<div style='flex:1; text-align:center; font-size:0.8rem; {note_style}'>"
                     f"대회 날 {ratio_text(row['대회 날 버스 (중앙값)'])}</div>")
    return ("<div style='display:flex; gap:2px; border-radius:6px; overflow:hidden'>" + ''.join(cells) + '</div>'
            "<div style='display:flex; gap:2px; margin-top:4px'>" + ''.join(notes) + '</div>')


def past_lines(past):
    """예전 대회 날 실제 버스 기록을 대회마다 한 줄로."""
    items = []
    for _, row in past.iterrows():
        usual = int(round(row['평소']))
        today = int(round(row['대회날']))
        if impact.enough_sample(usual) and usual > 0:
            change = ratio_text(today / usual)
        else:
            change = '판단 어려움 (버스 적음)'
        items.append(f"- **{short_date(row['날짜'])} {row['대회명']}**: 정류장 {row['겹친정류소수']}곳, "
                     f"{usual:,}번 → {today:,}번 (**{change}**)")
    return '\n'.join(items)


@st.dialog('① 이 코스가 버스에 미치는 영향', width='large')
def bus_dialog(info):
    """info: bus_card가 계산한 값 묶음 (딕셔너리)"""
    near = info['near']
    routes = info['routes']
    st.markdown(f"코스 옆 {impact.BUFFER_M}m 정류장 **{len(near)}곳**, 지나는 노선 **{len(routes)}개**")

    with st.container(border=True):
        st.markdown(f"**버스 영향 크기: {STAGE_NAMES[info['stage'] - 1]}**")
        st.caption('지난 대회 39개를 버스 정차 횟수 순으로 4등분')
        st.markdown(stage_bar(info['summary'], info['edges'], info['stage']), unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown('**예전 대회 날, 같은 정류장의 버스** (실제 기록)')
        if info['past'].empty:
            st.markdown('기록 없음')
        else:
            st.markdown(past_lines(info['past']))
            st.caption(f'평소 {impact.SMALL_SAMPLE}번 미만은 판단하지 않음')

    routes_col, districts_col = st.columns(2)
    with routes_col.container(border=True):
        st.markdown('**많이 걸치는 노선** (괄호: 지나는 코스 옆 정류장 수)')
        top = []
        for _, row in routes.head(12).iterrows():
            top.append(f"{row['노선명']} ({row['코스 근처 정류소 수']})")
        st.markdown(', '.join(top) + (f' 외 {len(routes) - 12}개' if len(routes) > 12 else ''))
    with districts_col.container(border=True):
        st.markdown('**정류장이 많은 구**')
        st.markdown(', '.join(f'{gu} {n}곳' for gu, n in near['자치구'].value_counts().items()))

    with st.expander('전체 목록 표'):
        st.dataframe(routes.rename(columns={'코스 근처 정류소 수': '코스 옆 정류장 수'}),
                     hide_index=True, width='stretch', height=220)
        st.dataframe(near[['정류소명', '자치구', '거리m']].rename(columns={'정류소명': '정류장', '거리m': '코스까지(m)'})
                     .round({'코스까지(m)': 0}), hide_index=True, width='stretch', height=220)
    st.caption(no_strike(f"평소: 대회 없는 같은 요일 날들의 중앙값 (버스 기록 {info['bus_period']})"))


@st.dialog('② 500m 내 버스 대신 이용할 수 있는 지하철', width='large')
def station_dialog(info):
    near = info['near']
    limit = impact.STATION_WALK_M
    far = near[near['역거리m'] > limit].sort_values('역거리m', ascending=False)
    close = near[near['역거리m'] <= limit]
    st.markdown(f"걸어서 {round(limit / WALK_M_PER_MIN)}분({limit}m) 안에 역이 있는 정류장: "
                f"**{len(near)}곳 중 {len(close)}곳**  \n출발점에서 가장 가까운 역: **{info['name']}** ({info['distance']:,}m)")

    far_col, close_col = st.columns([3, 2])
    with far_col.container(border=True):
        st.markdown('**역이 먼 정류장**')
        if far.empty:
            st.markdown('없음')
        else:
            items = []
            for _, row in far.head(10).iterrows():
                items.append(f"- {row['정류소명']} → {row['가까운역']} {row['역거리m']:,}m "
                             f"(도보 약 {round(row['역거리m'] / WALK_M_PER_MIN)}분)")
            st.markdown('\n'.join(items) + (f'\n- 외 {len(far) - 10}곳' if len(far) > 10 else ''))

    with close_col.container(border=True):
        st.markdown('**갈아타기 좋은 역** (괄호: 가까운 정류장 수)')
        by_station = close['가까운역'].value_counts().head(8)
        if len(by_station) == 0:
            st.markdown('없음')
        else:
            st.markdown(', '.join(f'{station} ({n})' for station, n in by_station.items()))
    st.caption('거리: 직선거리')


@st.dialog('③ 대회별 겹친 길이', width='large')
def shared_dialog(info):
    st.caption(info['period'])
    st.caption(f"비교 코스: {info['event']} ({info['total']:g}km). 지도에는 가장 많이 겹친 교통통제 대회 한 곳만 표시")
    if info['table'].empty:
        st.write('0.5km 이상 겹치는 대회 없음')
    else:
        table = info['table'][['대회명', '날짜', '언제', '교통통제', '겹친길km']]
        st.dataframe(table.rename(columns={'언제': '선택일 기준', '겹친길km': '겹친 길이 (km)'}),
                     hide_index=True, width='stretch')
    st.caption(f'두 코스가 {impact.OVERLAP_M}m 이내로 가까운 구간의 길이를 합산해 소수 첫째 자리로 반올림. '
               f'대회별 합계가 {impact.MIN_OVERLAP_KM}km 이상이면 표시')


def card_header(title, button_key):
    with st.container(horizontal=True, wrap=False, vertical_alignment='center'):
        st.markdown(f'**{title}**', width='stretch')
        return st.button('자세히', key=button_key, type='tertiary', width=64)


def bus_card(data, near, kind, start_hour, end_hour, bus_period):
    """① 이 코스가 버스에 미치는 영향: 대회 시간에 코스 옆 정류장에 평소 버스가 서는 횟수와 영향 크기(1~4단계).
    버튼을 누르면 계산 결과를 버스 팝업에 넘긴다."""
    exposure = impact.bus_exposure(near, data['bus_base'], kind, start_hour, end_hour)
    routes = impact.routes_through(near, data['stop_routes'])
    results = impact.race_results(data['race_stops'])       # 실측이 있는 지난 대회들
    edges = impact.band_edges(results)
    stage = impact.band_number(exposure, edges)
    rank = impact.rank_among(exposure, results)
    controlled = set(data['races'].loc[data['races']['교통통제'] == 1, '대회번호'])
    summary = impact.band_summary(results, controlled)
    past = impact.past_results(near, data['race_stops'])   # 예전 대회 날 같은 정류장의 실제 기록

    # 물음표에 올리면 나오는 설명 (자세히 보기 내용을 짧게)
    stop_items = []
    for _, row in near.iterrows():
        stop_items.append(f"{row['정류소명']} ({row['거리m']:.0f}m)")
    route_items = []
    for _, row in routes.iterrows():
        route_items.append(f"{row['노선명']}: 정류장 {row['코스 근처 정류소 수']}곳")
    stop_help = f'코스에서 {impact.BUFFER_M}m 안 정류장  \n\n' + lines(stop_items)
    route_help = '그 정류장을 지나는 노선  \n\n' + lines(route_items)
    count_help = no_strike(f'{start_hour}~{end_hour}시, 정류장마다 버스가 선 횟수의 합  \n'
                           '버스 1대가 정류장 3곳에 서면 3번')

    with st.container(border=True, key='card_bus'):
        open_details = card_header('① 이 코스가 버스에 미치는 영향', 'details_bus')
        col1, col2, col3 = st.columns(3)
        col1.metric('코스 옆 정류장', f'{len(near)}곳', help=stop_help)
        col2.metric('지나는 버스 노선', f'{len(routes)}개', help=route_help)
        col3.metric(no_strike(f'버스가 서는 횟수 ({start_hour}~{end_hour}시)'), f'{exposure:,}번', help=count_help)
        if near.empty:
            st.progress(0, text='코스 옆에 버스 정류장이 없어 버스 영향이 거의 없음')
        else:
            if rank > len(results):
                where = f'지난 대회 {len(results)}개보다 적음'
            else:
                where = f'지난 대회 {len(results)}개 중 {rank}번째로 많음'
            st.progress(stage / BAND_COUNT, text=f'버스 영향 **{STAGE_NAMES[stage - 1]}** ({where})')
            if not past.empty:
                usual = int(past['평소'].sum())
                today = int(past['대회날'].sum())
                if impact.enough_sample(usual):
                    st.caption(f'예전 대회 날 같은 정류장 버스: {usual:,}번 → {today:,}번, '
                               f'**{ratio_text(today / usual)}** (실제 기록 {len(past)}건)')
    if open_details:
        bus_dialog({'near': near, 'routes': routes, 'summary': summary, 'edges': edges, 'stage': stage,
                    'past': past, 'bus_period': bus_period})


def station_card(data, near, start_point):
    """② 500m 내 버스 대신 이용할 수 있는 지하철: 코스 옆 정류장 중 걸어서 7분 안에 지하철역이 있는 곳."""
    limit = impact.STATION_WALK_M
    minutes = round(limit / WALK_M_PER_MIN)
    seoul_count, seoul_share = impact.station_share(data['stops'])
    name, distance = impact.nearest_station(start_point[0], start_point[1], data['stations'])
    far = near[near['역거리m'] > limit]
    far_items = []
    for _, row in far.iterrows():
        far_items.append(f"{row['정류소명']} ({row['가까운역']} {row['역거리m']:,}m)")
    help_text = f'걸어서 {minutes}분({limit}m) 안에 역이 있으면 지하철로 갈아탈 수 있음  \n가장 가까운 역: {name} ({distance:,}m)'
    if far_items:
        help_text = help_text + '  \n\n**역이 먼 정류장**  \n' + lines(far_items, 6)

    with st.container(border=True, key='card_station'):
        open_details = card_header('② 500m 내 버스 대신 이용할 수 있는 지하철', 'details_station')
        col1, col2 = st.columns([1.1, 1.6], vertical_alignment='center')
        label = f'역까지 걸어서 {minutes}분 안인 정류장'
        if near.empty:
            col1.metric(label, '-', help=help_text)
            col2.progress(0, text='코스 옆 정류장 없음')
        else:
            count, share = impact.station_share(near)
            col1.metric(label, f'{len(near)}곳 중 {count}곳', help=help_text)
            if count == len(near):
                col2.progress(1.0, text=f'모든 정류장에서 지하철로 갈아탈 수 있음 (서울 평균 {seoul_share}%)')
            else:
                col2.progress(share / 100, text=f'정류장 {share}%에서 지하철로 갈아탈 수 있음 (서울 평균 {seoul_share}%)')
    if open_details:
        station_dialog({'near': near, 'name': name, 'distance': distance})


@st.cache_data
def other_race_courses(waypoints):
    """대회마다 종목별 코스 목록 {대회번호: [코스, ...]} (같은 길 비교용, 한 번만 만든다)."""
    result = {}
    for race_id in waypoints['대회번호'].drop_duplicates():
        result[race_id] = list(race_courses(waypoints, race_id).values())
    return result


def shared_info(data, course, event, skip_id, date):
    """10월부터 12월까지 조사한 교통통제 대회와 코스가 얼마나 겹치는지 보여 준다."""
    if len(course) < 2 or date is None:
        return {'sections': []}
    others = other_race_courses(data['waypoints']).copy()
    others.pop(skip_id, None)
    total, _, per_race = impact.shared_roads(course, others)
    races = data['races'].set_index('대회번호')
    selected_day = str(date)
    title = '③ 이 코스와 겹친 다른 교통통제 대회'
    period = '10월부터 12월까지 조사한 대회 기준'
    cutoff = None
    if skip_id == 'new':
        title = '③ 코스 계획에 참고할 기존 대회'
        cutoff = pd.Timestamp.now(tz='Asia/Seoul').date().isoformat()
        period = f'조사한 대회 중 {cutoff} 이전 개최 기준'
    rows = []
    for race_id, km in per_race.items():
        day = races.loc[race_id, '날짜']
        if cutoff is not None and day >= cutoff:
            continue
        if day == selected_day:
            when = '같은 날'
        elif day < selected_day:
            when = '이전'
        else:
            when = '이후'
        rows.append({'대회번호': race_id, '날짜': day, '언제': when, '대회명': races.loc[race_id, '대회명'],
                     '교통통제': races.loc[race_id, '교통통제검수'], '겹친길km': km})
    table = pd.DataFrame(rows, columns=['대회번호', '날짜', '언제', '대회명', '교통통제', '겹친길km'])
    # 겹친 길이가 같으면 날짜가 빠른 대회를 먼저 보여 준다.
    table = table.sort_values(['겹친길km', '날짜', '대회명', '대회번호'], ascending=[False, True, True, True])
    controlled = table[(table['언제'] != '같은 날') & (table['교통통제'] == 'O')]
    best = None
    sections = []
    if not controlled.empty:
        best = controlled.iloc[0]
        race_id = best['대회번호']
        _, _, _, sections = impact.shared_road_sections(course, {race_id: others[race_id]})
    return {'title': title, 'period': period, 'event': event, 'total': total, 'best': best, 'sections': sections, 'table': table}


def shared_card(info):
    with st.container(border=True, key='card_shared'):
        open_details = card_header(info['title'], 'details_shared')
        best = info['best']
        if best is None:
            st.write('다른 날 열린 교통통제 대회 중 겹치는 대회 없음')
        else:
            km = best['겹친길km']
            percent = round(100 * km / info['total'])
            st.metric(best['대회명'], f'{km:g}km ({percent}%)')
        st.caption(f"내 코스 {info['total']:g}km. {info['period']}.")
    if open_details:
        shared_dialog(info)



def same_day_info(data, near, date, race_id):
    """같은 날 열리는 다른 대회 표와, 그중 내 코스와 정류소를 같이 쓰는 대회를 알리는 글자."""
    table = impact.same_day_races(data['races'], data['race_stops'], date, race_id, set(near['정류소ID']))
    shared = table[table['겹친정류소'] > 0]
    text = ''
    if len(shared) > 0:
        text = f":material/warning: 같은 날 내 코스와 정류장을 같이 쓰는 대회: {', '.join(shared['대회명'])}"
    return table, text


def show_cards(data, near, course, date, start_hour, end_hour, bus_period, overlap):
    """카드 세 개를 그린다. 같은 길 비교에는 기존 대회의 가장 긴 종목을 쓴다."""
    kind = impact.day_type(date)
    bus_card(data, near, kind, start_hour, end_hour, bus_period)
    station_card(data, near, course[0])
    shared_card(overlap)
