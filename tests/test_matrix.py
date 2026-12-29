"""기기·브라우저·앱마다 흔히 나는 오류를 한 건씩 시험한다(네트워크 없음, dist 를 직접 연다).
묶음: 붙여넣기, 주소, 목소리, 보내기·담기, 받기 실패, 날짜·시간대, 저장소, 화면 폭, 다른 엔진, 문서.
python -m unittest tests.test_matrix            모두
python -m unittest tests.test_matrix.SpeechCase 한 묶음"""
import datetime as dt
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unicodedata
import unittest
import urllib.parse
from functools import partial
from http.server import ThreadingHTTPServer

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import home  # noqa: E402
from tests.test_plan import Quiet, needs_data  # noqa: E402

Q = urllib.parse.quote
NFD = lambda t: unicodedata.normalize('NFD', t)


def cases(cls, group, rows, run):
    """rows 의 한 줄마다 시험 하나."""
    for n, (name, *arg) in enumerate(rows):
        def test(self, arg=arg):
            run(self, *arg)
        test.__doc__ = f'{group}: {name}'
        setattr(cls, f'test_{group}_{n:02d}', test)


class Site(unittest.TestCase):
    engine = 'chromium'
    opts = {}

    @classmethod
    def setUpClass(cls):
        if cls.__name__ in ('Site', 'EngineBase'):
            raise unittest.SkipTest('바탕')
        from playwright.sync_api import sync_playwright
        cls.tmp = tempfile.TemporaryDirectory(); cls.dist = cls.tmp.name
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), partial(Quiet, directory=cls.dist)); cls.site = f'http://localhost:{cls.srv.server_port}'
        r = subprocess.run([sys.executable, '-X', 'utf8', 'build.py'], cwd=APP, capture_output=True, encoding='utf-8',
                           env={**os.environ, 'SITE_URL': cls.site, 'BUMBIM_DIST': cls.dist, 'BUMBIM_DATA': os.path.join(APP, 'data')})
        assert r.returncode == 0, r.stderr
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start(); cls.b = getattr(cls.pw, cls.engine).launch()
        cls.d = json.load(open(os.path.join(cls.dist, 'plan.json'), encoding='utf-8'))
        cls.p = next(x for x in cls.d['places'] if x['n'] == '창덕궁'); cls.off = next(k for k in range(2, 30) if cls.p['c'][k] == 1)
        cls.day = cls.d['days'][cls.off]; cls.call = '/call/' + Q('창덕궁') + '/'

    @classmethod
    def tearDownClass(cls):
        cls.b.close(); cls.pw.stop(); cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def open(self, path='/', init=None, route=None, wait='networkidle', now=None, **kw):
        o = {'viewport': {'width': 390, 'height': 844}, 'accept_downloads': True, **self.opts, **kw}
        c = self.b.new_context(**o); self.addCleanup(c.close); pg = c.new_page(); self.errs = []
        pg.on('pageerror', lambda x: self.errs.append(str(x)))
        pg.route('**://cdn.jsdelivr.net/**', lambda r: r.abort())   # 글꼴은 이 시험과 상관없다
        if now:
            pg.clock.set_fixed_time(now)
        if init:
            pg.add_init_script(init)
        if route:
            pg.route(*route)
        pg.goto(self.site + path, wait_until=wait); return pg

    def tearDown(self):
        self.assertEqual(getattr(self, 'errs', []), [], '화면 오류')

    def names(self, pg):
        return pg.evaluate("[...document.querySelectorAll('#res .plan .pn b')].map(x => x.textContent)")


# ── 붙여넣기 ──
@needs_data
class PasteCase(Site):
    pg0 = None

    def paste(self, text, want):
        if PasteCase.pg0 is None:
            c = self.b.new_context(viewport={'width': 390, 'height': 844}); PasteCase.pg0 = c.new_page(); PasteCase.er = []
            PasteCase.pg0.on('pageerror', lambda x: PasteCase.er.append(str(x))); PasteCase.pg0.goto(self.site + '/', wait_until='networkidle')
        pg = PasteCase.pg0; self.errs = PasteCase.er
        pg.evaluate("t => { document.getElementById('txt').value = t; }", text)
        t0 = dt.datetime.now(); pg.click('#plan button[type=submit]'); self.assertLess((dt.datetime.now() - t0).total_seconds(), 4)
        if isinstance(want, str):
            self.assertIn(want, pg.inner_text('#res')); self.assertFalse(pg.is_visible('#ics'))
        else:
            self.assertEqual(self.names(pg), want)
        self.assertIsNone(pg.evaluate('window.hacked || null')); self.assertEqual(pg.locator('#res img, #ans img, #ans script').count(), 0)


K, C = ['경복궁'], ['경복궁', '창덕궁']
NO, EMPTY = '아는 장소를 찾지 못했습니다', '붙여 넣은 글이 없습니다'
cases(PasteCase, 'paste', [
    ('이름 하나', '경복궁', K), ('맥에서 복사해 자모로 풀린 글', NFD('경복궁과 창덕궁'), C), ('보이지 않는 글자(ZWSP)', '경\u200b복\u200b궁', K), ('ZWJ·ZWNJ', '경\u200d복\u200c궁', K),
    ('맨 앞 BOM', '\ufeff경복궁', K), ('부드러운 하이픈', '경복\u00ad궁', K), ('단어 결합자', '경복\u2060궁', K), ('줄바꿈 없는 공백', '국립\u00a0중앙\u00a0박물관', ['국립중앙박물관']),
    ('전각 공백', '국립\u3000중앙\u3000박물관', ['국립중앙박물관']), ('탭', '경복궁\t창덕궁', C), ('윈도 줄바꿈', '경복궁\r\n창덕궁', C), ('줄 구분 문자', '경복궁\u2028창덕궁', C),
    ('이모지', '🏯경복궁🏯 👉 창덕궁👨‍👩‍👧', C), ('굵은 글씨 표시', '**경복궁**과 __창덕궁__', C), ('제목 표시', '# 경복궁\n## 창덕궁', C), ('코드 표시', '`경복궁`', K),
    ('마크다운 링크', '[경복궁](https://a.b/c?d=e&f=g)', K), ('표', '| 장소 | 쉬는 날 |\n|---|---|\n| 경복궁 | 화 |\n| 창덕궁 | 월 |', C), ('HTML 태그', '<b>경복궁</b><br>창덕궁', C),
    ('스크립트 태그', '<script>window.hacked=1</script>경복궁', K), ('그림 태그 공격', '"><img src=x onerror="window.hacked=1">경복궁', K), ('SVG 공격', '<svg onload=window.hacked=1>경복궁', K),
    ('닫는 textarea', '</textarea><script>window.hacked=1</script>경복궁', K), ('템플릿 문자', '${window.hacked=1}{{constructor}}경복궁', K), ('예약어', '__proto__ constructor toString 경복궁', K),
    ('퍼센트 부호', '100% %E0%A4%A 경복궁', K), ('같은 곳을 여러 번', '경복궁 경복궁, 경복궁', K), ('소문자 영문 이름', 'ddp', ['DDP']), ('역 이름은 장소가 아님', '경복궁역 3번 출구', NO),
    ('조사 여러 가지', '경복궁은 좋고 창덕궁에서는 쉬며', C), ('따옴표·괄호', '「경복궁」(창덕궁)', C), ('영어로 받은 답', 'Gyeongbokgung Palace, Changdeokgung', NO), ('일본어 답', '景福宮と昌徳宮', NO), ('중국어 답', '景福宫和昌德宫', NO),
    ('오른쪽에서 쓰는 글자와 섞임', 'قصر 경복궁 \u202e창덕궁\u202c', C), ('빈 글', '', EMPTY), ('빈칸만', ' \n\t\u3000 ', EMPTY), ('보이지 않는 글자만', '\u200b\ufeff', EMPTY), ('숫자만', '12345', NO), ('다른 지역', '부산 해운대와 제주 올레길', NO),
    ('아주 긴 글 끝의 이름', '가나다 ' * 5000 + '경복궁', K), ('괄호가 수천 개', '(' * 8000 + '경복궁' + ')' * 8000, K), ('별표가 수천 개', '*' * 15000 + '경복궁', K), ('띄어쓰기 없는 긴 글', '하' * 19000 + ' 경복궁', K), ('줄이 수천 개', '\n' * 9000 + '경복궁', K),
], PasteCase.paste)


