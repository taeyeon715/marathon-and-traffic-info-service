"""impact.py 손계산 테스트. 실행: python -m unittest discover -s tests -v"""
import datetime
import unittest

import pandas as pd

import impact
from course_input import read_gpx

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


class ClassTests(unittest.TestCase):
    def test_size_class_boundaries(self):
        self.assertEqual(impact.size_class(999), '소규모')
        self.assertEqual(impact.size_class(1000), '중규모')        # 법 기준 '1천 명 이상'
        self.assertEqual(impact.size_class(30000), '초대형')

    def test_control_class(self):
        self.assertEqual(impact.control_class(0), '통제 없음')
        self.assertEqual(impact.control_class(1.7), '짧음')       # 여성마라톤
        self.assertEqual(impact.control_class(5.5), '김')         # 서울하프
        self.assertEqual(impact.control_class(9.5), '매우 김')    # 서울마라톤

    def test_day_type(self):
        self.assertEqual(impact.day_type(datetime.date(2026, 11, 15)), '일요일·공휴일')
        self.assertEqual(impact.day_type(datetime.date(2026, 11, 14)), '토요일')
        self.assertEqual(impact.day_type(datetime.date(2026, 10, 5)), '일요일·공휴일')   # 대체공휴일
        self.assertEqual(impact.day_type(datetime.date(2026, 11, 16)), '평일')

    def test_parse_start_hour(self):
        self.assertEqual(impact.parse_start_hour('2026년11월1일 출발시간:08:00'), 8)
        self.assertEqual(impact.parse_start_hour('2026년11월15일 출발시간:9시 30분'), 9)
        self.assertEqual(impact.parse_start_hour('2026년12월5일 출발시간:AM 10:00'), 10)
        self.assertEqual(impact.parse_start_hour(None), 8)


class BusTests(unittest.TestCase):
    def test_bus_exposure_adds_only_near_stops_and_hours(self):
        near = pd.DataFrame({'정류소ID': ['A', 'B']})
        base = pd.DataFrame({'정류소ID': ['A', 'B', 'C'], '요일구분': ['토요일'] * 3,
                             '07시': [1, 2, 100], '08시': [3, 4, 100], '09시': [50, 50, 50]})
        # A·B의 07~08시만: 1 + 2 + 3 + 4 = 10
        self.assertEqual(impact.bus_exposure(near, base, '토요일', 7, 9), 10)


class GpxTests(unittest.TestCase):
    def test_read_gpx_with_any_attribute_order(self):
        text = ('<gpx><trk><trkseg><trkpt lon="126.9769" lat="37.5726"></trkpt>'
                '<trkpt lat="37.56" lon="126.9753"/></trkseg></trk></gpx>')
        self.assertEqual(read_gpx(text), COURSE[:1] + [(37.56, 126.9753)])


if __name__ == '__main__':
    unittest.main()
