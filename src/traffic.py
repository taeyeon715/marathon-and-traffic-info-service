# 담당: 하진 - 교통통제 정보
import pandas as pd
import streamlit as st

TOPIS_URL = 'https://topis.seoul.go.kr'

REVIEW_PATH = 'data/review/교통통제_검수표.csv'   # 대회별 교통통제 검수 결과 (통제 구간·시간·근거)


@st.cache_data
def load_review():
    review = pd.read_csv(REVIEW_PATH, dtype=str, keep_default_na=False)
    return review.set_index('대회번호')


@st.cache_data
def load_waypoints():
    return pd.read_csv('data/processed/마라톤_10-12월_최종_경유지.csv', dtype={'대회번호': str})


def has_text(value):
    return isinstance(value, str) and value.strip() != ''


def show_control_info(race):
    """검수표에 적힌 통제 구간·시간을 보여준다."""
    review = load_review()
    if race['대회번호'] not in review.index:
        return
    item = review.loc[race['대회번호']]
    hours = '-'
    if has_text(item['통제 시작']):
        hours = f"{item['통제 시작']}~{item['통제 종료']}"
    with st.container(border=True):
        st.markdown(f"- **통제 구간** : {item['통제 구간'] or '-'}")
        st.markdown(f"- **통제 시간** : {hours}")


def show_course_summary(race):
    waypoints = load_waypoints()
    course = waypoints[(waypoints['대회번호'] == race['대회번호'])
                       & waypoints['구분'].str.startswith(('출발', '반환', '도착'))
                       & waypoints['종목'].notna()]
    if course.empty:
        return

    with st.expander('코스 주요 지점 (참고용)'):
        for distance, points in course.sort_values('순서', kind='stable').groupby('종목', sort=False):
            steps = [f"{p['구분']} {p['경유지명']}" for _, p in points.iterrows() if has_text(p['경유지명'])]
            st.markdown(f"**{distance}** : " + ' → '.join(steps))


def show_traffic(race):
    """선택한 대회의 교통통제 정보를 보여준다."""
    st.subheader('교통통제 정보')

    if race is None:
        st.info('대회를 클릭하면 교통통제 정보가 나옴')
        return

    if race['표시'] == '취소':
        st.error('취소된 대회임')
        return

    # 교통통제검수: O / X / 찾지 못함 (찾지 못함은 '통제 없음'이 아니다)
    if race['교통통제검수'] == 'O':
        show_control_info(race)
        show_course_summary(race)
    elif race['교통통제검수'] == 'X':
        st.info('교통통제 없음')
    else:
        st.info('교통통제 정보 찾지 못함')

    st.link_button('TOPIS에서 실시간 교통정보 보기', TOPIS_URL)