# ── 주소의 # 뒤 ──
@needs_data
class HashCase(Site):
    def home_hash(self, h, want):
        h = h.replace('DAY', self.day); pg = self.open('/' + h)
        if want is None:
            self.assertFalse('받은 일정' in pg.inner_text('#who')); self.assertTrue(pg.is_visible('#callbox'))
        elif isinstance(want, str):
            self.assertEqual(pg.input_value('#qsel'), want)
        else:
            self.assertEqual(self.names(pg), want); self.assertEqual(pg.input_value('#day'), self.day)

    def call_hash(self, h, late):
        pg = self.open(self.call + h.replace('DAY', self.day)); self.assertEqual(pg.is_visible('#late'), late)
        self.assertNotRegex(pg.inner_text('body'), r'NaN|undefined|null'); pg.click('[data-c=read]'); self.assertIn('창덕궁이에요', pg.inner_text('.said'))
        if not late and 'DAY' in h:
            self.assertIn(f'{int(self.day[5:7])}월 {int(self.day[8:])}일', pg.inner_text('.cd'))

    def test_change_while_open(self):
        """주소: 열려 있는 화면에서 다른 전화 링크를 누름"""
        pg = self.open(self.call + '#d=' + self.day); j = self.off + 1
        pg.evaluate('d => { location.hash = "d=" + d; }', self.d['days'][j]); pg.wait_for_function('t => document.querySelector(".cd").textContent.includes(t)', arg=f'{int(self.d["days"][j][8:])}일')
        self.assertIn('문 열어요', pg.text_content('.said'))

    def test_home_change_while_open(self):
        """주소: 첫 화면이 열린 채 일정 링크를 누름"""
        pg = self.open('/'); pg.evaluate('h => { location.hash = h; }', f'd={self.day}&p={Q("종묘")}'); pg.wait_for_function("document.getElementById('who').textContent === '받은 일정'"); self.assertEqual(self.names(pg), ['종묘'])


E_, E2 = Q('경복궁'), Q('창덕궁')
cases(HashCase, 'home', [
    ('인코딩한 한글', f'#d=DAY&p={E_}.{E2}', C), ('인코딩하지 않은 한글', '#d=DAY&p=경복궁.창덕궁', C), ('자모로 풀린 한글', '#d=DAY&p=' + Q(NFD('경복궁')), K), ('두 번 인코딩됨', '#d=DAY&p=' + Q(E_), K),
    ('앱이 붙인 꼬리표', f'#d=DAY&p={E_}&utm_source=kakaotalk', K), ('순서가 바뀜', f'#p={E_}&d=DAY', K), ('마침표도 인코딩됨', f'#d=DAY&p={E_}%2E{E2}', C), ('모르는 이름이 섞임', f'#d=DAY&p={E_}.없는곳', K),
    ('장소 없음', '#d=DAY&p=', None), ('날짜 없음', f'#p={E_}', None), ('날짜 모양이 틀림', f'#d=20270101&p={E_}', None), ('잘린 한글 인코딩', '#d=DAY&p=%E0%A4%A', None), ('태그가 든 주소', '#d=DAY&p=<img src=x onerror=alert(1)>', None),
    ('질문', '#q=cultural-best-general-8', 'cultural-best-general-8'), ('질문과 꼬리표', '#q=cultural-best-general-8&fbclid=abc', 'cultural-best-general-8'), ('없는 질문', '#q=nope', None), ('경로를 거스르는 질문', '#q=../../etc', None),
    ('글자 강조 링크', '#:~:text=서울', None), ('# 하나', '#', None), ('아주 긴 주소', '#d=DAY&p=' + '가' * 6000, None),
], HashCase.home_hash)
cases(HashCase, 'call', [
    ('날짜 있음', '#d=DAY', False), ('날짜 없음', '', False), ('꼬리표', '#d=DAY&utm_source=kakaotalk', False), ('뒤에 마침표', '#d=DAY.', False), ('등호가 인코딩되지 않은 빈 값', '#d=', False),
    ('지난 날', '#d=2020-01-01', True), ('30일 밖', '#d=2099-01-01', True), ('없는 날짜', '#d=2027-02-31', True), ('글자', '#d=내일', False), ('태그', '#d=<script>', False), ('? 뒤 꼬리표', '?fbclid=1#d=DAY', False),
], HashCase.call_hash)


# ── 목소리 ──
VOICE = """(() => { window.said = []; window.cuts = 0; const o = OPT; const s = {speaking: false, pending: false, paused: !!o.paused, resume() { this.paused = false; window.resumed = 1; },
  getVoices() { if (o.vthrow) throw new Error('x'); return o.voices === null ? null : (o.voices || []).map(l => ({lang: l, name: l})); },
  cancel() { window.cuts++; this.speaking = false; window.cutAt = performance.now(); const u = window.last; if (u && u.onerror) setTimeout(() => u.onerror({error: 'interrupted'}), 0); },
  speak(u) { if (o.sthrow) throw new Error('x'); if (window.cutAt && performance.now() - window.cutAt < 100) { window.lost = 1; return; } said.push(u.text); window.last = u; this.speaking = true; window.active = navigator.userActivation ? navigator.userActivation.isActive : true;
    if (o.err) setTimeout(() => u.onerror(o.err === 1 ? undefined : {error: o.err}), 5); else if (!o.mute) setTimeout(() => { this.speaking = false; u.onend(); }, o.ms || 5); }};
  Object.defineProperty(window, 'speechSynthesis', {value: o.none ? undefined : s, configurable: true}); if (o.noU) window.SpeechSynthesisUtterance = undefined; else window.SpeechSynthesisUtterance = function (t) { this.text = t; }; })()"""


@needs_data
class SpeechCase(Site):
    def ring(self, **o):
        pg = self.open(self.call + '#d=' + self.day, init=VOICE.replace('OPT', json.dumps(o))); pg.click('[data-c=take]'); return pg

    def speaks(self, o, spoken, note):
        pg = self.ring(**o); n = pg.locator('.said li').count()
        pg.wait_for_function('n => document.querySelectorAll(".said .on").length === n', arg=n); pg.wait_for_timeout(30)
        self.assertEqual(len(pg.evaluate('said')), n if spoken else (1 if o.get('err') else 0)); self.assertEqual(pg.locator('.cv').count(), int(note)); self.assertTrue(pg.is_visible('[data-c=share]'))

    def test_take_again_after_hang_up(self):
        """목소리: 끊고 바로 다시 받아도 첫 문장이 사라지지 않는다(아이폰·파이어폭스 cancel 버그)"""
        pg = self.ring(voices=['ko-KR'], mute=1); pg.evaluate("document.querySelector('[data-c=end]').click(); document.querySelector('[data-c=take]').click()")
        pg.wait_for_timeout(500); self.assertEqual(pg.locator('.said .on').count(), 1); self.assertEqual(pg.locator('.cv').count(), 0)

    def test_first_words_inside_tap(self):
        """목소리: 처음 말하기는 누른 순간 안에서 부른다(아이폰 규칙)"""
        pg = self.ring(voices=['ko-KR'], mute=1); self.assertEqual((pg.evaluate('said.length'), pg.evaluate('cuts'), pg.evaluate('active')), (1, 0, True))

    def test_hang_up_stops(self):
        """목소리: 끊으면 다음 문장으로 가지 않고 안내도 뜨지 않는다"""
        pg = self.ring(voices=['ko-KR'], mute=1); pg.click('[data-c=end]'); pg.evaluate('last.onend()'); pg.wait_for_timeout(60); self.assertEqual((pg.evaluate('said.length'), pg.evaluate('cuts')), (1, 1)); self.assertEqual(pg.locator('.cv').count(), 0)

    def test_no_end_signal(self):
        """목소리: 끝났다는 신호가 없어도 다음 문장으로 넘어간다"""
        pg = self.open(self.call, init=VOICE.replace('OPT', '{"voices":["ko-KR"],"mute":1}')); pg.clock.install(); pg.reload(wait_until='networkidle'); pg.click('[data-c=take]'); pg.clock.run_for(9000); self.assertGreaterEqual(pg.evaluate('said.length'), 2)

    def test_double_end(self):
        """목소리: 끝 신호가 두 번 와도 문장을 건너뛰지 않는다"""
        pg = self.ring(voices=['ko-KR'], mute=1); pg.evaluate('(() => { const u = last; u.onend(); u.onend(); })()'); self.assertEqual(pg.evaluate('said.length'), 2)

    def test_leave_page(self):
        """목소리: 화면을 떠나면 멈춘다"""
        pg = self.ring(voices=['ko-KR'], mute=1); pg.evaluate("dispatchEvent(new Event('pagehide'))"); self.assertEqual(pg.evaluate('cuts'), 1)

    def test_paused(self):
        """목소리: 멈춰 있던 엔진은 깨워서 말한다(안드로이드)"""
        pg = self.ring(voices=['ko-KR'], paused=1); self.assertEqual(pg.evaluate('window.resumed'), 1)

    def test_vibrate_blocked(self):
        """진동: 막혀 있거나 오류를 내도 전화는 온다"""
        pg = self.open('/', init="Object.defineProperty(navigator, 'vibrate', {value() { throw new Error('no'); }})"); pg.click('.door >> nth=1'); self.assertTrue(pg.locator('.call.full').count())


