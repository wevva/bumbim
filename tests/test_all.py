"""붐빔예보 전체 시험(네트워크 없음). python -m unittest discover -s tests -v
- 동선 짜기, 덜 붐비는 시각
- 사이트 만들기: 정상 / 예보 없음 / 혼잡도 없음 / GenRank 장애 표시
- 만든 페이지 점검: 키 노출 없음, 내부 링크가 모두 열림, 제목·설명·공유 그림·출처
- 받기 장애: GenRank 실패 → 지난 값 사용, 서울시 실패 → 지난 값과 안내
"""
import copy
import datetime as dt
import glob
import importlib
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.parse
import unittest

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import course  # noqa: E402

PLACES = json.load(open(os.path.join(APP, 'data', 'places.json'), encoding='utf-8'))


def fc(start, levels):
    t0 = dt.datetime.strptime(start, '%Y-%m-%d %H:%M')
    return [((t0 + dt.timedelta(hours=i)).strftime('%Y-%m-%d %H:%M'), lv) for i, lv in enumerate(levels)]


def fake_snapshot(with_forecast=True, crowd=True, genrank_ok=True):
    """실제 places.json 46곳으로 만든 가짜 데이터. 장소마다 AI 답 질문 두 개."""
    snap = {'week_start': '2026-12-20', 'built_at': '2026-12-26 09:05',
            'crowd_info': {'ok': crowd, 'tried_at': '2026-12-26 09:05', 'data_time': '2026-12-26 09:00'},
            'genrank_info': {'ok': genrank_ok, 'tried_at': '2026-12-26 09:05'}, 'genrank': {}, 'crowd': {}}
    lv = ['여유', '보통', '약간 붐빔', '붐빔']
    for i, p in enumerate(PLACES['places']):
        n = 6 - (i % 6)
        surfaces = ['ChatGPT', 'Claude', 'Gemini', '구글 AI 개요', '네이버 AI 브리핑', '네이버 AI탭'][:n]
        snap['genrank'][p['cd']] = {'ai_score': 100 - i, 'surfaces': surfaces, 'entities': [{
            'name': p['genrank'][0], 'slug': p['genrank'][0], 'best_cat': 'places-travel-attractions', 'rank': i + 1,
            'score': 100 - i, 'previous_rank': None, 'mentions_4w': 10,
            'questions': [{'slug': 'q-date', 'text': '데이트하기 좋은 명소 추천해 줘', 'surfaces': surfaces, 'mean_rank': 1 + i % 5, 'inclusion': 0.5},
                          {'slug': f'q-kind-{p["kind"]}', 'text': f'{p["kind"]} 추천해 줘', 'surfaces': surfaces[:2], 'mean_rank': 2, 'inclusion': 0.3}]}]}
        if crowd:
            snap['crowd'][p['cd']] = {'level': lv[i % 4], 'msg': '', 'min': 1000, 'max': 2000, 'time': '2026-12-26 09:00',
                                      'forecast': [{'time': t, 'level': l, 'min': 0, 'max': 0}
                                                   for t, l in fc('2026-12-26 10:00', [lv[(i + h) % 4] for h in range(12)])] if with_forecast else []}
    # 관광공사 30일 집중률(12-26 토부터): 앞 장소일수록 높게
    snap['knto'] = {p['cd']: [[f'202612{26 + d:02d}' if d < 6 else f'202701{d - 5:02d}', float(90 - i * 3 + (d % 7))] for d in range(30)]
                    for i, p in enumerate(PLACES['places'][:8])}
    snap['knto']['POI008'] = [[f'202612{26 + d:02d}', 90.0] for d in range(6)]
    snap['knto_info'] = {'ok': True, 'base': '20261226'}
    return snap


class CourseTest(unittest.TestCase):
    def setUp(self):
        self.places = {'A': (37.55, 126.99), 'B': (37.56, 127.00), 'C': (37.54, 126.98), 'D': (37.57, 127.01)}

    def test_picks_quiet_order(self):
        f = {'A': fc('2026-12-26 10:00', ['붐빔'] * 2 + ['여유'] * 10),
             'B': fc('2026-12-26 10:00', ['여유'] * 12),
             'C': fc('2026-12-26 10:00', ['보통'] * 12),
             'D': fc('2026-12-26 10:00', ['붐빔'] * 12)}
        r = course.plan(['A', 'B', 'C', 'D'], self.places, f, dt.datetime(2026, 12, 26, 9, 30))
        self.assertIsNotNone(r)
        self.assertLessEqual(r['best']['score'], r['naive']['score'])
        self.assertGreaterEqual(r['saved'], 1)
        self.assertNotIn('D', [s['cd'] for s in r['best']['stops']])  # 늘 붐비는 곳은 빠진다

    def test_no_forecast(self):
        self.assertIsNone(course.plan(['A', 'B', 'C'], self.places, {}, dt.datetime(2026, 12, 26, 9)))

    def test_too_far_apart_skipped(self):
        far = dict(self.places, Z=(37.30, 127.40))
        f = {k: fc('2026-12-26 10:00', ['여유'] * 12) for k in far}
        r = course.plan(['A', 'Z', 'B', 'C'], far, f, dt.datetime(2026, 12, 26, 9))
        self.assertNotIn('Z', [s['cd'] for s in r['best']['stops']])

    def test_travel_time_positive(self):
        self.assertGreaterEqual(course.travel_min(self.places['A'], self.places['B']), course.TRANSFER_MIN)


