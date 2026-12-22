"""data/snapshot.json + data/places.json → dist/ 정적 사이트(첫 HTML에 내용이 다 들어 있음).
페이지: / (지도·목록), /p/<장소코드>/ (장소별), /sitemap.xml, /robots.txt, 공유 그림(og/*.png)
"""
import datetime as dt
import html
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
DIST = os.path.join(HERE, 'dist')
SITE = os.environ.get('SITE_URL', 'https://wevva.github.io/bumbim').rstrip('/')
GR_WEB = 'https://www.genrank.com/ko-kr'
LEVELS = ['여유', '보통', '약간 붐빔', '붐빔']
LEVEL_CLASS = {'여유': 'l0', '보통': 'l1', '약간 붐빔': 'l2', '붐빔': 'l3'}
CAT_NAME = {'places-travel-attractions': '관광 명소', 'places-shopping': '쇼핑 거리 및 쇼핑 명소',
            'places-cultural': '박물관 및 문화 명소', 'places-travel-mountains': '산 및 등산로'}
e = html.escape


def lvl_idx(level):
    return LEVELS.index(level) if level in LEVELS else -1


def best_time(crowd):
    """앞으로 12시간 예측 중 가장 덜 붐비는 첫 시각(지금보다 나을 때만)."""
    now_i = lvl_idx(crowd.get('level'))
    fc = [f for f in crowd.get('forecast', []) if lvl_idx(f['level']) >= 0]
    if not fc:
        return None
    lo = min(lvl_idx(f['level']) for f in fc)
    if now_i >= 0 and lo >= now_i:
        return None
    f = next(f for f in fc if lvl_idx(f['level']) == lo)
    return f


def gr_link(path, text, cls=''):
    return f'<a class="gr {cls}" href="{GR_WEB}{path}" rel="noopener">{e(text)}</a>'


def ent_url(slug):
    from urllib.parse import quote
    return '/e/' + quote(slug)


def q_url(slug):
    return '/q/' + slug


def page(title, desc, path, body, og='og/index.png', extra_head=''):
    url = SITE + path
    return f'''<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}/{og}">
<meta name="twitter:card" content="summary_large_image">
<link rel="preconnect" href="https://cdn.jsdelivr.net">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<link rel="stylesheet" href="{SITE}/style.css">
{extra_head}
</head>
<body>
{body}
</body>
</html>
'''


def crowd_chip(level):
    return f'<span class="chip {LEVEL_CLASS.get(level, "lx")}">{e(level or "정보 없음")}</span>'


def ai_meter(n):
    return f'<span class="meter" aria-label="AI 6곳 중 {n}곳 추천">' + ''.join(
        f'<i class="{"on" if i < n else ""}"></i>' for i in range(6)) + f'</span><b class="aic">{n}/6</b>'


def footer(snap):
    ci = snap['crowd_info']
    return f'''<footer class="foot">
<p>출처: <a href="{GR_WEB}" rel="noopener">GenRank.com</a> (AI 추천, 측정 주 {e(snap["week_start"])}) · 서울특별시 실시간 도시데이터(혼잡도, {e(ci.get("data_time") or "")} 기준)</p>
<p>"AI 추천"은 AI 서비스 6곳(ChatGPT, 네이버 AI 브리핑, 네이버 AI탭, Claude, Gemini, 구글 AI 개요)에 같은 질문을 했을 때 이 장소를 말한 곳의 수입니다. 장소의 품질이나 방문객 순위가 아닙니다.</p>
<p>혼잡도는 서울시가 휴대전화 기지국 등으로 추정한 값입니다. 만든 사람: <a href="https://github.com/wevva/bumbim">github.com/wevva/bumbim</a></p>
</footer>'''


