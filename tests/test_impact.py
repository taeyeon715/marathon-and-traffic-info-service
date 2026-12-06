"""impact.py 손계산 테스트. 실행: python -m unittest discover -s tests -v"""
import datetime
import unittest

import pandas as pd

from src import impact
from src.course_input import read_gpx

# 광화문 → 숭례문 두 점 코스
COURSE = [(37.5726, 126.9769), (37.5600, 126.9753)]


class DistanceTests(unittest.TestCase):
    def test_course_length(self):
        # 위도 0.0126도 ≈ 1,393m, 경도 0.0016도 ≈ 141m → 약 1.40km
        self.assertAlmostEqual(impact.course_length_km(COURSE), 1.40, places=1)

    def test_stop_100m_east_of_course_is_about_100m(self):
        mid_lat = (COURSE[0][0] + COURSE[1][0]) / 2
        mid_lon = (COURSE[0][1] + COURSE[1][1]) / 2
        east_lon = mid_lon + 100 / impact.M_PER_DEG_LON          # 동쪽으로 100m
        d = impact.distance_to_course_m([mid_lat], [east_lon], COURSE)
        self.assertTrue(95 <= d[0] <= 100)                        # 코스가 살짝 비스듬해 99.5m

    def test_stop_on_start_point_is_zero(self):
        d = impact.distance_to_course_m([COURSE[0][0]], [COURSE[0][1]], COURSE)
        self.assertAlmostEqual(float(d[0]), 0, places=3)

    def test_stop_beyond_end_measures_to_end_point(self):
        south = COURSE[1][0] - 200 / impact.M_PER_DEG_LAT         # 끝점에서 남쪽으로 200m
        d = impact.distance_to_course_m([south], [COURSE[1][1]], COURSE)
        self.assertAlmostEqual(float(d[0]), 200, delta=1)


class DayAndTimeTests(unittest.TestCase):
    def test_day_type(self):
        self.assertEqual(impact.day_type(datetime.date(2026, 11, 15)), '일요일·공휴일')
        self.assertEqual(impact.day_type(datetime.date(2026, 11, 14)), '토요일')
        self.assertEqual(impact.day_type(datetime.date(2026, 10, 5)), '일요일·공휴일')   # 대체공휴일
        self.assertEqual(impact.day_type(datetime.date(2026, 11, 16)), '평일')

    def test_parse_start_minutes(self):
        self.assertEqual(impact.parse_start_minutes('2026년11월1일 출발시간:08:00'), 480)     # 8 × 60
        self.assertEqual(impact.parse_start_minutes('2026년11월15일 출발시간:9시 30분'), 570)  # 9 × 60 + 30
        self.assertEqual(impact.parse_start_minutes('2026년12월5일 출발시간:AM 10:00'), 600)
        self.assertEqual(impact.parse_start_minutes('2026년11월7일 출발시간:9시'), 540)
        self.assertIsNone(impact.parse_start_minutes(None))


class OperatingTimeTests(unittest.TestCase):
    def test_event_km(self):
        self.assertEqual(impact.event_km('풀'), 42.195)
        self.assertEqual(impact.event_km('하프'), 21.1)
        self.assertEqual(impact.event_km('10km'), 10)
        self.assertEqual(impact.event_km('35K'), 35)
        self.assertEqual(impact.event_km('6.1km'), 6.1)

    def test_limit_minutes(self):
        self.assertEqual(impact.limit_minutes('3km'), 60)       # 5km 이하는 1시간
        self.assertEqual(impact.limit_minutes('10km'), 90)
        self.assertEqual(impact.limit_minutes('15K'), 180)      # 10km 초과 ~ 하프는 3시간
        self.assertEqual(impact.limit_minutes('풀'), 300)
        self.assertIsNone(impact.limit_minutes('65km'))         # 풀코스보다 길면 근거 없음

    def test_operating_hours(self):
        # 08:30 출발 + 10km 90분 = 10:00 종료 → 8시대, 9시대만 본다
        self.assertEqual(impact.operating_hours(510, 600), (8, 10))
        # 07:20~10:40 → 7, 8, 9, 10시대
        self.assertEqual(impact.operating_hours(440, 640), (7, 11))

    def test_hour_columns_cover_05_to_16(self):
        self.assertEqual(impact.hour_columns(4, 7), ['05시', '06시'])      # 04시는 표에 없음
        self.assertEqual(impact.hour_columns(15, 19), ['15시', '16시'])    # 17시부터는 표에 없음


