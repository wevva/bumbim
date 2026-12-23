"""휴대폰(390x844) 화면 여섯 장과 잰 값을 만든다: docs/screens.png, docs/phone.md
python tests/phone_report.py [사이트주소]   (기본 http://localhost:8765, 데이터가 바뀌면 값도 달라진다)
"""
import io
import json
import os
import sys
from PIL import Image
from playwright.sync_api import sync_playwright

SITE = (sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765').rstrip('/')
DOCS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs')

# 보이는 글자마다 글자색과 실제로 깔린 바탕색의 대비(WCAG)를 재고, 누르는 것의 높이도 잰다.
MEASURE = """() => {
  const rgb = c => { const m = c.match(/[\\d.]+/g).map(Number); return m.length < 4 ? [...m, 1] : m; };
  const lum = c => { const f = c.slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
  const bg = el => { for (; el; el = el.parentElement) { const c = rgb(getComputedStyle(el).backgroundColor); if (c[3] === 1) return c; } return [255, 255, 255, 1]; };
  const out = [], sizes = new Set(), w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) {
    const el = w.currentNode.parentElement;
    if (!w.currentNode.data.trim() || el.closest('script,style,noscript,option') || !el.checkVisibility()) continue;
    const s = getComputedStyle(el), a = lum(rgb(s.color)), b = lum(bg(el));
    sizes.add(parseFloat(s.fontSize));
    out.push({ r: (Math.max(a, b) + .05) / (Math.min(a, b) + .05), t: w.currentNode.data.trim().slice(0, 24) });
  }
  out.sort((x, y) => x.r - y.r);
  const tap = [...document.querySelectorAll('main button, main .btn, main select, main input[type=date]')].filter(e => e.checkVisibility()).map(e => Math.round(e.getBoundingClientRect().height));
  const top = q => { const e = document.querySelector(q); return e ? Math.round(e.getBoundingClientRect().top + scrollY) : null; };
  return { height: document.documentElement.scrollHeight, over: document.documentElement.scrollWidth - innerWidth, low: out[0], n: out.length,
    minFont: Math.min(...sizes), tap: tap.length ? Math.min(...tap) : null,
    at: { pick: top('.pick'), odds: top('#odds-h'), doors: top('.doors'), call: top('#callbox'), scene: top('#scene-h'), told: top('.told'), txt: top('#txt'), cal: top('.cal') } };
}"""


def main():
    shots, rows = [], []
    with sync_playwright() as p:
        b = p.chromium.launch()
        c = b.new_context(viewport={'width': 390, 'height': 844}, reduced_motion='reduce', locale='ko-KR')
        pg = c.new_page()

        def snap(sel=None, off=12):
            if sel:
                pg.evaluate('([q, o]) => scrollTo(0, document.querySelector(q).getBoundingClientRect().top + scrollY - o)', [sel, off])
            pg.wait_for_timeout(250)
            shots.append(Image.open(io.BytesIO(pg.screenshot())).convert('RGB'))

        for path in ('/', '/places/', '/method/', '/q/cultural-best-general-9/', '/p/POI008/', '/call/%EC%B0%BD%EB%8D%95%EA%B6%81/', '/map/'):
            pg.goto(SITE + path, wait_until='load')
            pg.evaluate('document.fonts.ready')
            pg.wait_for_timeout(300)
            rows.append((path, pg.evaluate(MEASURE)))
        pg.goto(SITE + '/', wait_until='networkidle')
        snap()
        pg.click('[data-c=read]'); snap(); pg.click('[data-c=end]')
        snap('#acts', 560)
        pg.evaluate("document.querySelector('#again').open = true"); pg.click('#weeks')
        snap('#fixed')
        # 못 찾았을 때
        pg.goto(SITE + '/', wait_until='networkidle')
        pg.fill('#txt', '제주 성산일출봉과 부산 해운대를 추천합니다.')
        pg.click('#plan button[type=submit]')
        snap('#plan')
        # 자료를 못 받았을 때
        pg.route('**/plan.json', lambda r: r.abort())
        pg.goto(SITE + '/?fail', wait_until='load')
        pg.wait_for_selector('#retry')
        snap('#plan')
        b.close()
    sheet = Image.new('RGB', (390 * 3 + 80, 844 * 2 + 60), '#cfc8ba')
    for i, im in enumerate(shots):
        sheet.paste(im, (20 + (i % 3) * 410, 20 + (i // 3) * 864))
    sheet.save(os.path.join(DOCS, 'screens.png'), optimize=True)
    at = rows[0][1]['at']
    md = ['# 휴대폰 화면에서 잰 값', '', '`python tests/phone_report.py`가 390×844 화면을 열어 잰 값입니다. 손으로 적은 숫자는 없습니다.', '',
          '![휴대폰 화면 여섯 장](screens.png)', '',
          '윗줄: AI가 추천한 곳에서 걸려 온 전화, 받은 전화, 30일 달력과 이어서 할 일. 아랫줄: 지난주 답과 이번 주 답 견주기, 장소를 못 찾았을 때, 자료를 받지 못했을 때.', '',
          '## 첫 화면에서 나오는 순서', '', '| 무엇 | 위에서부터 |', '|---|---|']
    for k, nm in (('call', '걸려 온 전화'), ('pick', '질문과 갈 날 고르기'), ('odds', 'AI 답 몇 건에 쉬는 곳이 있나'), ('doors', '장소마다 문 하나, 여섯 개'), ('txt', '내 답 붙여넣기'), ('scene', '고른 답에 찍힌 도장'), ('told', 'GenRank.com 답에서 센 추천 수와 맞힌 수'), ('cal', '30일 달력')):
        md.append(f'| {nm} | {at[k]:,}px |')
    md += ['', '## 페이지마다', '', '| 주소 | 길이 | 가로 넘침 | 가장 낮은 글자 대비 | 가장 작은 글자 | 가장 낮은 버튼 |', '|---|---|---|---|---|---|']
    for path, m in rows:
        md.append(f'| `{path}` | {m["height"]:,}px | {max(0, m["over"])}px | {m["low"]["r"]:.1f}:1 | {m["minFont"]:g}px | {str(m["tap"]) + "px" if m["tap"] else "없음"} |')
    open(os.path.join(DOCS, 'phone.md'), 'w', encoding='utf-8', newline='\n').write('\n'.join(md) + '\n')
    for path, m in rows:
        print(path, json.dumps(m, ensure_ascii=False))
    if any(m['low']['r'] < 4.5 or m['over'] > 1 for _, m in rows):
        sys.exit('대비 4.5:1 미만이거나 넘치는 화면이 있음')


if __name__ == '__main__':
    main()