cases(SpeechCase, 'voice', [
    ('한국어 목소리', {'voices': ['en-US', 'ko-KR']}, True, False), ('안드로이드식 ko_KR', {'voices': ['ko_KR']}, True, False), ('ko 만 적힘', {'voices': ['ko']}, True, False), ('목록이 아직 빔(크롬 첫 호출)', {'voices': []}, True, False), ('목록이 null', {'voices': None}, True, False),
    ('한국어 없음', {'voices': ['en-US', 'ja-JP']}, False, True), ('기능 없음(안드로이드 웹뷰)', {'none': 1}, False, True), ('발화 객체 없음', {'voices': ['ko-KR'], 'noU': 1}, False, True), ('목록에서 오류', {'vthrow': 1}, False, True), ('말하기에서 오류', {'voices': ['ko-KR'], 'sthrow': 1}, False, True),
    ('허락되지 않음', {'voices': ['ko-KR'], 'err': 'not-allowed'}, False, True), ('합성 실패', {'voices': ['ko-KR'], 'err': 'synthesis-failed'}, False, True), ('네트워크 목소리 끊김', {'voices': ['ko-KR'], 'err': 'network'}, False, True), ('이유 없는 오류', {'voices': ['ko-KR'], 'err': 1}, False, True),
], SpeechCase.speaks)


# ── 보내기·담기·앱 안 브라우저 ──
UA = {'kakao_a': 'Mozilla/5.0 (Linux; Android 14; SM-S918N; wv) AppleWebKit/537.36 Chrome/130 Mobile Safari/537.36;KAKAOTALK 2610900', 'kakao_i': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 KAKAOTALK 11.0.0',
      'naver': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 NAVER(inapp; search; 1)', 'insta': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Instagram 350.0', 'line': 'Mozilla/5.0 (Linux; Android 14) Chrome/130 Mobile Line/14.0', 'fb': 'Mozilla/5.0 (iPhone) AppleWebKit/605 [FBAN/FBIOS;FBAV/480]'}


@needs_data
class SendCase(Site):
    def talk(self, init=None, **kw):
        pg = self.open(self.call + '#d=' + self.day, init=init, **kw); pg.click('[data-c=read]'); return pg

    def share(self, share, clip, exec_ok, want):
        init = ("Object.defineProperty(navigator, 'share', {configurable: true, value: %s});" % share) + "Object.defineProperty(navigator, 'clipboard', {configurable: true, value: %s});" % clip + 'document.execCommand = () => { window.old = 1; return %s; };' % json.dumps(exec_ok)
        pg = self.talk(init); pg.click('[data-c=share]'); pg.wait_for_timeout(120); self.assertEqual(pg.inner_text('[data-c=share]'), want); self.assertEqual(pg.locator('textarea').count(), 0)

    def inapp(self, ua, want):
        pg = self.talk(user_agent=UA[ua]); went = []; pg.on('request', lambda r: went.append(r.url)); pg.click('[data-c=later]'); pg.wait_for_timeout(150); self.assertIn(want, pg.inner_text('[data-c=later]')); self.assertTrue(pg.is_visible('.said'))

    def test_ics_rules(self):
        """캘린더: 줄 길이 75바이트, 줄 끝 CRLF, 한글이 중간에 깨지지 않음, 다시 이으면 원래 주소"""
        pg = self.talk()
        with pg.expect_download() as f:
            pg.click('[data-c=later]')
        raw = open(f.value.path(), 'rb').read(); self.assertTrue(all(len(x) <= 75 for x in raw.split(b'\r\n'))); self.assertNotIn(b'\n', raw.replace(b'\r\n', b''))
        t = raw.decode('utf-8').replace('\r\n ', ''); self.assertIn('URL:' + self.p['l'] + '#d=', t); self.assertEqual(t.count('BEGIN:'), t.count('END:')); self.assertTrue(f.value.suggested_filename.endswith('.ics'))

    def test_ics_node(self):
        """캘린더: 윤년·연말의 다음 날, 특수문자"""
        code = "const c=require(process.argv[1]);console.log(JSON.stringify([['2028-02-28'],['2028-02-29'],['2026-12-31'],['2027-02-28']].map(x=>c.ics(x[0],'가,나;다\\\\라\\n마','','u','S'))))"
        o = json.loads(subprocess.run(['node', '-e', code, os.path.join(APP, 'static', 'call.js')], capture_output=True, encoding='utf-8', check=True).stdout)
        self.assertEqual([re.search(r'DTEND;VALUE=DATE:(\d+)', x)[1] for x in o], ['20280229', '20280301', '20270101', '20270301']); self.assertIn('SUMMARY:가\\,나\\;다\\\\라\\n마', o[0])

    def test_feed(self):
        """캘린더: 주말 예보 구독 파일도 같은 규격"""
        raw = open(os.path.join(self.dist, 'feed.ics'), 'rb').read(); self.assertTrue(all(len(x) <= 75 for x in raw.split(b'\r\n'))); raw.decode('utf-8'); self.assertEqual(raw.count(b'BEGIN:VEVENT'), raw.count(b'END:VEVENT')); u = re.findall(rb'UID:(\S+)', raw); self.assertEqual(len(u), len(set(u)))

    def test_kakao_listen_outside(self):
        """카카오톡: 목소리가 없으면 기본 브라우저에서 듣는 단추가 나온다"""
        pg = self.open(self.call, init=VOICE.replace('OPT', '{"none":1}'), user_agent=UA['kakao_a']); pg.click('[data-c=take]'); self.assertTrue(pg.is_visible('[data-c=out]'))

    def test_home_buttons_without_clipboard(self):
        """보내기: 첫 화면의 일정 보내기도 클립보드가 없는 곳에서 죽지 않는다"""
        pg = self.open('/', init="Object.defineProperty(navigator,'share',{value:undefined});Object.defineProperty(navigator,'clipboard',{value:undefined});document.execCommand=()=>true;"); pg.click('#share'); pg.wait_for_timeout(100); self.assertEqual(pg.inner_text('#share'), '복사했습니다')
        pg.evaluate("document.querySelector('#again').open = true"); pg.click('#ask'); pg.wait_for_timeout(100); self.assertEqual(pg.inner_text('#ask'), '복사했습니다'); pg.click('#paste'); self.assertIn('직접 붙여', pg.inner_text('#net'))

    def test_double_tap(self):
        """보내기: 단추를 빠르게 여러 번 눌러도 오류가 없다"""
        pg = self.open('/')
        for n in (0, 1, 5):
            pg.dblclick(f'.door >> nth={n}'); self.assertTrue(pg.locator('.call.full').count(), '두 번째 누름이 전화를 끊음'); pg.wait_for_timeout(60); pg.keyboard.press('Escape'); pg.wait_for_function("!document.querySelector('.call.full') && !history.state")
        self.assertFalse(pg.locator('.call.full').count()); self.assertEqual(pg.url.split('#')[0], self.site + '/')

    def test_tap_blank_then_escape(self):
        """통화 화면의 빈 곳을 눌러도 초점이 밖으로 나가지 않고 Esc 로 끊긴다"""
        pg = self.open('/'); pg.click('.door >> nth=1'); pg.wait_for_timeout(420); pg.mouse.click(20, 300); pg.keyboard.press('Tab'); self.assertTrue(pg.evaluate("!!document.activeElement.closest('.call')")); pg.mouse.click(20, 300); pg.keyboard.press('Escape'); pg.wait_for_function("!document.querySelector('.call.full')")

    def test_back_button_hangs_up(self):
        """뒤로 가기: 휴대폰의 뒤로 단추는 전화를 끊고 화면에 남는다"""
        pg = self.open('/'); pg.click('.door >> nth=2'); self.assertTrue(pg.locator('.call.full').count()); pg.go_back(); pg.wait_for_function("!document.querySelector('.call.full')"); self.assertEqual(pg.url, self.site + '/'); self.assertFalse(pg.evaluate("document.documentElement.classList.contains('oncall')"))

    def test_change_day_from_call(self):
        """전화에서 날짜를 바꾸면 전화가 닫히고 그날로 바뀐다. 뒤로 가기 기록도 남지 않는다"""
        pg = self.open('/'); n = pg.evaluate('history.length'); pg.click('.door.shut >> nth=0'); pg.click('[data-c=read]'); pg.click('#callbox [data-d]'); pg.wait_for_function("!document.querySelector('.call.full')"); pg.wait_for_timeout(80); self.assertIsNone(pg.evaluate('history.state')); self.assertLessEqual(pg.evaluate('history.length'), n + 1)