class BusTests(unittest.TestCase):
    def test_bus_exposure_adds_only_near_stops_and_hours(self):
        near = pd.DataFrame({'정류소ID': ['A', 'B']})
        base = pd.DataFrame({'정류소ID': ['A', 'B', 'C'], '요일구분': ['토요일'] * 3,
                             '07시': [1, 2, 100], '08시': [3, 4, 100], '09시': [50, 50, 50]})
        # A·B의 07~08시만: 1 + 2 + 3 + 4 = 10
        self.assertEqual(impact.bus_exposure(near, base, '토요일', 7, 9), 10)


    def test_near_course_keeps_only_points_inside_limit(self):
        # 광화문에서 북쪽으로 50m, 500m 떨어진 두 곳 → 100m 기준이면 첫 번째만 남는다
        table = pd.DataFrame({'이름': ['가까움', '멂'],
                              '위도': [COURSE[0][0] + 50 / impact.M_PER_DEG_LAT,
                                     COURSE[0][0] + 500 / impact.M_PER_DEG_LAT],
                              '경도': [COURSE[0][1], COURSE[0][1]]})
        near = impact.near_course(table, COURSE, 100)
        self.assertEqual(near['이름'].tolist(), ['가까움'])


class ControlLabelTests(unittest.TestCase):
    def test_three_kinds(self):
        self.assertEqual(impact.control_label(1, '공식 통제 시간'), '공식 통제 시간')
        self.assertEqual(impact.control_label(1, '추정: 출발 시각 + 공식 제한시간'), '통제 대상, 시간 미공지')
        # 검수 결과가 X면 '통제 없음', 찾지 못함이면 '정보 없음'
        self.assertEqual(impact.control_label(float('nan'), '추정: 출발 시각 + 종목별 제한시간 추정', 'X'),
                         '교통통제 없음')
        self.assertEqual(impact.control_label(float('nan'), '추정: 출발 시각 + 종목별 제한시간 추정', '찾지 못함'),
                         '교통통제 정보 없음')

    def test_minutes_to_clock(self):
        self.assertEqual(impact.minutes_to_clock(450), '07:30')
        self.assertEqual(impact.minutes_to_clock(815), '13:35')


class CompareTests(unittest.TestCase):
    def test_band_number_and_drop_percent(self):
        edges = [100, 500, 2000]
        self.assertEqual(impact.band_number(99, edges), 1)
        self.assertEqual(impact.band_number(100, edges), 2)      # 경계값과 같으면 위 단계
        self.assertEqual(impact.band_number(1999, edges), 3)
        self.assertEqual(impact.band_number(2000, edges), 4)
        self.assertEqual(impact.drop_percent(1000, 780), 22)      # 1 - 780/1000 = 22% 감소
        self.assertEqual(impact.drop_percent(1000, 1050), 0)      # 늘었으면 0
        self.assertEqual(impact.drop_percent(0, 0), 0)

    def test_enough_sample_boundary(self):
        self.assertFalse(impact.enough_sample(13))                # 정류소 2곳, 평소 13회 → % 안 보여줌
        self.assertFalse(impact.enough_sample(79))
        self.assertTrue(impact.enough_sample(80))                 # 경계값과 같으면 보여줌

    def test_band_label_and_edges(self):
        edges = [100, 500, 2000]
        self.assertEqual(impact.band_label(1, edges), '1단계 (100회 미만)')
        self.assertEqual(impact.band_label(2, edges), '2단계 (100~500회)')
        self.assertEqual(impact.band_label(3, edges), '3단계 (500~2,000회)')
        self.assertEqual(impact.band_label(4, edges), '4단계 (2,000회 이상)')
        results = pd.DataFrame({'평소': [10, 20, 30, 40, 50]})
        self.assertEqual(impact.band_edges(results), [20, 30, 40])   # 사분위수
        self.assertEqual(impact.rank_among(35, results), 3)          # 40, 50 다음 = 3번째

    def test_race_results_and_band_summary(self):
        race_stops = pd.DataFrame({
            '대회번호': ['1', '1', '2', '3'], '대회명': ['큰대회', '큰대회', '작은대회', '미래대회'],
            '날짜': ['2026-11-01', '2026-11-01', '2026-11-07', '2026-12-05'],
            '정류소ID': ['A', 'B', 'C', 'D'],
            '평소': [1500, 1500, 50, None], '대회날': [900, 900, 50, None]})
        results = impact.race_results(race_stops)
        # 큰대회: 평소 3,000 → 대회날 1,800 = 0.6배. 미래대회는 실측이 없어 빠진다.
        self.assertEqual(results['대회명'].tolist(), ['큰대회', '작은대회'])
        self.assertEqual(results['비율'].tolist(), [0.6, 1.0])
        self.assertEqual(results['단계'].tolist(), [4, 1])
        summary = impact.band_summary(results, controlled_ids={'1'})
        self.assertEqual(summary['과거 대회 수'].tolist(), [1, 0, 0, 1])
        self.assertEqual(summary['10% 이상 줄어든 대회'].tolist(), [0, 0, 0, 1])
        self.assertEqual(summary['그중 교통통제 대회'].tolist(), [0, 0, 0, 1])

    def test_past_results_sums_only_my_stops(self):
        near = pd.DataFrame({'정류소ID': ['A', 'B']})
        race_stops = pd.DataFrame({
            '대회번호': ['1', '1', '1', '2'], '대회명': ['가', '가', '가', '나'],
            '날짜': ['2026-11-01'] * 3 + ['2026-12-05'],
            '정류소ID': ['A', 'B', 'C', 'A'],
            '평소': [10, 30, 100, None], '대회날': [5, 15, 100, None]})
        table = impact.past_results(near, race_stops)
        # 대회 '가': A·B만 → 평소 40, 대회날 20 → 0.5배. C는 내 코스 근처가 아니라 빠진다.
        # 대회 '나': 실측이 없어 빠진다.
        self.assertEqual(table['대회명'].tolist(), ['가'])
        self.assertEqual(table['겹친정류소수'].tolist(), [2])
        self.assertEqual(table['비율'].tolist(), [0.5])


