"""헛걸음 검사 시험(네트워크 없음): 휴관일 규칙, 장소 찾기, 파이썬과 plan.js 가 같은 답을 내는지, 화면 안내.
브라우저 시험은 Playwright 로 dist 를 직접 열어 본다."""
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import home  # noqa: E402
import slips  # noqa: E402
import visit  # noqa: E402

D = dt.date
BY = {x['name']: x for x in visit.entries()}


HAS = all(os.path.exists(os.path.join(APP, 'data', f)) for f in ('snapshot.json', 'knto.json'))
needs_data = unittest.skipUnless(HAS, 'python fetch.py 로 데이터를 받은 뒤 돌린다')


def closed(name, day):
    return visit.closed(BY[name]['rule'], day)


def data():
    snap = json.load(open(os.path.join(APP, 'data', 'snapshot.json'), encoding='utf-8'))
    kall = json.load(open(os.path.join(APP, 'data', 'knto.json'), encoding='utf-8'))
    first = min(x for v in kall.values() for x, _ in v['days'])
    return home.plan_data(kall, snap, dt.datetime.strptime(first, '%Y%m%d').date(), 'http://x')


class ClosedTest(unittest.TestCase):
    def test_palaces(self):
        self.assertTrue(closed('경복궁', D(2026, 12, 29)))      # 화
        self.assertFalse(closed('경복궁', D(2026, 12, 28)))     # 월
        self.assertTrue(closed('창덕궁', D(2026, 12, 28)))
        self.assertFalse(closed('창덕궁', D(2026, 12, 29)))

    def test_holiday_shift(self):
        # 설 연휴 월·화(2/8, 2/9)에는 열고, 다음 첫 평일 수요일(2/10)에 쉰다
        self.assertFalse(closed('창덕궁', D(2027, 2, 8)))
        self.assertTrue(closed('창덕궁', D(2027, 2, 10)))

    def test_last_monday_and_next_day(self):
        self.assertTrue(closed('국립고궁박물관', D(2026, 12, 28)))    # 매달 마지막 월요일
        self.assertFalse(closed('국립고궁박물관', D(2026, 12, 21)))
        self.assertFalse(closed('서대문형무소역사관', D(2027, 2, 8)))  # 연휴 월요일은 열고
        self.assertTrue(closed('서대문형무소역사관', D(2027, 2, 10)))  # 연휴가 끝난 날 쉼
        self.assertFalse(closed('서울시립미술관', D(2027, 2, 10)))

    def test_unknown_is_not_open(self):
        self.assertIsNone(closed('N서울타워', D(2026, 12, 28)))


@needs_data
class FindTest(unittest.TestCase):
    TEXTS = ['경복궁역에서 내려 창덕궁 후원, 남산골 한옥마을', '국립현대미술관 서울관과 덕수궁 돌담길', '부산 해운대와 제주 올레길', '코엑스 아쿠아리움과 리움, 서울 홍대', '국립 중앙 박물관, 서울 시립 미술관, 롯데 월드 타워. 거기서 촌스러운 국립중앙박물관역',
             '**1. DDP**(동대문디자인플라자)\n2. ddp 근처', '<img src=x onerror=alert(1)> 경복궁', '']

    def test_same_as_js(self):
        d = data()
        ps = [p for p in d['places'] if p['n'] in ('경복궁', '창덕궁', '성수동', '국립중앙박물관')]
        code = ("const p=require(process.argv[1]),i=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));"
                "const q=i.d.places.filter(x=>i.names.includes(x.n));"
                "console.log(JSON.stringify({find:i.texts.map(t=>p.find(t,i.d.places).map(x=>x.n)),"
                "all:p.bestDay(i.d.days,q,false,0),we:p.bestDay(i.d.days,q,true,0),ics:p.ics('2026-12-31','가, 나;','줄\\n바꿈','u','S')}))")
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, 'i.json')
            json.dump({'d': d, 'texts': self.TEXTS, 'names': [p['n'] for p in ps]}, open(f, 'w', encoding='utf-8'))
            r = subprocess.run(['node', '-e', code, os.path.join(APP, 'static', 'plan.js'), f], capture_output=True, encoding='utf-8')
        self.assertEqual(r.returncode, 0, r.stderr)
        js = json.loads(r.stdout)
        self.assertEqual(js['find'], [[x['name'] for x in visit.find(t)] for t in self.TEXTS])
        self.assertNotIn('경복궁', js['find'][0])
        self.assertEqual(js['find'][2], [])
        self.assertEqual(js['find'][3], ['코엑스 아쿠아리움', '리움미술관', '홍대'])
        self.assertEqual(js['find'][4], ['국립중앙박물관', '서울시립미술관', '롯데월드타워'])
        self.assertEqual(js['all'], home.best_day(d, ps, 0))
        self.assertEqual(js['we'], home.best_day(d, ps, 0, True))
        self.assertIn('DTEND;VALUE=DATE:20270101', js['ics'])
        self.assertIn('SUMMARY:가\\, 나\\;', js['ics'])

    def test_reads_new_answer(self):
        """새 답에서 날짜와 쉬는 요일을 읽는 규칙."""
        code = ("const p=require(process.argv[1]),i=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));"
                "console.log(JSON.stringify({said:i.said.map(t=>p.saidDays(t,p.spans(t,i.d.places))),day:i.day.map(t=>p.findDay(t,i.days,'2027-01-10'))}))")
        said = ['경복궁·창덕궁(월요일 휴궁)', '창덕궁 운영: 화~일 9:00~18:00', '종묘는 정기휴무 매주 화요일. 리움미술관은 월요일 휴관 없이 엽니다', '덕수궁 이야기. 나중에 표: 덕수궁 | 쉬는 날 | 월요일']
        day = ['1월 3일(일)에 가세요. 1월 1일 휴관', '1월 3일이나 1월 9일', '2027-01-09에 갑니다', '1/3 비율로 섞기', '1월 3일보다 1월 10일이 낫습니다', '날짜 없음']
        days = [(D(2026, 12, 23) + dt.timedelta(days=n)).isoformat() for n in range(30)]
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, 'i.json')
            json.dump({'d': data(), 'said': said, 'day': day, 'days': days}, open(f, 'w', encoding='utf-8'))
            r = subprocess.run(['node', '-e', code, os.path.join(APP, 'static', 'plan.js'), f], capture_output=True, encoding='utf-8')
        self.assertEqual(r.returncode, 0, r.stderr)
        js = json.loads(r.stdout)
        self.assertEqual(js['said'], [{'경복궁': [], '창덕궁': [0]}, {'창덕궁': [0]}, {'종묘': [1], '리움미술관': []}, {'덕수궁': [0]}])
        self.assertEqual(js['day'], ['2027-01-03', '2027-01-10', '2027-01-09', '2027-01-10', '2027-01-10', '2027-01-10'])

    def test_missing_forecast_keeps_closed_days(self):
        snap = json.load(open(os.path.join(APP, 'data', 'snapshot.json'), encoding='utf-8'))
        d = home.plan_data({}, snap, D(2026, 12, 28), 'http://x')
        self.assertEqual(len(d['days']), 30)
        p = next(p for p in d['places'] if p['n'] == '창덕궁')
        self.assertEqual((p['c'][0], p['r']), (1, None))