def build():
    places = json.load(open(os.path.join(DATA, 'places.json'), encoding='utf-8'))['places']
    snap = json.load(open(os.path.join(DATA, 'snapshot.json'), encoding='utf-8'))
    rows = []
    for p in places:
        g = snap['genrank'].get(p['cd'], {'entities': [], 'surfaces': [], 'ai_score': 0})
        c = snap['crowd'].get(p['cd'], {})
        rows.append({'p': p, 'g': g, 'c': c, 'n': len(g['surfaces']), 'bt': best_time(c)})
    rows.sort(key=lambda r: (-r['n'], -r['g']['ai_score']))

    os.makedirs(DIST, exist_ok=True)
    for name in os.listdir(DIST):  # 폴더 자체는 두고 안만 비운다(미리보기 서버가 폴더를 쥐고 있어도 됨)
        pth = os.path.join(DIST, name)
        shutil.rmtree(pth) if os.path.isdir(pth) else os.remove(pth)
    os.makedirs(os.path.join(DIST, 'og'))
    shutil.copy(os.path.join(HERE, 'static', 'style.css'), DIST)
    shutil.copy(os.path.join(HERE, 'static', 'app.js'), DIST)
    open(os.path.join(DIST, '.nojekyll'), 'w').close()

    ci = snap['crowd_info']
    stale = '' if ci.get('ok', True) else (
        f'<p class="warn" role="status">서울시 혼잡도 서버가 지금 응답하지 않아 {e(ci.get("data_time") or "")} 기준 값을 보여 줍니다. '
        f'({e(ci.get("tried_at") or "")}에 다시 시도함)</p>')

    # ── 이번 주 발견: AI 6곳 모두 추천한 곳 vs 3곳 이하 추천한 곳의 지금 혼잡도
    def busy_share(rs):
        known = [r for r in rs if lvl_idx(r['c'].get('level')) >= 0]
        busy = [r for r in known if lvl_idx(r['c'].get('level')) >= 2]
        return len(busy), len(known)
    top = [r for r in rows if r['n'] == 6]
    low = [r for r in rows if r['n'] <= 3]
    tb, tk = busy_share(top)
    lb, lk = busy_share(low)
    quiet_top = [r for r in top if r['c'].get('level') == '여유']

    data_for_js = [{
        'cd': r['p']['cd'], 'name': r['p']['short'], 'kind': r['p']['kind'], 'lat': r['p']['lat'], 'lng': r['p']['lng'],
        'n': r['n'], 'level': r['c'].get('level'), 'time': r['c'].get('time'),
        'fc': [[f['time'][11:16], f['level']] for f in r['c'].get('forecast', [])],
    } for r in rows]

    lis = []
    for r in rows:
        p, g, c = r['p'], r['g'], r['c']
        top_e = g['entities'][0] if g['entities'] else None
        bt = r['bt']
        bt_txt = (f'<span class="bt">{e(bt["time"][11:16])}부터 {e(bt["level"])}</span>' if bt else
                  '<span class="bt muted">12시간 안에 더 한산해지지 않음</span>' if c.get('forecast') else '')
        lis.append(f'''<li class="row" data-cd="{p['cd']}" data-kind="{p['kind']}" data-n="{r['n']}">
<a class="rowlink" href="{SITE}/p/{p['cd']}/">
<span class="nm">{e(p['short'])}<small>{e(p['area'])}</small></span>
<span class="ai">{ai_meter(r['n'])}</span>
<span class="cr" data-level="{e(c.get('level') or '')}">{crowd_chip(c.get('level'))}</span>
{bt_txt}
</a>
{f'<span class="src">AI가 말한 이름: {gr_link(ent_url(top_e["slug"]), top_e["name"])} · {gr_link("/c/" + top_e["best_cat"], CAT_NAME.get(top_e["best_cat"], ""))} {top_e["rank"]}위</span>' if top_e else ''}
</li>''')

    insight = f'''<section class="find" aria-labelledby="find-h">
<h2 id="find-h">이번 주 발견</h2>
<p class="big">AI 6곳이 모두 추천한 서울 {tk}곳 가운데 <b>{tb}곳</b>이 지금 "약간 붐빔" 이상이고,
AI 3곳 이하만 말한 {lk}곳 가운데서는 <b>{lb}곳</b>입니다.</p>
<p>AI 6곳이 다 추천했는데 지금 "여유"인 곳: {', '.join(f'<a href="{SITE}/p/{r["p"]["cd"]}/">{e(r["p"]["short"])}</a>' for r in quiet_top) or '없음'}</p>
<p class="note">혼잡도 {e(ci.get("data_time") or "")} 기준, AI 추천 측정 주 {e(snap["week_start"])}. 한 시점의 값이라 시간대에 따라 달라집니다. 매시간 새로 계산합니다.</p>
</section>'''

    body = f'''<header class="top">
<p class="brand"><a href="{SITE}/">붐빔예보</a></p>
<h1>AI가 다 같이 추천한 서울 명소, 지금 가면 붐빌까</h1>
<p class="lede">AI 6곳이 추천하는 서울 46곳의 실시간 혼잡도와 앞으로 12시간 예보를 한 화면에. 덜 붐비는 시간을 골라 바로 길을 찾으세요.</p>
</header>
<main>
{stale}
<form class="ctl" aria-label="보기 조건">
<fieldset><legend>언제</legend><div class="seg" id="when"><button type="button" data-h="0" aria-pressed="true">지금</button></div></fieldset>
<fieldset><legend>어디</legend><div class="seg" id="kind">
<button type="button" data-k="" aria-pressed="true">전체</button><button type="button" data-k="명소" aria-pressed="false">명소</button><button type="button" data-k="쇼핑" aria-pressed="false">쇼핑</button><button type="button" data-k="자연" aria-pressed="false">자연</button></div></fieldset>
<fieldset><legend>순서</legend><div class="seg" id="sort">
<button type="button" data-s="ai" aria-pressed="true">AI 추천 많은 순</button><button type="button" data-s="quiet" aria-pressed="false">덜 붐비는 순</button></div></fieldset>
</form>
<div id="map" class="map" role="img" aria-label="서울 지도에 장소별 혼잡도 표시"></div>
<ol class="list" id="list">
{''.join(lis)}
</ol>
{insight}
</main>
{footer(snap)}
<script>window.BUMBIM={json.dumps({'rows': data_for_js, 'site': SITE, 'week': snap['week_start'], 'crowdTime': ci.get('data_time')}, ensure_ascii=False)};</script>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css">
<script src="https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js"></script>
<script src="{SITE}/app.js"></script>'''
    desc = f'AI 6곳이 추천하는 서울 명소 46곳의 실시간 혼잡도와 12시간 혼잡 예보. {ci.get("data_time") or ""} 기준.'
    open(os.path.join(DIST, 'index.html'), 'w', encoding='utf-8').write(
        page('붐빔예보 — AI가 추천한 서울 명소, 지금 붐빌까', desc, '/', body))

    # ── 장소별 페이지
    for r in rows:
        p, g, c = r['p'], r['g'], r['c']
        os.makedirs(os.path.join(DIST, 'p', p['cd']), exist_ok=True)
        fc_cells = ''.join(
            f'<li class="{LEVEL_CLASS.get(f["level"], "lx")}"><time>{e(f["time"][11:16])}</time><span>{e(f["level"])}</span></li>'
            for f in c.get('forecast', []))
        bt = r['bt']
        if bt:
            advice = f'<p class="advice"><b>{e(bt["time"][11:16])}</b>에 가면 "{e(bt["level"])}"으로 예보됩니다. 지금은 "{e(c.get("level"))}".</p>'
        elif c.get('forecast'):
            advice = f'<p class="advice">앞으로 12시간 동안 지금("{e(c.get("level"))}")보다 한산해지지 않을 것으로 예보됩니다.</p>'
        else:
            advice = f'<p class="advice">지금 "{e(c.get("level") or "정보 없음")}". 시간대별 예보는 다음 갱신 때 나옵니다.</p>'
        ai_rows = []
        for en in g['entities']:
            qs = ''.join(
                f'<li>{gr_link(q_url(q["slug"]), "“" + q["text"] + "”")} <span class="who">{len(q["surfaces"])}/6 · {e(", ".join(q["surfaces"]))}</span></li>'
                for q in en['questions'][:3])
            ai_rows.append(f'''<li class="ent">
<p>{gr_link(ent_url(en["slug"]), en["name"])} — {gr_link("/c/" + en["best_cat"], CAT_NAME.get(en["best_cat"], ""))} {en["rank"]}위</p>
<ul class="qs">{qs}</ul></li>''')
        q = e(p['short'])
        from urllib.parse import quote
        naver = f'https://map.naver.com/p/search/{quote(p["short"])}'
        kakao = f'https://map.kakao.com/link/search/{quote(p["short"])}'
        body = f'''<header class="top">
<p class="brand"><a href="{SITE}/">붐빔예보</a></p>
<h1>{q} <span class="h1sub">지금 {e(c.get("level") or "정보 없음")}</span></h1>
<p class="lede">AI 6곳 중 <b>{r["n"]}곳</b>이 추천하는 곳 · 서울시 기준 장소 「{e(p["area"])}」</p>
</header>
<main class="place" data-cd="{p['cd']}" data-name="{q}">
{stale}
<section aria-labelledby="h-now"><h2 id="h-now">혼잡도</h2>
<p class="now">{crowd_chip(c.get("level"))} 약 {c.get("min", 0):,}~{c.get("max", 0):,}명 <small>({e(c.get("time") or "")} 기준)</small></p>
{advice}
<ol class="strip" aria-label="앞으로 12시간 혼잡 예보">{fc_cells}</ol>
</section>
<section class="act" aria-labelledby="h-go"><h2 id="h-go">가기</h2>
<p><a class="btn" href="{naver}" rel="noopener">네이버 지도로 길찾기</a> <a class="btn" href="{kakao}" rel="noopener">카카오맵</a></p>
<p>{(f'<label>갈 시각 <select id="go-time">' + ''.join(f'<option value="{e(f["time"])}"{" selected" if bt and f["time"] == bt["time"] else ""}>{e(f["time"][11:16])} ({e(f["level"])})</option>' for f in c.get("forecast", [])) + '</select></label> <button class="btn" type="button" id="ics">캘린더에 담기</button> ') if c.get("forecast") else ''}<button class="btn" type="button" id="share">친구에게 보내기</button></p>
</section>
<section aria-labelledby="h-ai"><h2 id="h-ai">AI는 여기를 어떻게 말했나</h2>
<p>AI 서비스 6곳에 아래 질문을 했을 때 이곳을 답에 넣은 서비스: {e(", ".join(g["surfaces"]) or "없음")}</p>
<ul class="ents">{''.join(ai_rows)}</ul>
<p class="note">최근 4주, 측정 주 {e(snap["week_start"])}. 질문과 답변 원문은 링크한 GenRank.com 페이지에서 볼 수 있습니다.</p>
</section>
<p class="back"><a href="{SITE}/">← 서울 46곳 전체 보기</a></p>
</main>
{footer(snap)}
<script src="{SITE}/app.js"></script>'''
        desc = (f'{p["short"]} 지금 {c.get("level") or "정보 없음"}. AI 6곳 중 {r["n"]}곳이 추천. '
                + (f'{bt["time"][11:16]}에 가면 {bt["level"]} 예보.' if bt else '앞으로 12시간 혼잡 예보.'))
        open(os.path.join(DIST, 'p', p['cd'], 'index.html'), 'w', encoding='utf-8').write(
            page(f'{p["short"]} 지금 혼잡도 · AI 6곳 중 {r["n"]}곳 추천 | 붐빔예보', desc, f'/p/{p["cd"]}/', body,
                 og=f'og/{p["cd"]}.png'))

    # ── 공유 그림, sitemap, robots
    import og
    og.make_all(rows, snap, os.path.join(DIST, 'og'))
    now = dt.datetime.now().strftime('%Y-%m-%d')
    urls = [SITE + '/'] + [f'{SITE}/p/{r["p"]["cd"]}/' for r in rows]
    open(os.path.join(DIST, 'sitemap.xml'), 'w', encoding='utf-8').write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + ''.join(f'<url><loc>{u}</loc><lastmod>{now}</lastmod><changefreq>hourly</changefreq></url>\n' for u in urls)
        + '</urlset>\n')
    open(os.path.join(DIST, 'robots.txt'), 'w', encoding='utf-8').write(f'User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n')
    print('pages', len(urls))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.path.insert(0, HERE)
    build()