OKC, NOC, BADC = '{writeText: t => { window.copied = t; return Promise.resolve(); }}', 'undefined', "{writeText: () => Promise.reject(new DOMException('x', 'NotAllowedError'))}"
SAME = '가족에게 이 전화 보내기'
cases(SendCase, 'share', [
    ('기기의 보내기', '() => Promise.resolve()', OKC, True, SAME), ('사람이 보내기를 닫음', "() => Promise.reject(new DOMException('x', 'AbortError'))", OKC, True, SAME), ('보내기가 막힘', "() => Promise.reject(new DOMException('x', 'NotAllowedError'))", OKC, True, '주소를 복사했습니다'),
    ('보내기가 바로 오류', "() => { throw new TypeError('x'); }", OKC, True, '주소를 복사했습니다'), ('보내기 없음', 'undefined', OKC, True, '주소를 복사했습니다'), ('클립보드 없음', 'undefined', NOC, True, '주소를 복사했습니다'), ('클립보드가 막힘', 'undefined', BADC, True, '주소를 복사했습니다'),
    ('모두 막힘', 'undefined', BADC, False, '복사하지 못했습니다'), ('클립보드도 옛 방식도 없음', 'undefined', NOC, False, '복사하지 못했습니다'),
], SendCase.share)
cases(SendCase, 'inapp', [('카카오톡 안드로이드', 'kakao_a', '기본 브라우저'), ('카카오톡 아이폰', 'kakao_i', '기본 브라우저'), ('네이버', 'naver', '다른 브라우저'), ('인스타그램', 'insta', '다른 브라우저'), ('라인', 'line', '다른 브라우저'), ('페이스북', 'fb', '다른 브라우저')], SendCase.inapp)


# ── 받기 실패 ──
@needs_data
class NetCase(Site):
    def broken(self, how, retry=True):
        f = {'abort': lambda r: r.abort(), 'cut': lambda r: r.fulfill(status=200, content_type='application/json', body='{"days":["2027'), 'html': lambda r: r.fulfill(status=200, content_type='text/html', body='<html>로그인하세요</html>'), 'none': lambda r: r.fulfill(status=200, body=''),
             'empty': lambda r: r.fulfill(status=200, body='{}'), 'noplace': lambda r: r.fulfill(status=200, body='{"days":[],"places":[]}'), 'null': lambda r: r.fulfill(status=200, body='null')}.get(how, lambda r: r.fulfill(status=int(how) if how.isdigit() else 500, body='x'))
        pg = self.open('/', route=('**/plan.json', f)); pg.wait_for_selector('#retry'); self.assertIn('받지 못했습니다', pg.inner_text('#net')); self.assertTrue(pg.is_visible('.stamp >> nth=0'))
        pg.click('[data-c=read]'); self.assertIn('쉬어요', pg.inner_text('.said')); pg.click('[data-c=share]'); self.assertIn('잠시 뒤', pg.inner_text('[data-c=share]')); pg.click('[data-c=end]')
        pg.unroute('**/plan.json'); pg.click('#retry'); pg.wait_for_selector('#net', state='hidden'); pg.click('.door >> nth=1'); self.assertTrue(pg.locator('.call.full').count())

    def blocked(self, pat, sel):
        pg = self.open('/', route=(pat, lambda r: r.abort())); self.assertTrue(pg.is_visible(sel)); self.assertIn('쉬', pg.inner_text('body'))

    def test_slow(self):
        """받기: 3초가 넘으면 느리다고 알리고 받으면 지운다"""
        import time
        pg = self.open('/', route=('**/plan.json', lambda r: (time.sleep(3.6), r.continue_())), wait='load'); pg.wait_for_selector('#net', state='hidden', timeout=9000); self.assertTrue(pg.locator('.door').count())

    def test_offline_after_load(self):
        """받기: 연 뒤에 끊겨도 전화와 달력은 된다"""
        pg = self.open('/'); pg.context.set_offline(True); pg.click('.door >> nth=3'); pg.click('[data-c=read]'); self.assertTrue(pg.inner_text('.said')); pg.click('[data-c=end]'); pg.fill('#txt', '종묘'); pg.click('#plan button[type=submit]'); self.assertEqual(self.names(pg), ['종묘'])

    def test_old_data_with_new_screen(self):
        """받기: 브라우저에 남은 옛 자료(전화 주소 없음)로도 된다"""
        old = json.loads(json.dumps(self.d)); [x.pop('l') for x in old['places']]; pg = self.open('/', route=('**/plan.json', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(old))))
        pg.evaluate("Object.defineProperty(navigator, 'share', {value: v => { window.sent = v; return Promise.resolve(); }, configurable: true})"); pg.click('.door >> nth=0'); pg.click('[data-c=read]'); pg.click('[data-c=share]'); self.assertIn('#d=', pg.evaluate('sent.url'))

    def test_versioned_files(self):
        """받기: 스크립트와 스타일 주소에 내용 꼬리표가 있어 옛 파일과 섞이지 않는다"""
        h = open(os.path.join(self.dist, 'index.html'), encoding='utf-8').read(); self.assertEqual(len(re.findall(r'(?:call|plan)\.js\?v=[0-9a-f]{8}', h)), 2); self.assertRegex(h, r'style\.css\?v=[0-9a-f]{8}')

    def test_base_style_first(self):
        """받기: 색·글꼴·여백 규칙이 첫 HTML에 있어 style.css를 못 받아도 종이색 바탕과 굵은 제목이 그대로다"""
        for path in ('/', '/call/' + os.listdir(os.path.join(self.dist, 'call'))[0] + '/'):
            pg = self.open(path, route=('**/style.css*', lambda r: r.abort())); self.assertEqual(pg.evaluate("getComputedStyle(document.body).backgroundColor + getComputedStyle(document.body).fontSize"), 'rgb(244, 241, 234)16px')

    def test_no_script(self):
        """받기: 자바스크립트가 꺼져도 누가 무엇이라 말했는지 읽힌다"""
        pg = self.open('/', java_script_enabled=False); self.assertIn('쉬어요', pg.inner_text('.said'))