class StationTests(unittest.TestCase):
    # 광화문에서 북쪽으로 300m에 '가'역, 2,000m에 '나'역
    STATIONS = pd.DataFrame({'역명': ['가', '나'],
                             '위도': [COURSE[0][0] + 300 / impact.M_PER_DEG_LAT,
                                    COURSE[0][0] + 2000 / impact.M_PER_DEG_LAT],
                             '경도': [COURSE[0][1], COURSE[0][1]]})

    def test_nearest_station(self):
        name, distance = impact.nearest_station(COURSE[0][0], COURSE[0][1], self.STATIONS)
        self.assertEqual((name, distance), ('가', 300))

    def test_add_station_distance_and_share(self):
        # 정류소 A는 광화문(가역 300m), B는 남쪽 400m(가역 700m), C는 북쪽 1,800m(나역 200m)
        stops = pd.DataFrame({'정류소ID': ['A', 'B', 'C'],
                              '위도': [COURSE[0][0], COURSE[0][0] - 400 / impact.M_PER_DEG_LAT,
                                     COURSE[0][0] + 1800 / impact.M_PER_DEG_LAT],
                              '경도': [COURSE[0][1]] * 3})
        table = impact.add_station_distance(stops, self.STATIONS)
        self.assertEqual(table['가까운역'].tolist(), ['가', '가', '나'])
        self.assertEqual(table['역거리m'].tolist(), [300, 700, 200])
        # 500m 안은 A·C 두 곳 → 3곳 중 2곳 = 67%
        self.assertEqual(impact.station_share(table), (2, 67))
        self.assertEqual(impact.station_share(table.iloc[0:0]), (0, 0))      # 정류소가 없으면 0

    def test_enough_stops_boundary(self):
        self.assertFalse(impact.enough_stops(9))
        self.assertTrue(impact.enough_stops(10))

    def test_season_table(self):
        stops = pd.DataFrame({'정류소ID': ['A', 'B', 'C'], '역거리m': [100, 900, 500]})
        races = pd.DataFrame({'대회번호': ['1', '2'], '교통통제검수': ['O', 'X']})
        race_stops = pd.DataFrame({
            '대회번호': ['1', '1', '2'], '대회명': ['가', '가', '나'],
            '날짜': ['2026-11-01', '2026-11-01', '2026-12-05'], '정류소ID': ['A', 'B', 'C'],
            '평소': [10, 30, None], '대회날': [5, 15, None]})
        table = impact.season_table(race_stops, stops, races)
        # 대회 '가': 정류소 2곳 중 A만 역 근처 → 50%, 평소 40. 대회 '나': 1곳 중 1곳(경계 500m 포함), 실측 없음
        self.assertEqual(table['대회명'].tolist(), ['가', '나'])
        self.assertEqual(table['역근처비율'].tolist(), [50, 100])
        self.assertEqual(table['평소'].tolist()[0], 40)
        self.assertTrue(pd.isna(table['평소'].tolist()[1]))


