"""data/snapshot.json + data/places.json → dist/ 정적 사이트(첫 HTML에 내용이 다 들어 있음).
페이지: / (지도·목록), /p/<장소코드>/ (장소별), /sitemap.xml, /robots.txt, 공유 그림(og/*.png)
"""
import datetime as dt
import html
import glob
import json
import re
import os
import shutil
import sys

import course as course_mod

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('BUMBIM_DATA', os.path.join(HERE, 'data'))
DIST = os.environ.get('BUMBIM_DIST', os.path.join(HERE, 'dist'))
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
<p>출처: <a href="{GR_WEB}" rel="noopener">GenRank.com</a> (AI 추천, 측정 주 {e(snap["week_start"])}) · 서울특별시 실시간 도시데이터(혼잡도, {e(ci.get("data_time") or "")} 기준) · 한국관광공사 관광지 집중률 방문자 추이 예측(30일, 공공데이터포털)</p>
<p>"AI 추천"은 AI 서비스 6곳(ChatGPT, 네이버 AI 브리핑, 네이버 AI탭, Claude, Gemini, 구글 AI 개요)에 같은 질문을 했을 때 이 장소를 말한 곳의 수입니다. 장소의 품질이나 방문객 순위가 아닙니다.</p>
<p>혼잡도는 서울시가 휴대전화 기지국 등으로 추정한 값이고, 집중률은 한국관광공사가 이동통신 방문자 데이터로 예측한 값입니다(높을수록 몰림). 만든 사람: <a href="https://github.com/wevva/bumbim">github.com/wevva/bumbim</a></p>
</footer>'''



def heat_table(cds, by_cd, caption):
    """붐빔 시간표: 장소(행) × 앞으로 12시간(열). 여러 곳을 한눈에 견준다."""
    hours = []
    for cd in cds:
        for f in by_cd[cd]['c'].get('forecast', []):
            if f['time'] not in hours:
                hours.append(f['time'])
    hours = sorted(hours)[:12]
    if not hours:
        return ''
    head = ''.join(f'<th scope="col">{e(h[11:13])}시</th>' for h in hours)
    trs = []
    for cd in cds:
        fc = {f['time']: f['level'] for f in by_cd[cd]['c'].get('forecast', [])}
        cells = ''.join(f'<td class="{LEVEL_CLASS.get(fc.get(h), "lx")}" title="{e(fc.get(h) or "예보 없음")}"><span>{e((fc.get(h) or "-")[:2])}</span></td>' for h in hours)
        trs.append(f'<tr><th scope="row"><a href="{SITE}/p/{cd}/">{e(by_cd[cd]["p"]["short"])}</a></th>{cells}</tr>')
    return f"""<div class="heatwrap"><table class="heat"><caption>{e(caption)}</caption>
<thead><tr><th scope="col">장소</th>{head}</tr></thead><tbody>{''.join(trs)}</tbody></table></div>"""


def course_html(plan_r, by_cd, qtext, slug):
    """덜 붐비는 동선 블록 + 코스 전체 캘린더(알림 포함)용 데이터."""
    if not plan_r:
        return ('<section class="course" aria-labelledby="c-h"><h2 id="c-h">덜 붐비는 동선</h2>'
                '<p class="note">서울시 12시간 혼잡 예보가 들어오면 이 질문의 AI 답으로 덜 붐비는 순서와 시각을 짜 드립니다. 지금은 예보가 없습니다.</p></section>')
    b, nv = plan_r['best'], plan_r['naive']
    steps = []
    for i, st in enumerate(b['stops']):
        mv = f'<span class="mv">이동 약 {st["move_min"]}분</span>' if i else ''
        steps.append(f'<li>{mv}<time>{st["arrive"]:%H:%M}</time> <a href="{SITE}/p/{st["cd"]}/">{e(by_cd[st["cd"]]["p"]["short"])}</a> {crowd_chip(st["level"])}</li>')
    cmp = ''
    if nv:
        nv_txt = ' → '.join(f'{st["arrive"]:%H:%M} {by_cd[st["cd"]]["p"]["short"]}({st["level"]})' for st in nv['stops'])
        if plan_r['saved'] and plan_r['saved'] > 0:
            cmp = f'<p class="cmp">AI가 많이 말한 순서대로 지금 출발하면: {e(nv_txt)}. 순서와 시각만 바꿔 <b>붐빔 {plan_r["saved"]}단계</b>를 줄였습니다.</p>'
        else:
            cmp = f'<p class="cmp">AI가 많이 말한 순서대로 지금 출발해도 이미 가장 덜 붐빕니다: {e(nv_txt)}.</p>'
    data = json.dumps({'title': qtext, 'stops': [{'name': by_cd[st['cd']]['p']['short'], 't': st['arrive'].strftime('%Y-%m-%d %H:%M')} for st in b['stops']]}, ensure_ascii=False)
    return f"""<section class="course" aria-labelledby="c-h"><h2 id="c-h">덜 붐비는 동선</h2>
<p>AI가 이 질문에 답한 곳 중 세 곳을, 서울시 12시간 예보로 덜 붐비는 순서와 시각에 맞췄습니다.</p>
<ol class="steps">{''.join(steps)}</ol>
{cmp}
<p><button class="btn" type="button" id="course-ics" data-course='{e(data)}'>코스를 캘린더에 담기(출발 30분 전 알림)</button> <button class="btn" type="button" id="share">친구에게 보내기</button></p>
<p class="note">이동 시간은 직선거리로 잡은 추정(시속 15km + 환승 10분)입니다. 머무는 시간은 곳마다 90분.</p>
</section>"""


# ── 대신 갈 곳: 관광공사 관광지 이름으로 종류를 가른다(좌표가 없어 '근처'는 같은 구)
KIND_RULES = [
    ('전시', r'박물관|미술관|기념관|전시관|갤러리|과학관|문학관|아트센터'),
    ('궁·유적', r'(^|\s)\S*궁($|\s|\(|과)|종묘|왕릉|성곽|도성|고분|가옥|(?<!의)사당|서원|향교|유적|\S+(?<!센)(?<!놀이)터$'),
    ('공원·자연', r'공원|숲|한강|호수|정원|수목원|둘레길|폭포|생태|습지|^\S+산(\(서울\))?$|^\S+섬$'),
    ('시장·거리', r'시장|거리|골목|마을|\S길$'),
]


SKIP_ALT = re.compile(r'근린공원|어린이공원|체육|자원순환|배수지|유수지|주차|교통공원|교육장|센터$')  # 동네 시설은 '대신 갈 곳'에서 뺌


def kind_of(name):
    n = re.sub(r'\s*\[.*?\]', '', name)
    if '시장' in n:
        return '시장·거리'
    for k, pat in KIND_RULES:
        if re.search(pat, n):
            return k
    return None


def ai_ranked_names(week):
    """GenRank.com 장소 순위(4개 카테고리)에 오른 이름. 이 이름과 겹치는 관광지는 '대신 갈 곳'에서 뺀다."""
    out = set()
    for f in glob.glob(os.path.join(HERE, '.cache', 'genrank', week or '', '*rankings*.json')):
        for x in json.load(open(f, encoding='utf-8')).get('rankings', []):
            out.add(norm_name(x['name']))
    return out


def norm_name(s):
    return re.sub(r'[\s·()\[\]\-]|유네스코|세계유산', '', s).replace('서울', '')


def is_ai_ranked(name, ranked):
    n = norm_name(name)
    return n in ranked or any((len(n) >= 3 and n in g) or (len(g) >= 3 and g in n) for g in ranked)


def fmt_ymd(v):
    return f'{v[:4]}-{v[4:6]}-{v[6:8]}' if v and len(v) == 8 else (v or '')


def jsonld(obj):
    return '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False).replace('</', '<\\/') + '</script>'


def build():
    places = json.load(open(os.path.join(DATA, 'places.json'), encoding='utf-8'))['places']
    snap = json.load(open(os.path.join(DATA, 'snapshot.json'), encoding='utf-8'))
    now_dt = dt.datetime.strptime((snap.get('crowd_info', {}).get('data_time') or snap.get('built_at'))[:16], '%Y-%m-%d %H:%M')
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
    gi = snap.get('genrank_info', {'ok': True})
    if not gi.get('ok', True):
        stale += (f'<p class="warn" role="status">GenRank.com API가 지금 응답하지 않아 측정 주 {e(snap["week_start"])}에 받아 둔 '
                  f'AI 추천을 보여 줍니다. ({e(gi.get("tried_at") or "")}에 다시 시도함)</p>')

    # ── 질문별로 묶기: "AI에게 이렇게 물으면 어디를 답하나"
    by_cd = {r['p']['cd']: r for r in rows}
    questions = {}
    for r in rows:
        for en in r['g']['entities']:
            for q in en['questions']:
                d = questions.setdefault(q['slug'], {'slug': q['slug'], 'text': q['text'], 'places': {}})
                cur = d['places'].get(r['p']['cd'])
                cand = {'cd': r['p']['cd'], 'ent': en['name'], 'slug': en['slug'], 'k': len(q['surfaces']),
                        'surfaces': q['surfaces'], 'mean_rank': q.get('mean_rank') or 99}
                if not cur or (cand['k'], -cand['mean_rank']) > (cur['k'], -cur['mean_rank']):
                    d['places'][r['p']['cd']] = cand
    for d in questions.values():
        d['list'] = sorted(d['places'].values(), key=lambda x: (-x['k'], x['mean_rank']))
        known = [x for x in d['list'] if lvl_idx(by_cd[x['cd']]['c'].get('level')) >= 0]
        d['busy'] = [x for x in known if lvl_idx(by_cd[x['cd']]['c'].get('level')) >= 2]
        d['quiet'] = [x for x in known if by_cd[x['cd']]['c'].get('level') == '여유']
        d['known'] = len(known)
    qlist = sorted(questions.values(), key=lambda d: -len(d['list']))
    featured = [d for d in qlist if len(d['list']) >= 3][:12]
    for d in qlist:  # 질문마다 덜 붐비는 동선 미리 계산(첫 화면에서도 씀)
        cds_q = [x['cd'] for x in d['list']]
        d['plan'] = course_mod.plan(cds_q, {cd: (by_cd[cd]['p']['lat'], by_cd[cd]['p']['lng']) for cd in cds_q},
                                    {cd: [(f['time'], f['level']) for f in by_cd[cd]['c'].get('forecast', [])] for cd in cds_q},
                                    now_dt) if len(cds_q) >= 3 else None

    # ── 이번 주 발견: AI의 답이 몇 곳에 몰려 있나 (질문×AI 서비스 답 건수)
    votes = {}
    for d in qlist:
        for x in d['list']:
            votes[x['cd']] = votes.get(x['cd'], 0) + x['k']
    total_votes = sum(votes.values()) or 1
    top4 = sorted(votes.items(), key=lambda kv: -kv[1])[:4]
    top4_share = round(100 * sum(v for _, v in top4) / total_votes)
    top4_busy = [cd for cd, _ in top4 if lvl_idx(by_cd[cd]['c'].get('level')) >= 2]
    n_places_with_votes = sum(1 for v in votes.values() if v > 0)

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

    # ── 첫 화면 맨 위: 지금 바로 할 일(AI 5곳 이상 추천 + 지금 여유), 누르면 바로 길찾기
    quick = [r for r in rows if r['n'] >= 5 and r['c'].get('level') == '여유'][:3]
    def why(cd):
        best_q = None
        for d in qlist:
            for x in d['list']:
                if x['cd'] == cd and (best_q is None or x['k'] > best_q[1]):
                    best_q = (d, x['k'])
        return best_q
    hero_items = []
    for r in quick:
        w = why(r['p']['cd'])
        from urllib.parse import quote as _q
        hero_items.append(f'<li><a href="{SITE}/p/{r["p"]["cd"]}/"><b>{e(r["p"]["short"])}</b> {crowd_chip(r["c"].get("level"))}</a>'
                          + (f'<small>AI {w[1]}곳이 {gr_link(q_url(w[0]["slug"]), "“" + w[0]["text"] + "”")}에 답한 곳 · 측정 주 {e(snap["week_start"])}</small>' if w else '')
                          + f'<a class="btn go" href="https://map.naver.com/p/search/{_q(r["p"]["short"])}" rel="noopener">지금 길찾기</a></li>')
    best_course_q = next((d for d in featured if d.get('plan') and (d['plan'].get('saved') or 0) > 0), None) or \
        next((d for d in featured if d.get('plan')), None)
    course_line = ''
    if best_course_q:
        b = best_course_q['plan']['best']
        course_line = (f'<p class="hero-course">오늘의 동선 · “{e(best_course_q["text"])}”: '
                       + ' → '.join(f'{st["arrive"]:%H:%M} {e(by_cd[st["cd"]]["p"]["short"])}' for st in b['stops'])
                       + f' <a href="{SITE}/q/{best_course_q["slug"]}/#c-h">코스 보기</a></p>')
    hero = (f'<section class="hero" aria-labelledby="hero-h"><h2 id="hero-h">지금 바로 가기 좋은 곳</h2>'
            + (f'<ol class="hero-list">{"".join(hero_items)}</ol>' if hero_items else '<p>AI가 많이 추천한 곳 가운데 지금 "여유"인 곳이 없습니다. 아래 질문에서 덜 붐비는 시각을 확인하세요.</p>')
            + '</section>')


    # ── AI가 말하는 곳 vs 사람이 몰리는 곳: 서울시 121곳 전부를 AI 답 건수와 실제 혼잡(누적 관측 평균)으로 견줌
    seoul_all = json.load(open(os.path.join(DATA, 'seoul_places.json'), encoding='utf-8'))['places'] \
        if os.path.exists(os.path.join(DATA, 'seoul_places.json')) else [{'cd': r['p']['cd'], 'name': r['p']['area']} for r in rows]
    hist = json.load(open(os.path.join(DATA, 'history.json'), encoding='utf-8')) if os.path.exists(os.path.join(DATA, 'history.json')) else {}
    gap_rows = []
    for sp in seoul_all:
        obs = hist.get(sp['cd'], [])
        if not obs:
            c = snap['crowd'].get(sp['cd'], {})
            if lvl_idx(c.get('level')) >= 0:
                obs = [[c.get('time') or '', lvl_idx(c.get('level'))]]
        if not obs:
            continue
        avg = sum(o[1] for o in obs) / len(obs)
        name = by_cd[sp['cd']]['p']['short'] if sp['cd'] in by_cd else sp['name']
        gap_rows.append({'cd': sp['cd'], 'name': name, 'area': sp['name'], 'votes': votes.get(sp['cd'], 0), 'avg': avg, 'n': len(obs),
                         'mapped': sp['cd'] in by_cd})
    n_obs = max((g['n'] for g in gap_rows), default=0)
    span = sorted({o[0] for v in hist.values() for o in v}) if hist else []
    span_txt = f'{span[0]}~{span[-1]}' if len(span) > 1 else (span[0] if span else (ci.get('data_time') or ''))
    ai_top = sorted([g for g in gap_rows if g['votes'] > 0], key=lambda g: -g['votes'])[:10]
    ai_zero = [g for g in gap_rows if g['votes'] == 0]
    def mean(xs):
        return sum(xs) / len(xs) if xs else 0
    avg_top, avg_zero = mean([g['avg'] for g in ai_top]), mean([g['avg'] for g in ai_zero])
    busy_unseen = sorted(ai_zero, key=lambda g: (-g['avg'], g['name']))[:5]
    quiet_famous = sorted(ai_top, key=lambda g: (g['avg'], -g['votes']))[:5]
    def lvl_word(a):
        return LEVELS[min(3, max(0, round(a)))]
    # 이번 주말(토·일) 관광공사 집중률 예측: AI가 보내는 곳 가운데 주말에 몰릴 곳 / 덜 몰릴 곳
    kn = snap.get('knto', {})
    today = now_dt.date()
    sat = today + dt.timedelta(days=(5 - today.weekday()) % 7)
    wk_days = [f'{sat:%Y%m%d}', f'{sat + dt.timedelta(days=1):%Y%m%d}']
    def wk_rate(cd):
        m = dict(kn.get(cd, []))
        v = [m[d] for d in wk_days if d in m]
        return sum(v) / len(v) if v else None
    wk_rows = [{'cd': r['p']['cd'], 'name': r['p']['short'], 'votes': votes.get(r['p']['cd'], 0), 'rate': wk_rate(r['p']['cd'])}
               for r in rows if wk_rate(r['p']['cd']) is not None and votes.get(r['p']['cd'], 0) > 0]
    wk_top = sorted(wk_rows, key=lambda w: -w['votes'])[:10]
    wk_rest = sorted(wk_rows, key=lambda w: -w['votes'])[10:]
    wk_busy = sorted(wk_rows, key=lambda w: -w['rate'])[:5]
    wk_calm = sorted(wk_rows, key=lambda w: w['rate'])[:5]
    def wl(w):
        ents = by_cd[w['cd']]['g']['entities']
        src = (' · ' + gr_link(ent_url(ents[0]['slug']), 'GenRank.com')) if ents else ''
        return f'<li><a href="{SITE}/p/{w["cd"]}/">{e(w["name"])}</a> <span class="muted">집중률 {w["rate"]:.0f} · AI 답 {w["votes"]}건{src}</span></li>'
    wk_label = f'{sat.month}월 {sat.day}일(토)~{(sat + dt.timedelta(days=1)).day}일(일)'
    # ── 대신 갈 곳: AI가 많이 보내는 곳마다, 같은 구·같은 종류에서 AI 순위에 없고 이번 주말 덜 몰릴 관광지
    kpath = os.path.join(DATA, 'knto.json')
    kall = json.load(open(kpath, encoding='utf-8')) if os.path.exists(kpath) else {}
    ranked = ai_ranked_names(snap.get('week_start'))
    linked = {n for r in rows for n in r['p'].get('knto', [])}
    def name_wk(name):
        m = dict(map(tuple, kall.get(name, {}).get('days', [])))
        v = [m[d] for d in wk_days if d in m]
        return sum(v) / len(v) if v else None
    pool = []
    for name, info in kall.items():
        if name in linked or is_ai_ranked(name, ranked) or kind_of(name) is None or SKIP_ALT.search(name):
            continue
        w = name_wk(name)
        if w is not None:
            pool.append({'name': name, 'gu': info.get('gu'), 'kind': kind_of(name), 'rate': w})
    alts = {}
    for r in rows:
        kn_names = r['p'].get('knto', [])
        pr = wk_rate(r['p']['cd'])
        if not kn_names or pr is None or kn_names[0] not in kall:
            continue
        gu = kall[kn_names[0]].get('gu')
        kind = next((kind_of(n) for n in kn_names if kind_of(n)), None)
        if kind is None:
            continue
        c = sorted([x for x in pool if x['gu'] == gu and x['kind'] == kind and x['rate'] <= pr - 20], key=lambda x: x['rate'])
        if c:
            alts[r['p']['cd']] = {'rate': pr, 'gu': gu, 'kind': kind, 'list': c[:3]}
    from urllib.parse import quote as _qq
    def nav(name):
        return f'https://map.naver.com/p/search/{_qq(re.sub(r"\s*\[.*?\]", "", name))}'
    swap_src = sorted([r for r in rows if r['p']['cd'] in alts and alts[r['p']['cd']]['rate'] >= 75],
                      key=lambda r: -votes.get(r['p']['cd'], 0))[:5]
    pick, used = {}, set()
    for r in sorted(swap_src, key=lambda r: -alts[r['p']['cd']]['rate']):  # 더 붐비는 곳부터 가장 한산한 대안을 가져감
        x = next((y for y in alts[r['p']['cd']]['list'] if y['name'] not in used), None)
        if x:
            pick[r['p']['cd']] = x
            used.add(x['name'])
    swap_items = []
    for r in swap_src:
        a = alts[r['p']['cd']]
        x = pick.get(r['p']['cd'])
        if x is None:
            continue
        ents = r['g']['entities']
        src = (' · ' + gr_link(ent_url(ents[0]['slug']), 'GenRank.com')) if ents else ''
        swap_items.append(f"""<li><p class="from"><a href="{SITE}/p/{r['p']['cd']}/"><b>{e(r['p']['short'])}</b></a> <span class="muted">AI 답 {votes.get(r['p']['cd'], 0)}건{src} · 주말 집중률 {a['rate']:.0f}</span></p>
<p class="to">대신 <b>{e(x['name'])}</b> <span class="muted">같은 {e(a['gu'])} {e(a['kind'])} · 주말 집중률 {x['rate']:.0f}</span> <a class="btn go" href="{nav(x['name'])}" rel="noopener">길찾기</a></p></li>""")
    wk_sec = '' if not wk_rows else f'''<div class="wk"><h3>이번 주말 {e(wk_label)} 예보(한국관광공사)</h3>