def unfold(f):
    """받은 캘린더 파일의 접힌 줄을 이어 읽는다(RFC 5545)."""
    with open(f.value.path(), encoding='utf-8', newline='') as h:
        return h.read().replace('\r\n ', '').replace('\r\n', '\n')


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@needs_data
class ShortForecastTest(unittest.TestCase):
    def test_thirty_days_even_if_forecast_is_short(self):
        """예보가 이틀 모자라도 달력은 30일이고, 그날은 휴관일만 있다."""
        d = data(); snap = json.load(open(os.path.join(APP, 'data', 'snapshot.json'), encoding='utf-8'))
        kall = json.load(open(os.path.join(APP, 'data', 'knto.json'), encoding='utf-8'))
        last = max(x for v in kall.values() for x, _ in v['days'])
        start = dt.datetime.strptime(last, '%Y%m%d').date() - dt.timedelta(days=27)
        p = home.plan_data(kall, snap, start, 'http://x'); c = next(x for x in p['places'] if x['n'] == '창덕궁')
        self.assertEqual((len(d['days']), len(p['days']), len(c['c'])), (30, 30, 30))
        self.assertEqual(c['r'][28:], [None, None])
        self.assertNotIn(None, c['c'])
        self.assertLess(home.best_day(p, [c], 0, False), 28)


class SlipsTest(unittest.TestCase):
    """새 측정 주를 더하면 가장 오래된 주가 빠지고, 못 받으면 지난 표를 그대로 둔다."""
    def test_merge_keeps_four_weeks(self):
        old = slips.load(); wk = '2099-01-04'
        row = {'week': wk, 'ai': 'Claude', 'slug': 'x', 'q': '물음', 'ents': {'경복궁', '모르는 곳'}, 'slugs': {}, 'text': ''}
        d = slips.merge(old, [row], [wk])
        self.assertEqual(d['weeks'], [*old['weeks'][1:], wk])
        self.assertEqual(d['q']['x']['a'], [[wk, 'Claude', ['경복궁']]])
        self.assertFalse([a for q in d['q'].values() for a in q['a'] if a[0] == old['weeks'][0]])
        self.assertEqual(slips.merge(d, [row], [wk]), d)   # 두 번 더해도 같다

    def test_refresh_keeps_old_when_failing(self):
        import fetch_answers
        with mock.patch.object(fetch_answers, 'one_week', return_value=16), mock.patch.object(slips, 'save') as sv:
            self.assertFalse(slips.refresh('2099-01-04')); sv.assert_not_called()
        with mock.patch.object(fetch_answers, 'one_week') as f:
            self.assertFalse(slips.refresh(slips.load()['weeks'][-1])); f.assert_not_called()


class BrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.tmp = tempfile.TemporaryDirectory()
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), partial(Quiet, directory=cls.tmp.name))
        cls.site = f'http://localhost:{cls.srv.server_port}'
        r = subprocess.run([sys.executable, '-X', 'utf8', 'build.py'], cwd=APP, capture_output=True, encoding='utf-8',
                           env={**os.environ, 'SITE_URL': cls.site, 'BUMBIM_DIST': cls.tmp.name, 'BUMBIM_DATA': os.path.join(APP, 'data')})
        assert r.returncode == 0, r.stderr
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        cls.b = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.b.close(); cls.pw.stop(); cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def setUp(self):
        self.ctx = self.b.new_context(viewport={'width': 390, 'height': 844}, accept_downloads=True)
        self.pg = self.ctx.new_page()
        self.reqs, self.errs = [], []
        self.pg.on('request', lambda r: self.reqs.append((r.method, r.url, r.post_data)))
        self.pg.on('pageerror', lambda x: self.errs.append(str(x)))
        self.pg.goto(self.site + '/', wait_until='networkidle')
        self.addCleanup(self.ctx.close)

    def example(self, k):
        """발췌해 둔 실제 답 k 번을 맨 위 표에서 고른다."""
        x = json.load(open(os.path.join(APP, 'data', 'examples.json'), encoding='utf-8'))[k]
        d = json.load(open(os.path.join(self.tmp.name, 'plan.json'), encoding='utf-8'))
        self.pg.select_option('#qsel', x['slug'])
        self.unfold(); self.pg.click(f'[data-slip="{d["wk"].index(x["week"])}-{home.AI.index(x["ai"])}"]')
        self.pg.evaluate("document.querySelectorAll('details').forEach(d => d.open = false)")
        self.assertEqual(self.pg.input_value('#txt'), x['text'])

    def sent(self, n=0):
        """n번째 뒤로 나간 요청. 새 글자가 나올 때 받는 글꼴 조각만 뺀다."""
        return [r for r in self.reqs[n:] if not (r[0] == 'GET' and r[2] is None and r[1].startswith('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@') and r[1].endswith('.woff2'))]

    def unfold(self):
        """접어 둔 답 표와 되묻기를 편다."""
        self.pg.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")

    def paste(self, text):
        self.pg.fill('#txt', text)
        self.pg.click('#plan button[type=submit]')

    def test_first_screen(self):
        for k in range(3):   # 예시 셋 모두
            self.assertLessEqual(self.pg.evaluate('document.documentElement.scrollHeight'), 2500, k)
            self.example(k)
        self.assertLessEqual(self.pg.evaluate('document.documentElement.scrollHeight'), 2500)
        self.assertFalse([u for _, u, _ in self.reqs if 'wevva.github.io' in u], '배포된 파일을 부름')
        self.assertTrue([u for _, u, _ in self.reqs if u.startswith(self.site + '/plan.js?v=')])
        self.assertNotIn('지금', self.pg.inner_text('body'))

    def test_first_html_same_as_js(self):
        ctx = self.b.new_context(java_script_enabled=False)
        p2 = ctx.new_page(); p2.goto(self.site + '/')
        norm = lambda t: ' '.join(t.split())
        a = [norm(p2.text_content(q)).replace(' ', '') for q in ('#ans', '#res', '#slips', '#callbox')]
        opened = p2.locator('.stamp').count(); ctx.close()
        self.assertGreater(opened, 0)
        self.assertEqual(a[1], norm(self.pg.text_content('#res')).replace(' ', ''))
        self.pg.click('#plan button[type=submit]')   # 브라우저에서 다시 그린 장면도 같다
        self.assertEqual(a, [norm(self.pg.text_content(q)).replace(' ', '') for q in ('#ans', '#res', '#slips', '#callbox')])
        self.assertEqual(opened, self.pg.locator('.stamp').count())

    def test_paste_stays_in_browser_and_is_text(self):
        n = len(self.reqs)
        self.paste('<img src=x onerror="window.hacked=1"> 비밀메모 창덕궁')
        self.pg.wait_for_timeout(200)
        self.assertEqual(self.reqs[n:], [])
        self.assertIsNone(self.pg.evaluate('window.hacked || null'))
        self.assertEqual(self.pg.locator('#res img').count(), 0)
        self.assertIn('창덕궁', self.pg.inner_text('#res'))
        self.assertNotIn('비밀메모', self.pg.evaluate('location.href + JSON.stringify(localStorage)'))

    def test_messages(self):
        self.paste('부산 해운대')
        self.assertIn('찾지 못했습니다', self.pg.inner_text('#res'))
        self.assertFalse(self.pg.is_visible('#ics'))
        self.paste('')
        self.assertIn('붙여 넣은 글이 없습니다', self.pg.inner_text('#res'))
        none = next(p['n'] for p in json.load(open(os.path.join(self.tmp.name, 'plan.json'), encoding='utf-8'))['places'] if not p['r'])
        self.paste(none)
        self.assertIn('날짜별 예보 없음', self.pg.inner_text('#res'))

    def test_move_calendar_share(self):
        self.pg.click('#move')
        self.assertIn(self.pg.evaluate("new Date(document.getElementById('day').value).getUTCDay()"), (0, 6))
        self.assertIn('가장 나은 날', self.pg.inner_text('#res'))
        with self.pg.expect_download() as dl:
            self.pg.click('#ics')
        t = unfold(dl)
        self.assertIn('BEGIN:VEVENT', t)
        self.assertIn('출처: GenRank.com', t)
        day = self.pg.input_value('#day')
        self.pg.goto('about:blank')
        self.pg.goto(self.site + '/#d=' + day + '&p=%EA%B2%BD%EB%B3%B5%EA%B6%81.%EB%AA%A8%EB%A5%B4%EB%8A%94%EA%B3%B3', wait_until='networkidle')
        self.assertEqual(self.pg.input_value('#txt'), '경복궁')
        self.assertEqual(self.pg.input_value('#day'), day)

    def test_stamp_on_pasted_text(self):
        self.pg.fill('#day', '2026-12-28') if '2026-12-28' in self.pg.evaluate("fetch('/plan.json').then(r=>r.json()).then(d=>d.days)") else self.skipTest('예보 기간 밖')
        self.paste('첫날\n아침에 **창덕궁**은 꼭 가세요. <b>경복궁</b>도 좋습니다.\n성수동 산책')
        self.assertEqual(self.pg.locator('.stamp').count(), 1)
        self.assertIn('창덕궁은12월', self.pg.text_content('#ans'))
        self.assertIn('<b>경복궁</b>도', self.pg.text_content('#ans'))
        self.assertEqual(self.pg.locator('#ans .hit').all_inner_texts(), ['창덕궁', '경복궁', '성수동'])
        self.assertEqual(self.pg.evaluate("document.getElementById('scene').nextElementSibling.id"), 'res')
        self.paste('부산 해운대')
        self.assertFalse(self.pg.is_visible('#scene'))

    def test_wide_screen_nothing_overlaps(self):
        self.pg.set_viewport_size({'width': 1280, 'height': 720})
        for y in (0, 500, 900, 5000):
            self.pg.evaluate(f'scrollTo(0,{y})')
            o, c = (self.pg.locator(q).bounding_box() for q in ('.ask', '#callbox'))
            self.assertLess(abs(o['y'] - c['y']), 40)   # 두 칸이 같은 높이에서 시작
            a, b = (self.pg.locator(q).bounding_box() for q in ('#plan', '.links'))
            self.assertLessEqual(a['y'] + a['height'], b['y'], y)

    def test_no_pointless_move(self):
        d = data(); p = [x for x in d['places'] if x['n'] == '경복궁']
        i = next(k for k in range(1, 30) if p[0]['c'][k] == 0 and not home.better(p, k, home.best_day(d, p, k, True)) and dt.date.fromisoformat(d['days'][k]).weekday() < 5)
        self.pg.fill('#day', d['days'][i])
        self.paste('경복궁')
        self.assertIn('나은 날은 없습니다', self.pg.inner_text('#res'))
        self.assertEqual(self.pg.locator('#move').count(), 0)

    def test_long_answer_keeps_closed_lines(self):
        names = [p['n'] for p in json.load(open(os.path.join(self.tmp.name, 'plan.json'), encoding='utf-8'))['places']]
        self.paste('\n'.join(names))
        self.assertEqual(self.pg.locator('.paper p').count(), self.pg.locator('.paper p:has(.stamp)').count())

    def test_saved_plan_changes(self):
        self.paste('비밀메모 창덕궁과 경복궁')
        self.pg.click('#keep')
        self.assertNotIn('비밀메모', self.pg.evaluate('JSON.stringify(localStorage)'))
        self.pg.reload(wait_until='networkidle')
        self.assertIn('바뀐 것 없음', self.pg.inner_text('#saved'))
        self.pg.evaluate("""() => { const v = JSON.parse(localStorage['bumbim.plan']); v.p.forEach(o => { if (o.n === '창덕궁') { o.c = o.c ? 0 : 1; o.r += 9; } else o.r += 4; }); localStorage['bumbim.plan'] = JSON.stringify(v); }""")
        self.pg.reload(wait_until='networkidle')
        t = self.pg.inner_text('#saved')
        self.assertIn('바뀐 것 2개', t)      # 휴관 1, 집중률 9 차이 1. 4 차이는 알리지 않음
        self.assertIn('덜 몰림', t)
        self.pg.click('#saved button >> nth=0')
        self.assertEqual(self.pg.input_value('#txt'), '창덕궁, 경복궁')
        self.pg.click('#saved button >> nth=1')
        self.assertIsNone(self.pg.evaluate("localStorage.getItem('bumbim.plan')"))
        self.pg.evaluate("localStorage['bumbim.plan'] = '깨진 값'")
        self.pg.reload(wait_until='networkidle')
        self.assertFalse(self.pg.is_visible('#saved'))
        self.assertEqual(self.errs, [])

    def test_genrank_counts_per_place(self):
        a = json.load(open(os.path.join(APP, 'data', 'place_answers.json'), encoding='utf-8'))['places']
        s = json.load(open(os.path.join(APP, 'data', 'answers_closed.json'), encoding='utf-8'))
        fixed = [v for v in a.values() if v['right'] is not None]
        self.assertEqual((sum(v['n'] for v in fixed), sum(v['right'] for v in fixed)), (s['n_rec'], s['right']))   # 장소별 합 = 전체 집계
        self.paste('창덕궁, 성수동')
        self.assertIn(f"{a['창덕궁']['n']}번 추천하면서 쉬는 요일은 {a['창덕궁']['right']}번", self.pg.inner_text('#told'))
        self.assertEqual(self.pg.locator('.pm a[href^="https://www.genrank.com/ko-kr/e/"]').count(), 2)

    def test_calendar(self):
        self.paste('창덕궁')
        d = json.load(open(os.path.join(self.tmp.name, 'plan.json'), encoding='utf-8')); c = next(p for p in d['places'] if p['n'] == '창덕궁')['c']
        self.assertEqual(len(c), 30)
        self.assertEqual(self.pg.locator('.cal .d').count(), len(c))
        self.assertEqual(self.pg.locator('.cal .d.shut').count(), sum(c))
        k = c.index(1, 1)
        self.pg.click(f'[data-day="{k}"]')
        self.assertEqual(self.pg.input_value('#day'), d['days'][k])
        self.assertEqual(self.pg.locator('.stamp').count(), 1)
        self.assertEqual(self.pg.get_attribute(f'[data-day="{k}"]', 'aria-pressed'), 'true')

    def test_card_and_ask(self):
        self.ctx.grant_permissions(['clipboard-read', 'clipboard-write'])
        self.pg.evaluate("navigator.canShare = undefined")
        self.paste('비밀메모 창덕궁')
        with self.pg.expect_download() as dl:
            self.pg.click('#card')
        self.assertEqual(open(dl.value.path(), 'rb').read(4), b'\x89PNG')
        self.unfold(); self.pg.click('#ask')
        self.pg.wait_for_function("document.getElementById('ask').textContent === '복사했습니다'")
        t = self.pg.evaluate('navigator.clipboard.readText()')
        self.assertIn('창덕궁', t)
        self.assertNotIn('비밀메모', t)
        self.pg.evaluate("navigator.clipboard.writeText('경복궁 가세요')")
        self.pg.click('#paste')
        self.pg.wait_for_function("document.getElementById('txt').value === '경복궁 가세요'")
        self.assertIn('경복궁', self.pg.inner_text('#res'))
        self.assertEqual(self.errs, [])

    def test_failed_and_slow_data(self):
        p2 = self.ctx.new_page(); ok = []
        p2.route('**/plan.json', lambda r: r.continue_() if ok else r.fulfill(status=503))
        p2.goto(self.site + '/')
        p2.wait_for_selector('#retry')
        self.assertIn('받지 못했습니다', p2.inner_text('#net'))
        self.assertGreater(p2.locator('.stamp').count(), 0)   # 미리 만든 예시는 남아 있음
        p2.fill('#txt', '창덕궁'); p2.click('#plan button[type=submit]')
        self.assertIn('불러오지 못했습니다', p2.inner_text('#res'))
        ok.append(1); p2.click('#retry'); p2.wait_for_selector('.cal')
        self.assertFalse(p2.is_visible('#net'))
        self.assertIn('창덕궁', p2.inner_text('#res'))
        p3 = self.ctx.new_page(); held = []
        p3.route('**/plan.json', lambda r: held.append(r))
        p3.goto(self.site + '/'); p3.wait_for_selector('#net:not([hidden])', timeout=6000)
        self.assertIn('느려', p3.inner_text('#net'))
        held[0].continue_(); p3.wait_for_selector('#net', state='hidden')

    def test_ask_again_and_compare(self):
        """되묻기 → 새 답 붙여넣기 → 고친 곳과 또 틀린 곳. 창을 닫았다 열어도 이어지고 붙여 넣은 글은 저장하지 않는다."""
        self.ctx.grant_permissions(['clipboard-read', 'clipboard-write'])
        d = json.load(open(os.path.join(self.tmp.name, 'plan.json'), encoding='utf-8')); c = next(p for p in d['places'] if p['n'] == '창덕궁')['c']
        k = next(n for n, x in enumerate(c) if x == 1 and n > 1)
        clip = lambda t: self.pg.evaluate('t => navigator.clipboard.writeText(t)', t)
        clip('아무 답'); self.unfold(); self.pg.click('#newans')
        self.pg.wait_for_selector('#asked:not([hidden])')
        self.assertIn('먼저', self.pg.inner_text('#asked'))
        self.pg.fill('#day', d['days'][k]); self.paste('비밀메모 창덕궁과 덕수궁'); self.pg.click('#ask')
        self.pg.wait_for_function("localStorage.getItem('bumbim.ask')")
        self.assertNotIn('비밀메모', self.pg.evaluate('JSON.stringify(localStorage)'))
        self.unfold(); self.pg.click('#newans'); self.pg.wait_for_function("document.getElementById('asked').textContent.includes('아직 복사돼')")
        self.pg.reload(wait_until='networkidle')
        self.assertIn('창덕궁, 덕수궁', self.pg.inner_text('#saved'))
        y, m, day = map(int, d['days'][k].split('-'))
        clip(f'{m}월 {day}일 일정: <b>창덕궁</b>(매주 화요일 휴궁), 성수동'); self.pg.click('#saved button >> nth=0')
        self.pg.wait_for_selector('#fixed:not([hidden])')
        t = self.pg.inner_text('#fixed'); n = len(self.reqs)
        for x in ('AI가 덜 고쳤습니다', '2곳에서 1곳', '또 쉬는 날', '화요일에 쉰다고 적음', '틀리게 적은 곳: 창덕궁', '답에서 뺌'):
            self.assertIn(x, t)
        self.pg.click('#fixed button'); self.pg.wait_for_timeout(100)
        clip('덕수궁 돌담길과 성수동'); self.unfold(); self.pg.click('#newans')
        self.pg.wait_for_function("document.getElementById('fixed').textContent.includes('2 → 1 → 0')")
        self.assertIn('AI가 고쳤습니다', self.pg.inner_text('#fixed'))
        self.example(0)
        self.assertFalse(self.pg.is_visible('#fixed'))
        self.assertEqual((self.errs, self.reqs[n:]), ([], []))

    def test_two_weeks_of_real_answers(self):
        a = json.load(open(os.path.join(APP, 'data', 'again.json'), encoding='utf-8'))
        d = json.load(open(os.path.join(self.tmp.name, 'plan.json'), encoding='utf-8'))
        i = d['days'].index(self.pg.input_value('#day')); by = {p['n']: p for p in d['places']}
        shut = [sum(by[x['name']]['c'][i] == 1 for x in visit.find(a[k]['text'])) for k in ('old', 'new')]
        self.unfold(); self.pg.click('#weeks')
        self.assertIn('%d월 %d일 주 %d곳, %d월 %d일 주 %d곳이 쉽니다' % (*map(int, a['old']['week'].split('-')[1:]), shut[0], *map(int, a['new']['week'].split('-')[1:]), shut[1]), self.pg.inner_text('#fixed'))
        self.assertIn(a['old']['week'], self.pg.inner_text('#fixed'))
        self.assertIn(a['slug'], self.pg.get_attribute('#exnote a', 'href'))

    def test_question_table(self):
        """맨 위 표: 숫자가 저장한 답과 맞고, 날짜·질문·칸을 바꾸면 아래 결과까지 바뀐다."""
        d = json.load(open(os.path.join(self.tmp.name, 'plan.json'), encoding='utf-8')); n = len(self.reqs)
        q = next(x for x in d['qs'] if x['s'] == 'travel-attractions-best-general-2'); i = d['days'].index(self.pg.input_value('#day'))
        hit = lambda k: sum(any(d['places'][x]['c'][k] == 1 for x in a[2]) for a in q['a'])
        self.pg.select_option('#qsel', q['s'])
        self.assertIn(f'AI 답 {len(q["a"])}건 중 {hit(i)}건', self.pg.inner_text('#slips h2'))
        self.assertEqual(self.pg.locator('#slips .s').count(), len(q['a']))
        self.assertEqual(self.pg.locator('#slips .s.shut').count(), hit(i))
        self.pg.click(f'[data-day="{i + 1}"]')
        self.assertEqual(self.pg.locator('#slips .s.shut').count(), hit(i + 1))
        self.pg.click(f'.week [data-d="{i}"]')   # 주 단추로 되돌리면 달라진 문만 움직인다
        self.assertEqual(self.pg.input_value('#day'), d['days'][i])
        self.assertEqual(self.pg.locator('#slips .s.turn').count(), sum((any(d['places'][x]['c'][i] == 1 for x in a[2])) != (any(d['places'][x]['c'][i + 1] == 1 for x in a[2])) for a in q['a']))
        self.assertEqual(self.pg.get_attribute(f'.week [data-d="{i}"]', 'aria-pressed'), 'true')
        a = q['a'][0]; self.unfold(); self.pg.click(f'[data-slip="{a[0]}-{a[1]}"]')
        self.assertEqual(sorted(self.pg.input_value('#txt').split('\n')), sorted(d['places'][x]['n'] for x in a[2]))
        self.assertIn(q['s'], self.pg.get_attribute('#exnote a', 'href'))
        self.assertEqual((self.sent(n), self.errs), ([], []))

    def test_new_week_notice(self):
        """지난번 고른 질문을 기억하고, 새 측정 주가 들어왔을 때만 알린다."""
        self.pg.select_option('#qsel', 'travel-attractions-best-general-2'); self.pg.reload(wait_until='networkidle')
        self.assertEqual(self.pg.input_value('#qsel'), 'travel-attractions-best-general-2')
        self.assertFalse(self.pg.is_visible('#saved'))
        self.pg.evaluate("localStorage['bumbim.q'] = JSON.stringify({s: 'travel-attractions-best-general-2', w: '2026-12-01'})"); self.pg.reload(wait_until='networkidle')
        self.assertIn('새 답이 들어왔습니다', self.pg.inner_text('#saved'))
        self.pg.reload(wait_until='networkidle'); self.assertFalse(self.pg.is_visible('#saved'))
        self.pg.goto('about:blank'); self.pg.goto(self.site + '/#q=cultural-best-general-8', wait_until='networkidle')
        self.assertEqual(self.pg.input_value('#qsel'), 'cultural-best-general-8')

    def test_doors(self):
        """문은 그 질문의 답에 많이 나온 곳이고, 두드리면 그곳에서 전화가 와 쉬는지와 가장 가까운 여는 날을 말한다. 문마다 GenRank.com 링크가 있다."""
        d = json.load(open(os.path.join(self.tmp.name, 'plan.json'), encoding='utf-8')); n = len(self.reqs)
        for s in ('cultural-best-general-9', 'travel-attractions-best-general-2', d['qs'][-1]['s']):
            self.pg.select_option('#qsel', s); q = next(x for x in d['qs'] if x['s'] == s); i = d['days'].index(self.pg.input_value('#day'))
            ls, c = home.door_list(d, q)
            self.assertEqual([int(x.get_attribute('data-p')) for x in self.pg.locator('.door').all()], ls)
            self.assertEqual(self.pg.locator('.door.shut').count(), sum(d['places'][x]['c'][i] == 1 for x in ls))
            for x in ls:
                self.pg.click(f'.door[data-p="{x}"]'); p = d['places'][x]; self.pg.click('[data-c=read]'); t = self.pg.inner_text('.said')
                self.assertEqual(t.split('\n'), home.call_lines(p, [D.fromisoformat(z) for z in d['days']], i, d['weeks']))
                self.assertEqual('에는 쉬어요' in t, p['c'][i] == 1); self.assertEqual(p['g'], self.pg.get_attribute(f'.door[data-p="{x}"] + a', 'href')); self.pg.click('[data-c=end]')
        self.pg.select_option('#qsel', 'cultural-best-general-9'); self.pg.click('.door.shut >> nth=0')
        x = int(self.pg.get_attribute('.door.on', 'data-p')); self.pg.click('[data-c=read]'); self.pg.click('#callbox [data-d]')   # 가장 가까운 여는 날로
        j = d['days'].index(self.pg.input_value('#day')); self.assertGreater(j, i)
        self.assertEqual([d['places'][x]['c'][k] for k in range(i, j + 1)], [1] * (j - i) + [0])
        self.assertFalse(self.pg.locator('.call.full').count())
        self.assertIn('에는 문 열어요', self.pg.text_content('.said'))
        self.assertEqual((self.sent(n), self.errs), ([], []))

    def test_call_same_as_js(self):
        """98곳 × 30일의 전화 문장을 파이썬과 call.js 가 똑같이 만든다."""
        d = data(); days = [D.fromisoformat(x) for x in d['days']]; f = os.path.join(self.tmp.name, 'call.json'); json.dump(d, open(f, 'w', encoding='utf-8'), ensure_ascii=False)
        code = "const c=require(process.argv[1]),d=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));console.log(JSON.stringify(d.places.map(p=>d.days.map((x,i)=>c.lines(p,d.days,i,d.weeks)))))"
        out = subprocess.run(['node', '-e', code, os.path.join(APP, 'static', 'call.js'), f], capture_output=True, text=True, encoding='utf-8', check=True).stdout
        self.assertEqual(json.loads(out), [[home.call_lines(p, days, i, d['weeks']) for i in range(30)] for p in d['places']])

    def test_call_speaks_line_by_line(self):
        """받으면 한 문장씩 말하고, 끊으면 멈춘다. 한국어 목소리가 없으면 글로 보여 준다."""
        fake = """(() => { window.said = []; const v = [{lang: LANG}]; window.SpeechSynthesisUtterance = function (t) { this.text = t; };
          Object.defineProperty(window, 'speechSynthesis', {value: {getVoices: () => v, cancel() { window.cut = (window.cut || 0) + 1; }, speak(u) { said.push(u.text); window.last = u; }}}); })()"""
        for lang, n in (('ko-KR', 1), ('en-US', 0)):
            pg = self.b.new_page(viewport={'width': 390, 'height': 844}); pg.add_init_script(fake.replace('LANG', json.dumps(lang))); pg.goto(self.site + '/', wait_until='networkidle')
            pg.click('[data-c=take]'); self.assertTrue(pg.locator('.call.full[role=dialog]').count())
            self.assertEqual(len(pg.evaluate('said')), n)
            if n:
                self.assertEqual(pg.locator('.said .on').count(), 1); pg.evaluate('last.onend()'); self.assertEqual((pg.locator('.said .on').count(), len(pg.evaluate('said'))), (2, 2))
                pg.keyboard.press('Escape'); pg.evaluate('last.onend()'); self.assertEqual(len(pg.evaluate('said')), 2)
                self.assertFalse(pg.locator('.call.full').count()); self.assertEqual(pg.evaluate("document.activeElement.dataset.c"), 'take')
            else:
                self.assertEqual(pg.locator('.said .on').count(), pg.locator('.said li').count())
            pg.close()

    def test_call_page_for_family(self):
        """가족이 받는 주소: 제목에 장소 이름, 날짜는 # 뒤. 지난 날짜면 알린다. 전날 저녁 8시 알림과 보내기."""
        pg = self.b.new_page(viewport={'width': 390, 'height': 844}); errs = []; pg.on('pageerror', lambda x: errs.append(str(x)))
        d = json.load(open(os.path.join(self.tmp.name, 'plan.json'), encoding='utf-8')); p = next(x for x in d['places'] if x['n'] == '창덕궁'); u = p['l']
        i = next(k for k in range(1, 30) if p['c'][k] == 1)
        pg.goto(u + '#d=' + d['days'][i], wait_until='networkidle'); self.assertEqual(pg.title(), '창덕궁한테서 전화가 왔어요 | 붐빔예보')
        pg.click('[data-c=read]'); self.assertIn('에는 쉬어요', pg.inner_text('.said')); self.assertFalse(pg.is_visible('#late'))
        with pg.expect_download() as f:
            pg.click('[data-c=later]')
        t = unfold(f); j = next(k for k in range(i + 1, 30) if p['c'][k] == 0)
        self.assertIn('DTSTART;VALUE=DATE:' + d['days'][j].replace('-', ''), t); self.assertIn('TRIGGER:-PT4H', t); self.assertIn('#d=' + d['days'][j], t)
        pg.evaluate("Object.defineProperty(navigator, 'share', {value: v => { window.sent = v; return Promise.resolve(); }, configurable: true})"); pg.click('[data-c=share]')
        self.assertEqual(pg.evaluate('sent.url'), u + '#d=' + d['days'][i]); self.assertIn('창덕궁', pg.evaluate('sent.title'))
        pg.goto('about:blank'); pg.goto(u + '#d=2020-01-01', wait_until='networkidle'); self.assertIn('지난 날입니다', pg.inner_text('#late'))
        self.assertEqual(errs, []); pg.close()

    def test_first_day_and_new_answers(self):
        """처음 날짜는 열흘 안의 새해 첫날이나 설날, 없으면 월요일. 새 답 날짜는 캘린더에 담긴다."""
        mk = lambda a: {'days': [(a + dt.timedelta(days=k)).isoformat() for k in range(30)]}
        for a, want in ((D(2026, 12, 23), '2027-01-01'), (D(2026, 12, 15), '2026-12-21'), (D(2027, 1, 1), '2027-01-04'), (D(2027, 1, 10), '2027-01-11'), (D(2027, 1, 11), '2027-02-07'), (D(2027, 2, 1), '2027-02-07'), (D(2027, 2, 7), '2027-02-08')):
            v = mk(a); self.assertEqual(v['days'][home.first_day(v)], want)
        d = json.load(open(os.path.join(self.tmp.name, 'plan.json'), encoding='utf-8')); q = next(x for x in d['qs'] if x['s'] == self.pg.input_value('#qsel'))
        self.assertEqual(self.pg.inner_text('#fresh'), home.fresh_text(d, q))
        with self.pg.expect_download() as f:
            self.pg.click('#next')
        t = unfold(f)
        self.assertIn('DTSTART;VALUE=DATE:' + (dt.date.fromisoformat(d['wk'][-1]) + dt.timedelta(days=7)).strftime('%Y%m%d'), t); self.assertIn('#q=' + q['s'], t)

    def test_new_year_numbers(self):
        """첫 화면의 '모두'와 '0건'이 저장한 답과 맞는다."""
        an = json.load(open(os.path.join(APP, 'data', 'answers_closed.json'), encoding='utf-8')); ny = an['newyear']['mus']; sl = json.load(open(os.path.join(APP, 'data', 'slips.json'), encoding='utf-8'))
        rows = [a for s in ('cultural-best-general-8', 'cultural-best-general-9') for a in sl['q'][s]['a']]
        if sl['weeks'] == an['weeks']:   # 새 측정 주가 오면 표만 먼저 바뀐다
            self.assertEqual((ny['n'], ny['shut']), (len(rows), sum(any(closed(x, D(2027, 1, 1)) for x in a[2]) for a in rows)))
            sd = an['seollal']['mus']; self.assertEqual((sd['n'], sd['shut']), (len(rows), sum(any(closed(x, D.fromisoformat(visit.SEOLLAL)) for x in a[2]) for a in rows)))
        t = self.pg.inner_text('.hook'); d = json.load(open(os.path.join(self.tmp.name, 'plan.json'), encoding='utf-8'))
        v = ny if d['days'][0] <= '2027-01-01' else an['seollal']['mus']; self.assertIn(f"{v['n']}건 모두" if v['n'] == v['shut'] else f"{v['n']}건 중 {v['shut']}건", t); self.assertIn(f"{v['told']}건", t)

    def test_hook_follows_the_calendar(self):
        """첫 문장: 1월 1일까지는 1월 1일, 그 뒤에는 설날, 설날이 지나면 지난 일로 적는다."""
        st = {'newyear': {'mus': {'n': 48, 'shut': 48, 'told': 0}}, 'seollal': {'mus': {'n': 48, 'shut': 47, 'told': 0}}}
        for day, yes, no in ((D(2027, 1, 1), '48건 모두에 1월 1일 쉬는 곳이 있고', '설날'), (D(2027, 1, 2), '48건 중 47건에 설날(2월 7일) 쉬는 곳이 있고', '1월 1일'), (D(2027, 2, 7), '쉬는 곳이 있고', '쉰 곳'), (D(2027, 2, 8), '설날(2월 7일) 쉰 곳이 있었고', '쉬는 곳')):
            h = home.hook_html('http://x', st, day); self.assertIn(yes, h); self.assertNotIn(no, h)

    def test_no_errors(self):
        self.example(2)
        self.pg.wait_for_timeout(200)
        self.assertEqual(self.errs, [])


if __name__ == '__main__':
    unittest.main()