class ShopTests(unittest.TestCase):
    def test_nearby_shops_counts_only_inside_limit(self):
        # 광화문에서 북쪽으로 50m(음식), 150m(소매), 5km(음식) 떨어진 가게 → 100m 기준이면 첫 번째만 남는다
        shops = pd.DataFrame({'업종': ['음식', '소매', '음식'],
                              '위도': [COURSE[0][0] + 50 / impact.M_PER_DEG_LAT,
                                     COURSE[0][0] + 150 / impact.M_PER_DEG_LAT,
                                     COURSE[0][0] + 5000 / impact.M_PER_DEG_LAT],
                              '경도': [COURSE[0][1]] * 3})
        near = impact.nearby_shops(shops, COURSE)
        self.assertEqual(near['업종'].tolist(), ['음식'])
        self.assertEqual(len(impact.nearby_shops(shops, COURSE, 200)), 2)    # 200m로 넓히면 두 곳
        # 같은 코스를 두 번 넣어도(두 종목이 같은 길) 가게는 한 번만 센다
        self.assertEqual(len(impact.shops_near_courses(shops, [COURSE, COURSE])), 1)

    def test_shop_edges_and_stage(self):
        race_shops = pd.DataFrame({'가게수': [0, 10, 20, 30, 40, 50, 60]})
        edges = impact.shop_edges(race_shops)               # 3등분 경계: 1/3 지점 20, 2/3 지점 40
        self.assertEqual(edges, [20, 40])
        self.assertEqual(impact.band_number(19, edges), 1)  # 적음
        self.assertEqual(impact.band_number(20, edges), 2)  # 경계값과 같으면 위 단계 (보통)
        self.assertEqual(impact.band_number(40, edges), 3)  # 많음


class GpxTests(unittest.TestCase):
    def test_read_gpx_with_any_attribute_order(self):
        text = ('<gpx><trk><trkseg><trkpt lon="126.9769" lat="37.5726"></trkpt>'
                '<trkpt lat="37.56" lon="126.9753"/></trkseg></trk></gpx>')
        self.assertEqual(read_gpx(text), COURSE[:1] + [(37.56, 126.9753)])


class SameDayTests(unittest.TestCase):
    def test_counts_shared_stops_and_skips_self_and_cancelled(self):
        races = pd.DataFrame({
            '대회번호': ['1', '2', '3', '4', '5'],
            '대회명': ['내 대회', '겹침', '안 겹침', '코스 없음', '취소'],
            '날짜': ['2026-11-08'] * 4 + ['2026-11-08'],
            '처리상태': ['경유지 마킹 완료'] * 3 + ['코스 미제공', '대회 취소'],
            '코스종목': ['10km', '10km', '5km', None, '10km'],
            '교통통제검수': ['O', 'X', 'X', '찾지 못함', '해당 없음'],
        })
        race_stops = pd.DataFrame({'대회번호': ['2', '2', '2', '3'], '정류소ID': ['a', 'b', 'z', 'y']})
        table = impact.same_day_races(races, race_stops, datetime.date(2026, 11, 8), '1', {'a', 'b', 'c'})
        self.assertEqual(list(table['대회명']), ['겹침', '안 겹침', '코스 없음'])   # 자기 자신·취소 대회는 빠짐
        self.assertEqual(table['겹친정류소'].iloc[0], 2)                          # a, b
        self.assertEqual(table['겹친정류소'].iloc[1], 0)
        self.assertTrue(pd.isna(table['겹친정류소'].iloc[2]))                     # 코스가 없으면 셀 수 없음


class SharedRoadTests(unittest.TestCase):
    # 위도 37.55 근처 동서로 1km 뻗은 코스 (경도 1km ≈ 1000 / 88290도)
    START = (37.55, 127.0)
    END = (37.55, 127.0 + 1000 / impact.M_PER_DEG_LON)

    def test_split_course_every_50m(self):
        points, lengths = impact.split_course([self.START, self.END])
        self.assertEqual(len(points), 21)                          # 1000m ÷ 50m = 20조각 → 점 21개
        self.assertAlmostEqual(sum(lengths), 1000, delta=1)        # 조각 길이를 더하면 코스 길이

    def test_parallel_course_20m_away_is_same_road(self):
        shift = 20 / impact.M_PER_DEG_LAT                          # 북쪽으로 20m
        other = [(self.START[0] + shift, self.START[1]), (self.END[0] + shift, self.END[1])]
        total, shared, per_race = impact.shared_roads([self.START, self.END], {'A': [other]})
        self.assertAlmostEqual(shared, total, places=1)            # 30m 안이라 전부 같은 길
        self.assertIn('A', per_race)

    def test_crossing_course_is_not_counted(self):
        mid_lon = (self.START[1] + self.END[1]) / 2
        half = 500 / impact.M_PER_DEG_LAT
        other = [(37.55 - half, mid_lon), (37.55 + half, mid_lon)]  # 남북으로 십자 교차
        total, shared, per_race = impact.shared_roads([self.START, self.END], {'B': [other]})
        self.assertEqual(per_race, {})                             # 겹친 길 약 60m < 500m


if __name__ == '__main__':
    unittest.main()