<p>AI 답을 가장 많이 받은 10곳의 주말 예상 집중률 평균은 <b>{mean([w["rate"] for w in wk_top]):.0f}</b>, 나머지 AI 추천 장소 {len(wk_rest)}곳은 <b>{mean([w["rate"] for w in wk_rest]):.0f}</b>입니다.</p>
<div class="gapcols"><div><h4>이번 주말 가장 몰릴 곳</h4><ol>{''.join(wl(w) for w in wk_busy)}</ol></div>
<div><h4>AI 추천인데 이번 주말 덜 몰릴 곳</h4><ol>{''.join(wl(w) for w in wk_calm)}</ol></div></div>
<p class="note">집중률 = 한국관광공사가 이동통신 방문자 데이터로 예측한 관광지별 값(높을수록 몰림, {e(fmt_ymd((snap.get("knto_info") or {}).get("base")))} 발표). 장소 하나에 관광지가 여러 개면 평균.</p></div>'''
    swap_sec = '' if not swap_items else f'''<section class="swap" aria-labelledby="swap-h"><h2 id="swap-h">이번 주말, AI가 다 같이 보내는 곳 대신</h2>
<p class="big">AI 서비스 6곳이 많이 추천한 곳은 같은 답을 들은 사람이 몰립니다. 같은 구, 같은 종류에서 AI 답 순위에 없고 이번 주말({e(wk_label)}) 덜 몰릴 곳을 짝지었습니다.</p>
<ol class="swaps">{''.join(swap_items)}</ol>
<p class="note">AI 답 순위에 없음 = GenRank.com 장소 순위 {len(ranked):,}곳(측정 주 {e(snap["week_start"])})과 이름이 겹치지 않음. 주말 집중률 = 한국관광공사 예측(관광지마다 그곳 기준의 값, 높을수록 몰림)이라 서로 다른 곳의 사람 수를 직접 견주는 값은 아닙니다. 같은 구 서울 관광지 {len(kall):,}곳에서 이름으로 종류(전시·궁·유적·공원·자연·시장·거리)를 갈라 골랐습니다.</p>
</section>'''
    def gname(g):
        return f'<a href="{SITE}/p/{g["cd"]}/">{e(g["name"])}</a>' if g['mapped'] else e(g['name'])
    def glink(g):
        if not g['mapped'] or not by_cd[g['cd']]['g']['entities']:
            return ''
        en = by_cd[g['cd']]['g']['entities'][0]
        return ' · ' + gr_link(ent_url(en['slug']), 'GenRank.com')
    gap_sec = f"""<section class="gap" aria-labelledby="gap-h"><h2 id="gap-h">AI가 말하는 곳, 사람이 몰리는 곳</h2>
{wk_sec}
<h3 class="now-h">지금(서울시 실시간 혼잡)</h3>
<p class="big">AI 답을 가장 많이 받은 서울 10곳의 평균 혼잡은 <b>{e(lvl_word(avg_top))}</b>({avg_top:.1f}), AI가 한 번도 말하지 않은 {len(ai_zero)}곳은 <b>{e(lvl_word(avg_zero))}</b>({avg_zero:.1f})입니다.</p>
<div class="gapcols">
<div><h3>사람은 몰리는데 AI는 말하지 않는 곳</h3><ol>{''.join(f'<li>{gname(g)} <span class="muted">AI 답 0건 · 평균 {e(lvl_word(g["avg"]))}</span></li>' for g in busy_unseen)}</ol></div>
<div><h3>AI는 많이 말하는데 한산한 곳</h3><ol>{''.join(f'<li>{gname(g)} <span class="muted">AI 답 {g["votes"]}건{glink(g)} · 평균 {e(lvl_word(g["avg"]))}</span></li>' for g in quiet_famous)}</ol></div>
</div>
<p class="note">혼잡 평균 = 서울시 실시간 도시데이터 혼잡도 4단계(여유 0·보통 1·약간 붐빔 2·붐빔 3)의 관측 평균, 장소마다 최대 {n_obs}회({e(span_txt)}). 매시간 쌓이며 주말이 지나면 주말 값이 들어갑니다. AI 답 건수 = 질문 {len(qlist)}개에 그 장소를 답한 AI 서비스 수의 합(측정 주 {e(snap["week_start"])}). <a href="{SITE}/gap/">서울 {len(gap_rows)}곳 전체 표</a></p>
</section>"""

    def plink(cd):
        return f'<a href="{SITE}/p/{cd}/">{e(by_cd[cd]["p"]["short"])}</a>'

    insight = f"""<section class="find" aria-labelledby="find-h">
<h2 id="find-h">이번 주 발견</h2>
<p class="big">AI 6곳이 서울 나들이 질문 {len(qlist)}개에 낸 답 {total_votes}건 가운데 <b>{top4_share}%</b>가
{', '.join(plink(cd) for cd, _ in top4)} 네 곳에 몰려 있습니다.</p>
<p>AI가 한 번이라도 말한 서울 장소는 {n_places_with_votes}곳입니다. 지금 이 네 곳 가운데 "약간 붐빔" 이상: <b>{len(top4_busy)}곳</b>{(' (' + ', '.join(plink(cd) for cd in top4_busy) + ')') if top4_busy else ''}.</p>
<p>AI 6곳이 모두 추천한 {tk}곳 가운데 지금 "약간 붐빔" 이상은 {tb}곳, AI 3곳 이하만 말한 {lk}곳 가운데서는 {lb}곳. AI가 다 추천했는데 지금 "여유"인 곳: {', '.join(plink(r["p"]["cd"]) for r in quiet_top) or '없음'}</p>
<p class="note">답 건수 = 질문마다 그 장소를 말한 AI 서비스 수의 합(최근 4주, 측정 주 {e(snap["week_start"])}). 혼잡도 {e(ci.get("data_time") or "")} 기준, 매시간 다시 계산합니다.</p>
</section>"""

    qcards = []
    for d in featured:
        busy_n, known_n = len(d['busy']), d['known']
        quiet = [x for x in d['quiet']][:2]
        qcards.append(f"""<li class="q"><a href="{SITE}/q/{d['slug']}/">
<span class="qt">“{e(d['text'])}”</span>
<span class="qa">AI가 답한 {len(d['list'])}곳 · 지금 붐빔 이상 <b>{busy_n}</b>곳{(' · 여유: ' + ', '.join(e(by_cd[x['cd']]['p']['short']) for x in quiet)) if quiet else ''}</span></a>
<span class="qsrc">{gr_link(q_url(d['slug']), 'GenRank.com 질문 원문')} · 측정 주 {e(snap['week_start'])}</span></li>""")

    body = f"""<header class="top">
<p class="brand"><a href="{SITE}/">붐빔예보</a></p>
<h1>AI가 다 같이 추천한 곳, 정말 사람이 몰릴까</h1>
<p class="lede">AI 서비스 6곳이 서울 나들이 질문에 낸 답을 서울시 실시간 혼잡도, 한국관광공사 30일 예측과 맞대 봅니다. AI가 다 같이 보내는 곳이 이번 주말 몰릴 것 같으면 같은 구에서 덜 몰릴 곳을 짝지어 드립니다.</p>
</header>
<main>
{stale}
{swap_sec}
{gap_sec}
{hero}
<section class="back-again" aria-labelledby="again-h"><h2 id="again-h">주말마다 다시 열 이유</h2>
<ol>
<li><b>금요일 저녁 7시, 토·일 아침 9시</b>에 캘린더 알림으로 그 주말 예보가 옵니다. <a class="btn" href="webcal://{SITE.split('://', 1)[1]}/feed.ics">주말 붐빔예보 캘린더 구독</a></li>
<li><b>내 장소</b>에 저장한 곳은 다시 열 때 "지난번 붐빔 → 지금 여유"처럼 바뀐 것부터 보여 줍니다.</li>
<li>AI 답은 매주 새로 재고(측정 주 {e(snap["week_start"])}), 혼잡은 매시간, 관광공사 30일 예보는 매일 바뀝니다.</li>
</ol></section>
<section id="mine" class="mine" hidden aria-labelledby="mine-h"><h2 id="mine-h">내 장소</h2><ul id="mine-list"></ul></section>
<section aria-labelledby="ask-h"><h2 id="ask-h">AI에게 이렇게 물으면</h2>
<ol class="qs-grid">{''.join(qcards)}</ol>
<p class="note">질문 {len(qlist)}개 전체는 아래 장소 페이지마다 이어집니다. 질문과 AI 답변 원문: GenRank.com</p>
</section>
{insight}
<section aria-labelledby="all-h"><h2 id="all-h">서울 46곳 지금</h2>
<form class="ctl" aria-label="보기 조건">
<fieldset><legend>언제</legend><div class="seg" id="when"><button type="button" data-h="0" aria-pressed="true">지금</button></div></fieldset>
<fieldset><legend>어디</legend><div class="seg" id="kind">
<button type="button" data-k="" aria-pressed="true">전체</button><button type="button" data-k="명소" aria-pressed="false">명소</button><button type="button" data-k="쇼핑" aria-pressed="false">쇼핑</button><button type="button" data-k="자연" aria-pressed="false">자연</button></div></fieldset>
<fieldset><legend>순서</legend><div class="seg" id="sort">
<button type="button" data-s="ai" aria-pressed="true">AI 추천 많은 순</button><button type="button" data-s="quiet" aria-pressed="false">덜 붐비는 순</button></div></fieldset>
</form>
<p><button class="btn" type="button" id="play">앞으로 6시간 재생</button></p>
<div id="map" class="map" role="img" aria-label="서울 지도에 장소별 혼잡도 표시"></div>
<p id="empty" class="note" hidden>고른 조건에 맞는 장소가 없습니다. '어디'를 '전체'로 바꿔 보세요.</p>
<ol class="list" id="list">
{''.join(lis)}
</ol>
</section>
</main>
{footer(snap)}
<script>window.BUMBIM={json.dumps({'rows': data_for_js, 'site': SITE, 'week': snap['week_start'], 'crowdTime': ci.get('data_time')}, ensure_ascii=False)};</script>
<script src="{SITE}/app.js" defer></script>"""
    desc = f'AI 6곳이 추천하는 서울 명소 46곳의 실시간 혼잡도와 12시간 혼잡 예보. {ci.get("data_time") or ""} 기준.'
    open(os.path.join(DIST, 'index.html'), 'w', encoding='utf-8').write(
        page(f'AI가 다 같이 추천한 서울 명소, 지금 {sum(1 for r in rows if lvl_idx(r["c"].get("level")) >= 2)}곳 붐빔 | 붐빔예보', desc, '/', body))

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
        kd = kn.get(p['cd'], [])
        kn_sec = ''
        a = alts.get(p['cd'])
        alt_html = '' if not a else ('<h3>이번 주말 대신 갈 곳</h3><p>같은 ' + e(a['gu']) + ' ' + e(a['kind']) + ' 가운데 AI 답 순위에 없고 주말 집중률이 낮은 곳</p><ul class="alts">'
            + ''.join(f'<li><b>{e(x["name"])}</b> <span class="muted">주말 집중률 {x["rate"]:.0f}</span> <a class="btn go" href="{nav(x["name"])}" rel="noopener">길찾기</a></li>' for x in a['list']) + '</ul>')
        if kd:
            wkd = [d for d in kd if dt.datetime.strptime(d[0], '%Y%m%d').weekday() >= 5]
            calm = min(wkd, key=lambda d: d[1]) if wkd else None
            peak = max(kd, key=lambda d: d[1])
            def dlabel(ymd):
                x = dt.datetime.strptime(ymd, '%Y%m%d')
                return f'{x.month}/{x.day}({"월화수목금토일"[x.weekday()]})'
            bars = ''.join(f'<li class="{"we" if dt.datetime.strptime(d[0], "%Y%m%d").weekday() >= 5 else ""}{" calm" if calm and d[0] == calm[0] else ""}" '
                           f'title="{dlabel(d[0])} 집중률 {d[1]:.0f}"><span style="height:{max(4, d[1]):.0f}%"></span><small{' class="r"' if i >= len(kd) - 4 else ''}>{dlabel(d[0]) if i % 7 == 0 else ""}</small></li>'
                           for i, d in enumerate(kd))
            kn_sec = f'''<section aria-labelledby="h-30"><h2 id="h-30">앞으로 30일, 언제 덜 몰릴까</h2>