cases(NetCase, 'plan', [('끊김', 'abort'), ('404', '404'), ('500', '500'), ('503', '503'), ('429', '429'), ('중간에 잘린 자료', 'cut'), ('와이파이 로그인 화면', 'html'), ('빈 응답', 'none'), ('빈 객체', 'empty'), ('장소 없음', 'noplace'), ('null', 'null')], NetCase.broken)
cases(NetCase, 'block', [('전화 스크립트', '**/call.js*', '#net'), ('일정 스크립트', '**/plan.js*', '.door >> nth=0'), ('스타일', '**/style.css*', '#callbox'), ('글꼴', '**/*.woff2', '#callbox')], NetCase.blocked)


# ── 날짜·시간대 ──
@needs_data
class TimeCase(Site):
    def zone(self, tz):
        now = self.d['days'][3] + 'T03:00:00Z'; pg = self.open('/', now=now, timezone_id=tz); self.assertEqual(pg.locator('.cal .d:disabled').count(), 3)
        pg.click('.door.shut >> nth=0'); self.assertIn(pg.inner_text('.cd').split('에')[0], pg.inner_text('#callbox')); self.assertNotIn('NaN', pg.inner_text('body'))

    def when(self, k, clock, disabled):
        pg = self.open('/', now=self.d['days'][k] + 'T' + clock + 'Z', timezone_id='Asia/Seoul'); self.assertEqual(pg.locator('.cal .d:disabled').count(), disabled)

    def test_old_page(self):
        """날짜: 만든 지 12일 지난 화면은 지난 날 대신 오늘부터 보여 준다"""
        pg = self.open('/', now=self.d['days'][12] + 'T03:00:00Z'); self.assertGreaterEqual(pg.input_value('#day'), self.d['days'][12]); self.assertIn(f'{int(self.d["days"][12][8:])}일', pg.inner_text('.cd'))

    def test_very_old_page(self):
        """날짜: 30일이 모두 지난 화면도 오류 없이 열린다"""
        self.open('/', now='2030-01-01T00:00:00Z'); self.open(self.call, now='2030-01-01T00:00:00Z')

    def test_no_alarm_in_the_past(self):
        """날짜: 가는 날이 오늘이면 전날 알림 단추가 없다"""
        pg = self.open(self.call, now=self.d['days'][self.off + 1] + 'T03:00:00Z'); pg.evaluate('d => { location.hash = "d=" + d; }', self.d['days'][self.off + 1]); pg.wait_for_timeout(100); self.assertEqual(pg.locator('[data-c=later]').count(), 0)

    def test_yesterday_link(self):
        """날짜: 어제 날짜로 받은 전화는 지난 날이라고 알린다"""
        pg = self.open(self.call + '#d=' + self.d['days'][1], now=self.d['days'][2] + 'T03:00:00Z'); self.assertIn('지난 날', pg.inner_text('#late'))

    def test_wrong_clock(self):
        """날짜: 기기 시계가 과거로 틀려도 된다"""
        pg = self.open('/', now='2001-01-01T00:00:00Z'); pg.click('.door >> nth=0'); self.assertTrue(pg.locator('.call.full').count())


cases(TimeCase, 'zone', [(z, z) for z in ('Asia/Seoul', 'America/Los_Angeles', 'America/New_York', 'Europe/London', 'Asia/Kolkata', 'Pacific/Kiritimati', 'Pacific/Pago_Pago', 'Australia/Sydney')], TimeCase.zone)
cases(TimeCase, 'clock', [('자정 1초 전', 2, '14:59:59', 2), ('자정', 2, '15:00:00', 3), ('아침', 5, '00:00:00', 5), ('첫날', 0, '03:00:00', 0)], TimeCase.when)


# ── 저장소 ──
@needs_data
class StoreCase(Site):
    def bad(self, key, val):
        pg = self.open('/', init=f'localStorage.setItem({json.dumps(key)}, {json.dumps(val)});'); self.assertNotRegex(pg.inner_text('body'), r'NaN|undefined|\[object'); pg.click('.door >> nth=0'); self.assertTrue(pg.locator('.call.full').count())

    def test_storage_blocked(self):
        """저장소: 막혀 있으면(사생활 보호) 저장할 수 없다고 알린다"""
        pg = self.open('/', init="Object.defineProperty(window, 'localStorage', {get() { throw new DOMException('x', 'SecurityError'); }})"); pg.click('#keep'); self.assertIn('저장할 수 없습니다', pg.inner_text('#kept'))

    def test_storage_full(self):
        """저장소: 가득 차도 알린다"""
        pg = self.open('/', init="Storage.prototype.setItem = () => { throw new DOMException('x', 'QuotaExceededError'); }"); pg.click('#keep'); self.assertIn('저장할 수 없습니다', pg.inner_text('#kept'))

    def test_nothing_private(self):
        """저장소: 붙여 넣은 글과 전화 내용은 남기지 않는다"""
        pg = self.open('/'); pg.fill('#txt', '비밀메모 경복궁'); pg.click('#plan button[type=submit]'); pg.click('#keep'); self.assertNotIn('비밀메모', pg.evaluate('JSON.stringify(localStorage)'))


cases(StoreCase, 'bad', [(f'{k} = {v[:24]}', 'bumbim.' + k, v) for k in ('plan', 'ask', 'q') for v in ('깨진 글', 'null', '5', '[]', '{}', '{"d":"x","p":[{}],"s":[],"n":[],"h":[],"q":"x","w":1}')], StoreCase.bad)


# ── 화면 폭 ──
@needs_data
class WidthCase(Site):
    def fit(self, w, path):
        pg = self.open(path.replace('CALL', self.call), viewport={'width': w, 'height': 800}, wait='load'); pg.wait_for_timeout(120)
        r = pg.evaluate("""() => ({over: document.documentElement.scrollWidth - innerWidth, h1: document.querySelectorAll('h1').length, zoom: [...document.querySelectorAll('input:not([type=checkbox]), select, textarea')].filter(e => parseFloat(getComputedStyle(e).fontSize) < 16).length})""")
        self.assertLessEqual(r['over'], 1); self.assertEqual((r['h1'], r['zoom']), (1, 0))   # 16px 보다 작은 입력칸은 아이폰이 화면을 확대한다

    def call_fits(self, w, h):
        pg = self.open('/', viewport={'width': w, 'height': h}); pg.click('.door.shut >> nth=0'); pg.click('[data-c=read]')
        for c in ('end', 'share'):
            e = pg.locator(f'[data-c={c}]'); e.scroll_into_view_if_needed(); b = e.bounding_box(); self.assertTrue(0 <= b['y'] and b['y'] + b['height'] <= h + 1 and b['x'] >= 0 and b['x'] + b['width'] <= w, (c, b)); self.assertGreaterEqual(b['height'], 44)

    def test_big_text(self):
        """화면: 글자를 200%로 키워도 옆으로 넘치지 않는다"""
        pg = self.open(self.call); pg.click('[data-c=read]'); pg.evaluate("(() => { const a = [...document.querySelectorAll('.call *')].map(e => [e, parseFloat(getComputedStyle(e).fontSize) * 2]); a.forEach(x => { x[0].style.fontSize = x[1] + 'px'; }); })()"); pg.wait_for_timeout(60); self.assertLessEqual(pg.evaluate('document.documentElement.scrollWidth - innerWidth'), 1)

    def test_forced_colors(self):
        """화면: 고대비 모드에서도 전화 글자가 보인다"""
        pg = self.open('/', forced_colors='active'); self.assertTrue(pg.is_visible('[data-c=take]'))

    def test_reduced_motion(self):
        """화면: 움직임을 줄인 기기에서는 흔들리지 않는다"""
        pg = self.open('/', reduced_motion='reduce'); pg.click('.door >> nth=1'); self.assertEqual(pg.evaluate("getComputedStyle(document.querySelector('.call')).animationName"), 'none')


