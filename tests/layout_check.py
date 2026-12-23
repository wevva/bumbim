"""화면 점검(Playwright): 폭 360/390/768/1280에서 가로 넘침·콘솔 오류·버튼 크기, 첫 화면 속도를 잰다.
python tests/layout_check.py [사이트주소]   (기본 http://localhost:8765)
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright

SITE = (sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765').rstrip('/')
PAGES = ['/', '/map/', '/places/', '/method/', '/q/', '/q/travel-attractions-best-general-4/', '/p/POI091/', '/p/POI089/', '/call/창덕궁/', '/call/국립현대미술관-서울관/']
WIDTHS = [360, 390, 768, 1280]

CHECK = """() => {
  const doc = document.scrollingElement;
  const over = doc.scrollWidth - window.innerWidth;
  const wide = [...document.querySelectorAll('body *')].filter(el => {
    if (el.closest('.heatwrap') || el.closest('#map')) return false;   // 시간표·지도는 안에서 가로 스크롤하는 게 의도
    const r = el.getBoundingClientRect(); return r.width > 0 && r.right > window.innerWidth + 1;
  }).slice(0, 5).map(el => el.tagName + '.' + el.className);
  const small = [...document.querySelectorAll('button, .btn')].filter(b => {
    const r = b.getBoundingClientRect(); return r.width > 0 && r.height < 36; }).length;
  return {over, wide, small};
}"""


def check_width(w):
    lines, bad = [], 0
    with sync_playwright() as p:
        b = p.chromium.launch()
        for path in PAGES:
            pg = b.new_page(viewport={'width': w, 'height': 800})
            errors, outside = [], []
            pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
            pg.on('pageerror', lambda ex: errors.append(str(ex)))
            pg.on('request', lambda r: outside.append(r.url) if 'wevva.github.io' in r.url and 'wevva.github.io' not in SITE else None)
            pg.goto(SITE + path, wait_until='load')
            time.sleep(0.4)
            r = pg.evaluate(CHECK)
            ok = r['over'] <= 1 and not r['wide'] and not errors and r['small'] == 0 and not outside
            bad += 0 if ok else 1
            lines.append(('OK  ' if ok else 'BAD ') + f'{w:>4} {path:40} 넘침 {r["over"]}px 넓은요소 {r["wide"]} 작은버튼 {r["small"]} 배포 파일 {outside[:1]} 오류 {errors[:2]}')
            pg.close()
        b.close()
    return lines, bad


def main():
    bad = 0
    with ThreadPoolExecutor(len(WIDTHS)) as ex:   # 폭마다 브라우저 하나씩 동시에
        for lines, n in ex.map(check_width, WIDTHS):
            print(*lines, sep='\n')
            bad += n
    with sync_playwright() as p:
        b = p.chromium.launch()
        # 첫 화면 속도(모바일 폭, 캐시 없음) — 3번 재서 가장 느린 값도 본다
        times = []
        for _ in range(3):
            ctx = b.new_context(viewport={'width': 390, 'height': 844})
            pg = ctx.new_page()
            pg.goto(SITE + '/', wait_until='load')
            t = pg.evaluate("""() => { const n = performance.getEntriesByType('navigation')[0];
              const fcp = performance.getEntriesByName('first-contentful-paint')[0];
              const res = performance.getEntriesByType('resource');
              return {dcl: Math.round(n.domContentLoadedEventEnd), load: Math.round(n.loadEventEnd),
                      fcp: fcp ? Math.round(fcp.startTime) : null, html_kb: Math.round(n.transferSize / 1024),
                      requests: res.length, kb: Math.round(res.reduce((a, r) => a + (r.transferSize || 0), 0) / 1024)}; }""")
            times.append(t)
            ctx.close()
        b.close()
    print('첫 화면(390px, 3회):', json.dumps(times, ensure_ascii=False))
    print('문제', bad, '건')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