<p class="advice">{(f'주말 가운데 가장 덜 몰릴 날은 <b>{dlabel(calm[0])}</b>(집중률 {calm[1]:.0f})입니다. ') if calm else ''}가장 몰릴 날은 {dlabel(peak[0])}(집중률 {peak[1]:.0f}).</p>
<ol class="days" aria-label="앞으로 30일 집중률 예측">{bars}</ol>
<p class="note">한국관광공사 관광지 집중률 예측({e(", ".join(p.get("knto", [])))}), 높을수록 몰림. 진한 막대는 주말, 초록 막대가 주말 중 가장 덜 몰릴 날.</p>
{alt_html}
</section>'''
        ai_rows = []
        for en in g['entities']:
            qs = ''.join(
                f'<li><a href="{SITE}/q/{q["slug"]}/">“{e(q["text"])}”</a> <span class="who">{len(q["surfaces"])}/6 · {e(", ".join(q["surfaces"]))} · {gr_link(q_url(q["slug"]), "원문")}</span></li>'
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
<main class="place" data-cd="{p['cd']}" data-name="{q}" data-level="{e(c.get('level') or '')}">
{stale}
<section aria-labelledby="h-now"><h2 id="h-now">혼잡도</h2>
<p class="now">{crowd_chip(c.get("level"))} 약 {c.get("min", 0):,}~{c.get("max", 0):,}명 <small>({e(c.get("time") or "")} 기준)</small></p>
{advice}
<ol class="strip" aria-label="앞으로 12시간 혼잡 예보">{fc_cells}</ol>
</section>
{kn_sec}
<section class="act" aria-labelledby="h-go"><h2 id="h-go">가기</h2>
<p><a class="btn" href="{naver}" rel="noopener">네이버 지도로 길찾기</a> <a class="btn" href="{kakao}" rel="noopener">카카오맵</a></p>
<p>{(f'<label>갈 시각 <select id="go-time">' + ''.join(f'<option value="{e(f["time"])}"{" selected" if bt and f["time"] == bt["time"] else ""}>{e(f["time"][11:16])} ({e(f["level"])})</option>' for f in c.get("forecast", [])) + '</select></label> <button class="btn" type="button" id="ics">캘린더에 담기</button> ') if c.get("forecast") else ''}<button class="btn" type="button" id="share">친구에게 보내기</button> <button class="btn" type="button" id="save" aria-pressed="false">내 장소에 저장</button></p>
</section>
<section aria-labelledby="h-ai"><h2 id="h-ai">AI는 여기를 어떻게 말했나</h2>
<p>AI 서비스 6곳에 아래 질문을 했을 때 이곳을 답에 넣은 서비스: {e(", ".join(g["surfaces"]) or "없음")}</p>
<ul class="ents">{''.join(ai_rows)}</ul>
<p class="note">최근 4주, 측정 주 {e(snap["week_start"])}. 질문과 답변 원문은 링크한 GenRank.com 페이지에서 볼 수 있습니다.</p>
</section>
<p class="back"><a href="{SITE}/">← 서울 46곳 전체 보기</a></p>
</main>
{footer(snap)}
{jsonld({'@context': 'https://schema.org', '@type': 'TouristAttraction', 'name': p['short'], 'url': SITE + '/p/' + p['cd'] + '/', 'geo': {'@type': 'GeoCoordinates', 'latitude': p['lat'], 'longitude': p['lng']}, 'containedInPlace': {'@type': 'City', 'name': '서울'}})}
<script src="{SITE}/app.js" defer></script>'''
        desc = (f'{p["short"]} 지금 {c.get("level") or "정보 없음"}. AI 6곳 중 {r["n"]}곳이 추천. '
                + (f'{bt["time"][11:16]}에 가면 {bt["level"]} 예보.' if bt else '앞으로 12시간 혼잡 예보.'))
        open(os.path.join(DIST, 'p', p['cd'], 'index.html'), 'w', encoding='utf-8').write(
            page(f'{p["short"]} 지금 혼잡도 · AI 6곳 중 {r["n"]}곳 추천 | 붐빔예보', desc, f'/p/{p["cd"]}/', body,
                 og=f'og/{p["cd"]}.png'))

    # ── 질문별 페이지: AI의 답 + 지금 혼잡도
    for d in qlist:
        os.makedirs(os.path.join(DIST, 'q', d['slug']), exist_ok=True)
        lis_q = []
        for i, x in enumerate(d['list'], 1):
            rr = by_cd[x['cd']]
            c = rr['c']
            bt = rr['bt']
            lis_q.append(f"""<li class="row"><a class="rowlink" href="{SITE}/p/{x['cd']}/">
<span class="nm">{e(rr['p']['short'])}<small>AI가 말한 이름: {e(x['ent'])}</small></span>
<span class="ai">{ai_meter(x['k'])}</span>
<span class="cr">{crowd_chip(c.get('level'))}</span>
{f'<span class="bt">{e(bt["time"][11:16])}부터 {e(bt["level"])}</span>' if bt else ''}
</a><span class="src">{e(', '.join(x['surfaces']))} · {gr_link(ent_url(x['slug']), 'GenRank.com에서 보기')}</span></li>""")
        busy_n = len(d['busy'])
        quiet = d['quiet']
        if quiet:
            go = '지금 바로 가기 좋은 곳(여유): ' + ', '.join(f'<a href="{SITE}/p/{x["cd"]}/">{e(by_cd[x["cd"]]["p"]["short"])}</a>' for x in quiet)
        else:
            go = '지금 "여유"인 곳이 없습니다. 장소를 눌러 덜 붐비는 시각을 확인하세요.'
        first = d['list'][0]
        first_lv = by_cd[first['cd']]['c'].get('level') or '정보 없음'
        cds_q = [x['cd'] for x in d['list']]
        pr = d['plan']
        cblock = course_html(pr, by_cd, d['text'], d['slug']) if len(cds_q) >= 3 else ''
        heat = heat_table(cds_q[:10], by_cd, f'붐빔 시간표: AI 답 상위 {min(10, len(cds_q))}곳의 앞으로 12시간')
        body = f"""<header class="top">
<p class="brand"><a href="{SITE}/">붐빔예보</a></p>
<p class="ask">AI에게 물었습니다</p>
<h1>“{e(d['text'])}”</h1>
<p class="lede">AI 서비스 6곳이 서울에서 답한 곳 {len(d['list'])}곳 · 지금 "약간 붐빔" 이상 <b>{busy_n}곳</b> · AI가 가장 많이 말한 곳 「{e(by_cd[first['cd']]['p']['short'])}」 지금 "{e(first_lv)}"</p>
</header>
<main>
{stale}
<p class="advice">{go}</p>
{heat}
<h2>AI가 답한 곳 {len(d['list'])}곳</h2>
<ol class="list">{''.join(lis_q) or '<li class="row">이 질문에 AI가 답한 서울 장소가 이번 주에는 없습니다.</li>'}</ol>
{('<details class="more"><summary>덜 붐비는 순서로 세 곳 돌기(참고)</summary>' + cblock + '</details>') if cblock else ''}
<p class="note">AI 수 = 이 질문에 그 장소를 답한 AI 서비스 수(최근 4주, 측정 주 {e(snap['week_start'])}). 질문과 AI별 답변 원문: {gr_link(q_url(d['slug']), 'GenRank.com 질문 페이지')}. 혼잡도 {e(ci.get('data_time') or '')} 기준.</p>
<p class="back"><a href="{SITE}/">← 다른 질문 보기</a></p>
</main>
{footer(snap)}
{jsonld({'@context': 'https://schema.org', '@type': 'ItemList', 'name': 'AI에게 “' + d['text'] + '”라고 물었을 때 답한 서울 장소', 'itemListElement': [{'@type': 'ListItem', 'position': i, 'item': {'@type': 'TouristAttraction', 'name': by_cd[x['cd']]['p']['short'], 'url': SITE + '/p/' + x['cd'] + '/', 'geo': {'@type': 'GeoCoordinates', 'latitude': by_cd[x['cd']]['p']['lat'], 'longitude': by_cd[x['cd']]['p']['lng']}}} for i, x in enumerate(d['list'], 1)]})}
<script src="{SITE}/app.js" defer></script>"""
        desc = f'AI에게 “{d["text"]}”라고 물으면 나오는 서울 {len(d["list"])}곳, 지금 {busy_n}곳이 붐빔 이상. 실시간 혼잡도와 덜 붐비는 시각.'
        open(os.path.join(DIST, 'q', d['slug'], 'index.html'), 'w', encoding='utf-8').write(
            page(f'“{d["text"]}” AI가 답한 서울 {len(d["list"])}곳, 지금 {busy_n}곳 붐빔 | 붐빔예보', desc, f'/q/{d["slug"]}/', body,
                 og=f'og/q-{d["slug"]}.png'))

    # ── /gap/ : 서울 121곳 전체 표
    os.makedirs(os.path.join(DIST, 'gap'), exist_ok=True)
    trs = ''.join(f'<tr><th scope="row">{gname(g)}<small> {e(g["area"]) if g["mapped"] else ""}</small></th><td>{g["votes"]}{glink(g)}</td><td class="{LEVEL_CLASS.get(lvl_word(g["avg"]))}">{e(lvl_word(g["avg"]))} <small>{g["avg"]:.1f}</small></td><td>{g["n"]}</td></tr>'
                  for g in sorted(gap_rows, key=lambda g: (-g['votes'], -g['avg'])))
    body = f"""<header class="top"><p class="brand"><a href="{SITE}/">붐빔예보</a></p>
<h1>AI가 말하는 서울, 사람이 몰리는 서울</h1>
<p class="lede">서울시가 혼잡도를 재는 {len(gap_rows)}곳을 AI 답 건수와 실제 혼잡 평균으로 나란히 놓았습니다. AI 답 상위 10곳 평균 {e(lvl_word(avg_top))}({avg_top:.1f}), AI가 말하지 않은 {len(ai_zero)}곳 평균 {e(lvl_word(avg_zero))}({avg_zero:.1f}).</p></header>
<main>{stale}
<div class="heatwrap"><table class="gaptable"><caption>AI 답 건수 많은 순. 혼잡 평균은 관측 {e(span_txt)}</caption>
<thead><tr><th scope="col">장소</th><th scope="col">AI 답</th><th scope="col">혼잡 평균</th><th scope="col">관측 수</th></tr></thead><tbody>{trs}</tbody></table></div>
<p class="note">AI 답 건수 = GenRank.com 질문 {len(qlist)}개에 그 장소를 답한 AI 서비스 수의 합(측정 주 {e(snap["week_start"])}). 혼잡 평균 = 서울특별시 실시간 도시데이터 4단계 관측 평균. 서울시 장소는 넓이가 서로 달라 인구 수 대신 단계를 씁니다.</p>
<p class="back"><a href="{SITE}/">← 붐빔예보 첫 화면</a></p></main>
{footer(snap)}"""
    open(os.path.join(DIST, 'gap', 'index.html'), 'w', encoding='utf-8').write(
        page(f'AI가 말하는 서울 vs 사람이 몰리는 서울: {len(gap_rows)}곳 | 붐빔예보',
             f'AI 답 상위 10곳 평균 혼잡 {lvl_word(avg_top)}, AI가 말하지 않은 {len(ai_zero)}곳 평균 {lvl_word(avg_zero)}. 서울시 실시간 도시데이터와 GenRank.com.', '/gap/', body))

    # ── 주말 붐빔예보 캘린더 구독(feed.ics): 매시간 다시 만들어 구독한 캘린더가 새 내용으로 바뀜
    def ics_text(t):
        return t.replace('\\', '\\\\').replace(',', '\\,').replace(';', '\\;').replace('\n', '\\n')
    base = now_dt.date()
    fri = base + dt.timedelta(days=(4 - base.weekday()) % 7)
    go_list = ', '.join(r['p']['short'] for r in quick) or '지금 여유인 AI 추천 장소 없음'
    avoid = ', '.join(g['name'] for g in sorted(ai_top, key=lambda g: -g['avg'])[:3])
    unseen = ', '.join(g['name'] for g in busy_unseen[:3])
    desc_txt = (f'AI가 많이 보내는데 붐비는 편: {avoid}\n지금 바로 가기 좋은 곳(AI 추천 + 여유): {go_list}\n'
                f'사람은 몰리는데 AI는 말하지 않는 곳: {unseen}\n'
                + (f'이번 주말 가장 몰릴 곳(관광공사 예측): {", ".join(w["name"] for w in wk_busy[:3])}\nAI 추천인데 덜 몰릴 곳: {", ".join(w["name"] for w in wk_calm[:3])}\n' if wk_rows else '')
                + f'혼잡 {ci.get("data_time") or ""} 기준, AI 측정 주 {snap["week_start"]}. 출처: GenRank.com, 서울시 실시간 도시데이터, 한국관광공사\n{SITE}/')
    events = []
    for day, hh, title in [(fri, 19, '이번 주말 붐빔예보'), (fri + dt.timedelta(days=1), 9, '토요일 아침 붐빔예보'), (fri + dt.timedelta(days=2), 9, '일요일 아침 붐빔예보')]:
        st = dt.datetime.combine(day, dt.time(hh, 0))
        events += ['BEGIN:VEVENT', f'UID:bumbim-{day:%Y%m%d}-{hh}@wevva.github.io', f'DTSTAMP:{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}',
                   f'DTSTART;TZID=Asia/Seoul:{st:%Y%m%dT%H%M%S}', f'DTEND;TZID=Asia/Seoul:{st + dt.timedelta(minutes=15):%Y%m%dT%H%M%S}',
                   f'SUMMARY:{ics_text(title)}', f'DESCRIPTION:{ics_text(desc_txt)}', f'URL:{SITE}/', 'END:VEVENT']
    open(os.path.join(DIST, 'feed.ics'), 'w', encoding='utf-8', newline='').write('\r\n'.join(
        ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//bumbim//KO', 'X-WR-CALNAME:붐빔예보 주말', 'X-WR-TIMEZONE:Asia/Seoul',
         'REFRESH-INTERVAL;VALUE=DURATION:PT6H', 'X-PUBLISHED-TTL:PT6H'] + events + ['END:VCALENDAR']) + '\r\n')

    # ── 공유 그림, sitemap, robots
    import og
    og.make_all(rows, snap, os.path.join(DIST, 'og'))
    og.question_cards(qlist, by_cd, snap, os.path.join(DIST, 'og'))
    now = dt.datetime.now().strftime('%Y-%m-%d')
    urls = [SITE + '/'] + [f'{SITE}/p/{r["p"]["cd"]}/' for r in rows] + [f'{SITE}/q/{d["slug"]}/' for d in qlist] + [f'{SITE}/gap/']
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