cases(WidthCase, 'fit', [(f'{w}px {p}', w, p) for w in (320, 360, 412, 768, 1024, 1920) for p in ('/', 'CALL', '/places/', '/method/', '/q/cultural-best-general-9/', '/p/POI008/')], WidthCase.fit)
cases(WidthCase, 'call', [('작은 옛 휴대폰', 320, 568), ('가로로 눕힘', 844, 390), ('접는 휴대폰 바깥', 344, 882), ('큰 휴대폰', 430, 932)], WidthCase.call_fits)


# ── 다른 엔진 ──
class EngineBase(Site):
    def test_home(self):
        """엔진: 첫 화면과 문"""
        pg = self.open('/'); pg.click('.door.shut >> nth=0'); self.assertTrue(pg.locator('.call.full').count()); pg.click('[data-c=read]'); self.assertIn('쉬어요', pg.inner_text('.said')); pg.click('[data-c=end]'); pg.wait_for_function("!document.querySelector('.call.full')")

    def test_call(self):
        """엔진: 가족이 받는 전화"""
        pg = self.open(self.call + '#d=' + self.day); pg.click('[data-c=take]'); pg.wait_for_function("document.querySelectorAll('.said .on').length > 0"); self.assertTrue(pg.is_visible('[data-c=share]'))

    def test_paste(self):
        """엔진: 자모로 풀린 글 붙여넣기"""
        pg = self.open('/'); pg.fill('#txt', NFD('경복궁과 창덕궁')); pg.click('#plan button[type=submit]'); self.assertEqual(self.names(pg), C)

    def test_days(self):
        """엔진: 날짜를 바꾸면 문과 달력이 바뀐다"""
        pg = self.open('/'); pg.click('.week .d:not(.sel):not(:disabled) >> nth=1'); pg.wait_for_timeout(50); self.assertEqual(pg.locator('.week .sel').count(), 1)

    def test_back(self):
        """엔진: 뒤로 가기로 끊기"""
        pg = self.open('/'); pg.click('.door >> nth=1'); pg.evaluate('history.back()'); pg.wait_for_function("!document.querySelector('.call.full')"); self.assertEqual(pg.url, self.site + '/')

    def test_ics(self):
        """엔진: 캘린더 파일"""
        pg = self.open(self.call + '#d=' + self.day); pg.click('[data-c=read]')
        with pg.expect_download() as f:
            pg.click('[data-c=later]')
        self.assertIn('BEGIN:VCALENDAR', open(f.value.path(), encoding='utf-8').read())

    def test_card(self):
        """엔진: 그림 만들기"""
        pg = self.open('/', init="Object.defineProperty(navigator, 'canShare', {value: undefined})")
        with pg.expect_download() as f:
            pg.click('#card')
        self.assertGreater(os.path.getsize(f.value.path()), 20000)

    def test_fit(self):
        """엔진: 글꼴을 못 받아도 옆으로 넘치지 않고 2,700px 이내"""
        # 글꼴을 못 받은 기기에서는 글자 폭이 달라 조금 길어진다. 글꼴을 받은 높이는 layout_check.py 가 2,500px 로 잰다.
        pg = self.open('/'); r = pg.evaluate('[document.documentElement.scrollWidth - innerWidth, document.documentElement.scrollHeight]'); self.assertLessEqual(r[0], 1); self.assertLessEqual(r[1], 2700)


@needs_data
class WebkitCase(EngineBase):
    engine = 'webkit'


@needs_data
class FirefoxCase(EngineBase):
    engine = 'firefox'


@needs_data
class AndroidCase(EngineBase):
    opts = {'is_mobile': True, 'has_touch': True, 'device_scale_factor': 2.6, 'viewport': {'width': 412, 'height': 839}}