class BuildTest(unittest.TestCase):
    def build(self, snap):
        tmp = tempfile.mkdtemp(prefix='bumbim_t_')
        data = os.path.join(tmp, 'data'); dist = os.path.join(tmp, 'dist')
        os.makedirs(data)
        shutil.copy(os.path.join(APP, 'data', 'places.json'), data)
        json.dump(snap, open(os.path.join(data, 'snapshot.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        days = lambda v: [[f'202612{26 + d:02d}', v] for d in range(6)]
        json.dump({'경복궁': {'gu': '종로구', 'days': days(90.0)}, '테스트궁': {'gu': '종로구', 'days': days(30.0)},
                   '테스트공원': {'gu': '종로구', 'days': days(10.0)}},
                  open(os.path.join(data, 'knto.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        os.environ.update(BUMBIM_DATA=data, BUMBIM_DIST=dist, SITE_URL='https://example.test/bumbim')
        import build
        importlib.reload(build)
        build.build()
        self.addCleanup(shutil.rmtree, tmp, True)
        return dist

    def pages(self, dist):
        return glob.glob(os.path.join(dist, '**', 'index.html'), recursive=True)

    def check_site(self, dist):
        html_files = self.pages(dist)
        self.assertGreater(len(html_files), 46)
        for f in html_files:
            h = open(f, encoding='utf-8').read()
            self.assertRegex(h, r'<title>[^<]{5,}</title>', f)
            self.assertIn('name="description"', h, f)
            self.assertIn('og:image', h, f)
            self.assertIn('출처: <a href="https://www.genrank.com/ko-kr"', h, f)
            self.assertNotRegex(h, r'grk_[0-9a-f]{20,}', f)
            for href in re.findall(r'href="https://example\.test/bumbim(/[^"#?]*)', h):
                target = os.path.join(dist, urllib.parse.unquote(href.lstrip('/')))
                if href.endswith('/'):
                    target = os.path.join(target, 'index.html')
                self.assertTrue(os.path.exists(target), f'{f} → {href} 없음')
            og = re.search(r'og:image" content="https://example\.test/bumbim/([^"]+)"', h).group(1)
            self.assertTrue(os.path.exists(os.path.join(dist, og)), f'{f} 공유 그림 {og} 없음')
        self.assertTrue(os.path.exists(os.path.join(dist, 'sitemap.xml')))
        self.assertTrue(os.path.exists(os.path.join(dist, 'robots.txt')))

    def test_normal(self):
        dist = self.build(fake_snapshot())
        self.check_site(dist)
        q = open(os.path.join(dist, 'q', 'q-date', 'index.html'), encoding='utf-8').read()
        self.assertIn('덜 붐비는 동선', q)
        self.assertIn('id="course-ics"', q)
        self.assertIn('class="heat"', q)
        # 서로 다른 장소의 집중률을 견주던 '대신 갈 곳'은 뺐다
        self.assertNotIn('대신 갈 곳', open(os.path.join(dist, 'p', 'POI008', 'index.html'), encoding='utf-8').read())
        pg = open(os.path.join(dist, 'p', PLACES['places'][0]['cd'], 'index.html'), encoding='utf-8').read()
        self.assertIn('class="days"', pg)
        self.assertIn('한국관광공사', pg)
        self.assertIn('application/ld+json', q)
        idx = open(os.path.join(dist, 'index.html'), encoding='utf-8').read()
        mp = open(os.path.join(dist, 'map', 'index.html'), encoding='utf-8').read()
        self.assertIn('서울 46곳, 12월 26일 9시 기준', mp)
        self.assertIn('AI가 말하는 곳, 사람이 몰리는 곳', mp)
        for f in self.pages(dist):  # 기준 시각이 있는 값을 '지금'이라고 부르지 않는다
            self.assertNotIn('지금', open(f, encoding='utf-8').read(), f)
        self.assertTrue(os.path.exists(os.path.join(dist, 'gap', 'index.html')))
        feed = open(os.path.join(dist, 'feed.ics'), encoding='utf-8').read()
        self.assertIn('BEGIN:VEVENT', feed)
        self.assertIn('webcal://', idx)
        self.assertNotIn('class="warn"', mp)

    def test_no_forecast(self):
        dist = self.build(fake_snapshot(with_forecast=False))
        self.check_site(dist)
        q = open(os.path.join(dist, 'q', 'q-date', 'index.html'), encoding='utf-8').read()
        self.assertIn('예보가 들어오면', q)
        self.assertNotIn('id="course-ics"', q)

    def test_crowd_down_and_genrank_down(self):
        snap = fake_snapshot(crowd=False, genrank_ok=False)
        snap['crowd'] = {}
        dist = self.build(snap)
        self.check_site(dist)
        idx = open(os.path.join(dist, 'map', 'index.html'), encoding='utf-8').read()
        self.assertIn('서울시 혼잡도 서버가 응답하지 않아', idx)
        self.assertIn('GenRank.com API가 응답하지 않아', idx)
        self.assertIn('정보 없음', idx)


class FetchFallbackTest(unittest.TestCase):
    def test_both_apis_down_keep_old(self):
        import fetch
        importlib.reload(fetch)
        tmp = tempfile.mkdtemp(prefix='bumbim_f_')
        self.addCleanup(shutil.rmtree, tmp, True)
        shutil.copy(os.path.join(APP, 'data', 'places.json'), tmp)
        old = fake_snapshot()
        json.dump(old, open(os.path.join(tmp, 'snapshot.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        fetch.DATA = tmp
        fetch.fetch_genrank = lambda places: (_ for _ in ()).throw(RuntimeError('GenRank down'))
        fetch.fetch_crowd = lambda places: {}
        fetch._main()
        new = json.load(open(os.path.join(tmp, 'snapshot.json'), encoding='utf-8'))
        self.assertFalse(new['genrank_info']['ok'])
        self.assertFalse(new['crowd_info']['ok'])
        self.assertEqual(new['genrank'], old['genrank'])
        self.assertEqual(new['crowd'], old['crowd'])

    def test_fault_injection_raises(self):
        os.environ['FAULT'] = 'seoul=timeout,genrank=500'
        import fetch
        importlib.reload(fetch)
        with self.assertRaises(TimeoutError):
            fetch.fault('seoul')
        with self.assertRaises(Exception):
            fetch.fault('genrank')
        os.environ.pop('FAULT')


class SecretTest(unittest.TestCase):
    def test_no_keys_in_repo_files(self):
        import subprocess
        files = subprocess.run(['git', 'ls-files'], cwd=APP, capture_output=True, text=True).stdout.split()
        for f in files:
            if f.endswith(('.png', '.webm')):
                continue
            with open(os.path.join(APP, f), encoding='utf-8', errors='ignore') as fh:
                t = fh.read()
            self.assertNotRegex(t, r'grk_[0-9a-f]{20,}', f)
            self.assertNotRegex(t, r'SEOUL_API_KEY=[0-9a-f]{10,}', f)


class DesignTest(unittest.TestCase):
    """흔한 AI 디자인(그라데이션, 빛나는 그림자·유리 효과, 한쪽 색 띠 카드, 이모지 아이콘)을 쓰지 않았는지 코드로 확인"""
    def test_no_common_ai_design(self):
        css = ''.join(open(os.path.join(APP, 'static', n), encoding='utf-8').read() for n in ('style.css', 'home.css'))
        for bad in ['gradient', 'box-shadow', 'backdrop-filter', 'border-left', 'text-shadow']:
            self.assertNotIn(bad, css, bad)
        # 첫 HTML만 읽어도 색·글꼴·여백이 정해져 있다(style.css를 기다리지 않는다)
        src = open(os.path.join(APP, 'build.py'), encoding='utf-8').read()
        self.assertEqual(src.count('base=base_css'), 2)
        self.assertIn('--l3: #c43028', css.split('\n.warn')[0]); self.assertIn('Pretendard', css.split('\n.warn')[0])
        # 색 토큰은 종이·먹·회색·선 4개 + 혼잡 4단계 4개
        tokens = re.findall(r'--(paper|ink|soft|line|l0|l1|l2|l3):\s*(#[0-9a-f]{6})', css)
        self.assertEqual(len(tokens), 8)
        emoji = re.compile('[\U0001F300-\U0001FAFF\u2600-\u27BF]')
        for name in ['build.py', 'home.py', os.path.join('static', 'plan.js'), os.path.join('static', 'home.css'), os.path.join('static', 'app.js'), os.path.join('static', 'style.css')]:
            self.assertIsNone(emoji.search(open(os.path.join(APP, name), encoding='utf-8').read()), name)


if __name__ == '__main__':
    unittest.main()