# ── 문서 전체 ──
@needs_data
class EarCase(Site):
    LOOK, EAR, FLAT, DOWN, FRONT = (0, 45, 0), (80, 80, 0), (0, 2, 0), (0, 178, 0), (0, 85, 0)
    SAY = """(() => { window.said = []; const s = { speaking: false, pending: false, getVoices: () => [{ lang: 'ko-KR', name: 'k' }], cancel() {}, resume() {}, speak(u) { said.push(u.text); } };
      Object.defineProperty(window, 'speechSynthesis', { value: s }); window.SpeechSynthesisUtterance = function (t) { this.text = t; }; })()"""

    def ring(self, **kw):
        pg = self.open('/', init=self.SAY, **kw); pg.click('.door >> nth=1'); return pg

    def hold(self, pg, p, ms=700):
        for _ in range(ms // 50):
            pg.evaluate("p => dispatchEvent(new DeviceOrientationEvent('deviceorientation', { alpha: p[0], beta: p[1], gamma: p[2] }))", list(p)); pg.wait_for_timeout(50)

    def test_ear(self):
        """귀: 보다가 귀에 대면 받고 말이 나온다"""
        pg = self.ring(); self.hold(pg, self.LOOK, 1000); self.assertIn('귀에 대면', pg.inner_text('.ct')); self.hold(pg, self.EAR); self.assertTrue(pg.is_visible('.call.full.talk')); self.assertIn('여보세요', pg.evaluate('said[0]'))

    def test_left_ear(self):
        """귀: 왼쪽 귀에 대도 받는다"""
        pg = self.ring(); self.hold(pg, self.LOOK, 1000); self.hold(pg, (-85, 75, 0)); self.assertTrue(pg.is_visible('.call.talk'))

    def test_just_looking(self):
        """귀: 화면을 보며 세우거나 조금 흔들어서는 받지 않는다"""
        pg = self.ring(); [self.hold(pg, p, 500) for p in (self.LOOK, self.FRONT, (15, 60, 8), (-20, 50, -10), (0, 30, 0))]; self.assertTrue(pg.is_visible('.call.full.ring'))

    def test_from_table(self):
        """귀: 탁자에 눕혀 둔 것을 집어 들기만 해서는 받지 않는다"""
        pg = self.ring(); self.hold(pg, self.FLAT, 1000); self.hold(pg, self.FRONT); self.assertTrue(pg.is_visible('.call.full.ring'))

    def test_face_down(self):
        """귀: 통화 중에 엎으면 끊긴다"""
        pg = self.ring(); self.hold(pg, self.LOOK, 1000); self.hold(pg, self.EAR); self.hold(pg, self.DOWN, 900); self.assertFalse(pg.evaluate("document.documentElement.classList.contains('oncall')")); self.assertTrue(pg.is_visible('.call.ring'))

    def test_in_bed(self):
        """귀: 누워서 올려다보는 사람의 전화는 끊지 않는다"""
        pg = self.ring(); self.hold(pg, (0, 150, 0), 1800); self.assertTrue(pg.is_visible('.call.full'))

    def test_quick_pass(self):
        """귀: 잠깐 스친 자세로는 받지 않는다"""
        pg = self.ring(); self.hold(pg, self.LOOK, 1000); self.hold(pg, self.EAR, 150); self.hold(pg, self.LOOK, 300); self.assertTrue(pg.is_visible('.call.full.ring'))

    def test_no_sensor(self):
        """귀: 센서 값이 비어 있는 컴퓨터에서는 안내도 뜨지 않는다"""
        pg = self.ring(); pg.evaluate("dispatchEvent(new DeviceOrientationEvent('deviceorientation', {}))"); self.assertEqual(pg.inner_text('.ct'), '전화가 왔어요'); pg.click('[data-c=take]'); self.assertTrue(pg.is_visible('.call.talk'))

    def test_iphone(self):
        """귀: 허락 창이 필요한 아이폰에서는 묻지 않고 단추로 받는다"""
        pg = self.open('/', init=self.SAY + "; window.asked = 0; DeviceOrientationEvent.requestPermission = () => { asked++; return Promise.resolve('denied'); }"); pg.click('.door >> nth=1'); self.hold(pg, self.LOOK, 300); self.assertEqual([pg.evaluate('asked'), pg.inner_text('.ct')], [0, '전화가 왔어요']); pg.click('[data-c=take]'); self.assertTrue(pg.is_visible('.call.talk'))

    def test_after_end(self):
        """귀: 끊은 뒤에 휴대폰을 움직여도 다시 받지 않는다"""
        pg = self.ring(); self.hold(pg, self.LOOK, 1000); pg.keyboard.press('Escape'); self.hold(pg, self.EAR); self.assertEqual(pg.evaluate('said.length'), 0); self.assertFalse(pg.is_visible('.call.full'))

    def test_second_call(self):
        """귀: 끊고 다른 문을 눌러도 다시 귀로 받는다"""
        pg = self.ring(); self.hold(pg, self.LOOK, 1000); self.hold(pg, self.EAR); pg.keyboard.press('Escape'); pg.wait_for_timeout(100); pg.click('.door >> nth=2'); self.hold(pg, self.LOOK, 1000); self.hold(pg, self.EAR); self.assertTrue(pg.is_visible('.call.full.talk'))

    def test_no_file(self):
        """귀: ear.js 를 못 받아도 단추로 받는다"""
        pg = self.ring(route=('**/ear.js*', lambda r: r.abort())); pg.click('[data-c=take]'); self.assertTrue(pg.is_visible('.call.talk'))

    def test_narrow(self):
        """귀: 폭 320px에서도 안내가 한 줄이고 넘치지 않는다"""
        pg = self.ring(viewport={'width': 320, 'height': 568}); self.hold(pg, self.LOOK, 300); self.assertLess(pg.evaluate("document.querySelector('.ct').offsetHeight"), 32); self.assertLessEqual(pg.evaluate('document.documentElement.scrollWidth - innerWidth'), 0)

    def test_cheek(self):
        """귀: 귀에 댄 채 통화하는 동안에는 뺨이 단추를 누르지 못하고, 떼면 다시 눌린다"""
        pe = "getComputedStyle(document.querySelector('.call [data-c=end]')).pointerEvents"
        pg = self.ring(); self.hold(pg, self.LOOK, 1000); self.hold(pg, self.EAR, 800); self.assertEqual(pg.evaluate(pe), 'none'); self.hold(pg, self.LOOK, 200); self.assertEqual(pg.evaluate(pe), 'auto'); pg.click('.call.talk [data-c=end]'); self.assertFalse(pg.evaluate("document.documentElement.classList.contains('oncall')"))

    def test_cheek_sensor_stops(self):
        """귀: 귀에 댄 사이 센서가 멈춰도 잠시 뒤 단추가 눌린다"""
        pg = self.ring(); self.hold(pg, self.LOOK, 1000); self.hold(pg, self.EAR, 800); pg.wait_for_timeout(900); pg.click('.call.talk [data-c=end]'); self.assertFalse(pg.evaluate("document.documentElement.classList.contains('oncall')"))


class DocCase(Site):
    def files(self):
        return [f for f in glob.glob(os.path.join(self.dist, '**', '*.html'), recursive=True)]

    def each(self, check):
        for f in self.files():
            h = open(f, encoding='utf-8').read(); self.assertIsNone(check(h, f), os.path.relpath(f, self.dist))

    def test_ids(self):
        """문서: 한 화면에 같은 id 가 두 번 없다"""
        def c(h, f):
            ids = re.findall(r'\sid="([^"]+)"', re.sub(r'<script.*?</script>', '', h, flags=re.S)); return next((i for i in ids if ids.count(i) > 1), None)
        self.each(c)

    def test_no_leak_words(self):
        """문서: undefined, NaN, None 같은 개발용 값이 글에 없다"""
        self.each(lambda h, f: re.search(r'\b(undefined|NaN|None|null|\[object Object\]|Traceback)\b', re.sub(r'<[^>]+>', ' ', re.sub(r'<(script|style).*?</\1>', '', h, flags=re.S))))

    def test_json_blocks(self):
        """문서: 안에 든 자료가 모두 바른 JSON"""
        for f in self.files():
            for x in re.findall(r'<script type="application/json"[^>]*>(.*?)</script>', open(f, encoding='utf-8').read(), re.S):
                json.loads(x)

    def test_titles_unique(self):
        """문서: 제목과 설명이 화면마다 다르다"""
        t = [re.search(r'<title>(.*?)</title>', open(f, encoding='utf-8').read())[1] for f in self.files()]; self.assertEqual(len(t), len(set(t)))

    def test_og(self):
        """문서: 공유 그림은 모두 1200×630, 1MB 이하(카카오톡 미리보기)"""
        from PIL import Image
        for f in glob.glob(os.path.join(self.dist, 'og', '*.png')):
            self.assertEqual(Image.open(f).size, (1200, 630)); self.assertLess(os.path.getsize(f), 1_000_000)

    def test_sitemap(self):
        """문서: 사이트 지도의 주소가 모두 있다"""
        u = re.findall(r'<loc>(.*?)</loc>', open(os.path.join(self.dist, 'sitemap.xml'), encoding='utf-8').read()); self.assertEqual(len(u), len(set(u)))
        for x in u:
            self.assertTrue(x.isascii()); self.assertTrue(os.path.exists(os.path.join(self.dist, urllib.parse.unquote(x[len(self.site):]).strip('/'), 'index.html')), x)

    def test_nfc_folders(self):
        """문서: 전화 폴더 이름이 합쳐진 한글이다"""
        for x in os.listdir(os.path.join(self.dist, 'call')):
            self.assertEqual(x, unicodedata.normalize('NFC', x)); self.assertNotRegex(x, r'[ #?%&]')

    def test_404(self):
        """문서: 없는 주소 화면이 자모로 풀린 주소를 바로잡는다"""
        h = open(os.path.join(self.dist, '404.html'), encoding='utf-8').read()
        pg = self.open('/', route=('**/call/%E1**', lambda r: r.fulfill(status=404, content_type='text/html', body=h))); pg.goto(self.site + '/call/' + Q(NFD('창덕궁')) + '/#d=' + self.day); pg.wait_for_url('**' + self.call + '#d=' + self.day); self.assertIn('창덕궁', pg.title())

    def test_every_call_page(self):
        """문서: 전화 29통을 모두 받아 본다"""
        pg = self.open('/')
        for p in [x for x in self.d['places'] if x['l']]:
            pg.goto(p['l'], wait_until='load'); pg.click('[data-c=read]'); self.assertIn(home.iam(p['n']), pg.inner_text('.said')); self.assertGreaterEqual(pg.locator('main a[href*="genrank.com"]').count(), 1 if p['g'] else 0)

    def test_every_question(self):
        """문서: 질문 26개를 모두 고르고 문마다 GenRank.com 링크가 있다"""
        pg = self.open('/')
        for q in self.d['qs']:
            pg.select_option('#qsel', q['s']); ls, _ = home.door_list(self.d, q); self.assertEqual(pg.locator('.door').count(), len(ls)); self.assertEqual(pg.locator('.dw a[href*="genrank.com"]').count(), sum(bool(self.d['places'][x]['g']) for x in ls)); self.assertIn(q['s'], pg.get_attribute('#slips .note a', 'href'))

    def test_every_day(self):
        """문서: 30일을 모두 골라도 전화한 곳의 말과 문이 맞는다"""
        pg = self.open('/', now=self.d['days'][0] + 'T03:00:00Z')
        for i, d in enumerate(self.d['days']):
            pg.fill('#day', d); pg.dispatch_event('#day', 'change'); x = int(pg.get_attribute('.door.on', 'data-p')); p = self.d['places'][x]; self.assertEqual('shut' in pg.get_attribute('.door.on', 'class'), '에는 쉬어요' in pg.text_content('.said')); self.assertIn(p['n'], pg.text_content('#call-n'))

    def test_buttons_named(self):
        """문서: 단추와 링크에 모두 이름이 있다"""
        pg = self.open('/')
        for u in ('/', self.call, '/map/'):
            pg.goto(self.site + u, wait_until='load'); self.assertEqual(pg.evaluate("[...document.querySelectorAll('button, a')].filter(e => !(e.textContent.trim() || e.getAttribute('aria-label'))).length"), 0)

    def test_keyboard_only(self):
        """문서: 자판만으로 전화를 받고 끊고, 통화 중에는 초점이 밖으로 나가지 않는다"""
        pg = self.open('/'); pg.focus('.door >> nth=1'); pg.keyboard.press('Enter'); self.assertEqual(pg.evaluate('document.activeElement.dataset.c'), 'take'); pg.keyboard.press('Tab'); pg.keyboard.press('Enter')
        for _ in range(12):
            pg.keyboard.press('Tab'); self.assertTrue(pg.evaluate("!!document.activeElement.closest('.call')"))
        pg.keyboard.press('Escape'); pg.wait_for_function("!document.querySelector('.call.full')")

    def test_no_secrets(self):
        """문서: 배포 폴더에 키 모양 글자와 내 컴퓨터 경로가 없다"""
        for f in glob.glob(os.path.join(self.dist, '**', '*'), recursive=True):
            if f.endswith(('.html', '.js', '.json', '.css', '.ics', '.xml')):
                t = open(f, encoding='utf-8').read(); self.assertNotRegex(t, r'grk_[0-9a-f]{12,}|serviceKey=|C:\\\\Users|/Users/KH', f)


# ── 날짜가 지난 뒤 ──
def shifted(dst, day):
    """받아 둔 자료의 날짜만 day 로 옮긴 사본. 예보 값은 그대로 두고 날짜만 민다(시험용)."""
    src = os.path.join(APP, 'data'); snap = json.load(open(os.path.join(src, 'snapshot.json'), encoding='utf-8')); kall = json.load(open(os.path.join(src, 'knto.json'), encoding='utf-8'))
    gap = dt.date.fromisoformat(day) - dt.datetime.strptime(min(x for v in kall.values() for x, _ in v['days']), '%Y%m%d').date()
    mv = lambda rows: [[(dt.datetime.strptime(x, '%Y%m%d') + gap).strftime('%Y%m%d'), n] for x, n in rows]
    for v in kall.values():
        v['days'] = mv(v['days'])
    snap['knto'] = {k: mv(v) for k, v in snap.get('knto', {}).items()}
    snap['built_at'] = day + ' 09:00'; snap['crowd_info'].update(data_time=day + ' 09:00', tried_at=day + ' 09:00')
    for f in os.listdir(src):
        shutil.copy(os.path.join(src, f), dst)
    for f, v in (('snapshot.json', snap), ('knto.json', kall)):
        with open(os.path.join(dst, f), 'w', encoding='utf-8') as fh:
            json.dump(v, fh, ensure_ascii=False)


@needs_data
class DateCase(Site):
    """1월 1일, 마감 뒤 재심사 무렵, 설날이 지난 뒤에 만든 화면."""

    def on(self, day, first, hook):
        with tempfile.TemporaryDirectory() as data, tempfile.TemporaryDirectory(dir=self.dist) as out:
            shifted(data, day); site = self.site + '/' + os.path.basename(out)
            r = subprocess.run([sys.executable, '-X', 'utf8', 'build.py'], cwd=APP, capture_output=True, encoding='utf-8', env={**os.environ, 'SITE_URL': site, 'BUMBIM_DIST': out, 'BUMBIM_DATA': data})
            self.assertEqual(r.returncode, 0, r.stderr)
            pg = self.open('/' + os.path.basename(out) + '/', now=day + 'T03:00:00Z')
            d = dt.date.fromisoformat(first); ko = f'{d.month}월 {d.day}일'
            self.assertEqual(pg.input_value('#day'), first); self.assertIn(hook, pg.inner_text('.hook'))
            self.assertIn(ko, pg.inner_text('.cd')); self.assertIn(ko, pg.inner_text('#odds-h')); self.assertIn(f'저 {ko}', pg.text_content('.said'))
            self.assertIn('에 오세요', pg.text_content('.said')); self.assertEqual(pg.locator('.ca [data-d]').count(), 1)   # 다시 여는 날까지 말한다
            self.assertLessEqual(pg.evaluate('document.documentElement.scrollWidth'), 390)   # 길이는 글꼴이 있어야 맞아 layout_check.py 가 잰다
            head = pg.inner_text('header') + pg.inner_text('#callbox') + pg.inner_text('#odds')   # 지난 날을 앞날처럼 말하지 않는다
            for m, k in re.findall(r'(\d+)월 (\d+)일(?! 주| 쉰|\)? 쉰)', head):
                y = 2026 if int(m) > 6 else 2027; self.assertGreaterEqual(dt.date(y, int(m), int(k)).isoformat(), day)
            before = pg.inner_text('#told') + pg.inner_text('#toldsrc') + pg.inner_text('#odds-h'); pg.click('#plan button[type=submit]'); pg.wait_for_timeout(200)
            self.assertEqual(before, pg.inner_text('#told') + pg.inner_text('#toldsrc') + pg.inner_text('#odds-h'))


cases(DateCase, 'day', [('1월 1일 당일', '2027-01-01', '2027-01-04', '1월 1일 쉬는 곳'), ('1월 2일', '2027-01-02', '2027-01-04', '설날(2월 7일) 쉬는 곳'), ('마감 날', '2027-01-11', '2027-02-07', '설날(2월 7일) 쉬는 곳'),
    ('재심사 무렵', '2027-01-13', '2027-02-07', '설날(2월 7일) 쉬는 곳'), ('결과 발표 날', '2027-01-19', '2027-02-07', '설날(2월 7일) 쉬는 곳'), ('설날 다음 날', '2027-02-08', '2027-02-15', '쉰 곳이 있었고')], DateCase.on)


# ── 숫자 옆 GenRank.com 링크 ──
@needs_data
class LinkCase(Site):
    def test_place_numbers(self):
        """링크: 첫 화면의 장소별 추천 수가 그 장소의 GenRank.com 주소로 이어진다"""
        pg = self.open('/'); by = {p['n']: p for p in self.d['places']}
        got = pg.evaluate("[...document.querySelectorAll('#toldsrc a')].map(a => [a.textContent, a.href])"); self.assertTrue(got)
        for t, h in got:
            n, k = t.rsplit(' ', 1); self.assertEqual(k, f"{by[n]['m'][1]}번"); self.assertEqual(h, by[n]['g'])
        self.assertIn('/ko-kr/q/' + pg.input_value('#qsel'), pg.get_attribute('#odds-h a', 'href'))
        pg.fill('#txt', '성수동'); pg.click('#plan button[type=submit]'); pg.fill('#txt', '창덕궁'); pg.click('#plan button[type=submit]'); self.assertIn(f"창덕궁 {by['창덕궁']['m'][1]}번", pg.inner_text('#toldsrc'))

    def test_counted_weeks(self):
        """링크: 추천 수 옆의 측정 주가 그 수를 센 주와 같다"""
        w = json.load(open(os.path.join(APP, 'data', 'place_answers.json'), encoding='utf-8'))['weeks']; pg = self.open('/')
        self.assertEqual(self.d['mw'], f'{w[0]}~{w[-1][5:]}'); self.assertIn(self.d['mw'], pg.inner_text('#callbox .cw')); pg.click('.door >> nth=1'); self.assertIn(self.d['mw'], pg.text_content('#callbox .cw'))
        pg.goto(self.site + self.call); self.assertIn(self.d['mw'], pg.inner_text('.cw'))

    def test_every_place_and_question_page(self):
        """링크: 장소 페이지의 'AI 6곳 중 몇 곳'과 질문 페이지의 쉬는 곳 수 옆에 GenRank.com 링크가 있다"""
        for f in glob.glob(os.path.join(self.dist, 'p', '*', 'index.html')):
            h = open(f, encoding='utf-8').read(); lede = re.search(r'<p class="lede">.*?</p>', h).group(); self.assertTrue('genrank.com/ko-kr/e/' in lede or 'class="ent"' not in h, f)
        n = 0
        for f in glob.glob(os.path.join(self.dist, 'q', '*', 'index.html')):
            m = re.search(r'그날 쉬는 곳: (.*?)<a href="[^"]*#q=', open(f, encoding='utf-8').read().split('<main>')[1])
            if m:
                n += 1; self.assertIn('genrank.com/ko-kr/e/', m.group(1))
        self.assertGreater(n, 5)


del EngineBase, Site
if __name__ == '__main__':
    unittest.main()
