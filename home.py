"""첫 화면(붙여넣기 → 쉬는 날 → 덜 몰리는 날)과 plan.json, 장소 이름표 페이지(/places/)를 만든다.
비교는 언제나 같은 장소의 날짜끼리만 한다. 화면의 첫 결과는 여기서 HTML로 미리 만들고, 붙여넣은 뒤에는 static/plan.js 가 같은 규칙으로 다시 그린다."""
import collections
import datetime as dt
import hashlib
import html
import json
import os
import re
from urllib.parse import quote

import closed_days
import slips
import visit

e = html.escape
W = '월화수목금토일'
GR = 'https://www.genrank.com/ko-kr'


def day_ko(d):
    return f'{d.month}월 {d.day}일({W[d.weekday()]})'


def place_answers():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'place_answers.json'), encoding='utf-8') as fh:
        return json.load(fh)


def asset(name):
    """파일 내용으로 만든 꼬리표. 새로 배포한 화면이 브라우저에 남은 옛 스크립트를 쓰지 않게 한다."""
    return hashlib.sha1(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', name), 'rb').read()).hexdigest()[:8]


def call_slug(n):
    return n.replace(' ', '-')


def plan_data(kall, snap, today, site):
    """plan.js 가 쓰는 데이터: 날짜 목록, 장소마다 별칭·날짜별 집중률·날짜별 휴관(1 쉼, 0 엶, null 모름).
    mw = m을 센 측정 주(문장 판정이 필요해 답 표 wk보다 늦게 바뀔 수 있어 따로 적는다).
    m = GenRank.com 답 원문에서 센 [추천한 AI 수, 추천한 답 수, 쉬는 요일을 맞게 말한 답 수(요일을 정해 쉬지 않으면 null)]."""
    days = [f'{today + dt.timedelta(days=i):%Y%m%d}' for i in range(30)]  # 예보가 하루 이틀 짧거나 못 받은 날도 휴관일은 30일 모두 본다
    dates = [dt.date(int(x[:4]), int(x[4:6]), int(x[6:])) for x in days]
    ents = {en['name']: en['slug'] for v in snap['genrank'].values() for en in v['entities']}
    pa = place_answers()
    pl = []
    for x in visit.entries():
        a = pa['places'].get(x['name'])
        slug = a['slug'] if a else ents.get(x['ent'])
        m = dict(map(tuple, kall.get(x['knto'], {}).get('days', []))) if x['knto'] else {}
        r = visit.RULES[x['rule']]
        c = [visit.closed(x['rule'], d) for d in dates]
        pl.append({'n': x['name'], 'a': x['alias'], 'k': x['knto'] if m else None, 'r': [round(m[d]) if d in m else None for d in days] if m else None,
                   'c': [None if v is None else int(v) for v in c], 'w': r.get('wd'), 't': r['txt'], 'p': r.get('part'), 'src': r.get('src'), 'by': r.get('by'), 'o': int(bool(r.get('open'))),
                   'u': f'{site}/p/{x["cd"]}/' if x['cd'] else None, 'g': f'{GR}/e/{quote(slug)}' if slug else None,
                   'l': f'{site}/call/{quote(call_slug(x["name"]))}/' if r.get('src') else None,
                   'm': [a['ai'], a['n'], a['right']] if a else None})
    num = {p['n']: n for n, p in enumerate(pl)}
    sl = slips.load()
    qs = [{'s': s, 't': q['t'], 'a': [[sl['weeks'].index(w), AI.index(ai), [num[x] for x in names]] for w, ai, names in q['a']]} for s, q in sl['q'].items() if len(q['a']) >= 12]
    qs.sort(key=lambda q: (-sum(any(pl[x]['w'] is not None for x in a[2]) for a in q['a']), q['t']))   # 요일을 정해 쉬는 곳이 많이 나온 질문부터
    return {'days': [d.isoformat() for d in dates], 'places': pl, 'wk': sl['weeks'], 'qs': qs, 'week': snap['week_start'], 'weeks': len(pa['weeks']), 'mw': f'{pa["weeks"][0]}~{pa["weeks"][-1][5:]}', 'checked': visit.CHECKED,
            'base': (snap.get('knto_info') or {}).get('base')}


def score(ps, i):
    """그날 일정 점수: (쉬는 곳 수, 장소마다 '그 장소의 30일 중 몇 번째로 낮은 날인가'의 평균). 집중률 값 자체를 장소끼리 더하지 않는다."""
    shut = sum(p['c'][i] == 1 for p in ps)
    ranks = []
    for p in ps:
        if p['r'] and p['r'][i] is not None:
            v = [x for x in p['r'] if x is not None]
            ranks.append(sum(x < p['r'][i] for x in v) / len(v))
    return shut, round(sum(ranks) / len(ranks), 9) if ranks else 1


def best_day(data, ps, i, weekend=False):
    idx = [j for j, d in enumerate(data['days']) if not weekend or dt.date.fromisoformat(d).weekday() >= 5]
    return min(idx, key=lambda j: (*score(ps, j), j)) if idx else i


def better(ps, i, j):
    """쉬는 곳이 줄지도, 덜 몰리지도 않으면 옮기라고 하지 않는다."""
    return score(ps, j) < score(ps, i)


def lower_count(ps, i, j):
    both = [p for p in ps if p['r'] and p['r'][i] is not None and p['r'][j] is not None]
    return sum(p['r'][j] < p['r'][i] for p in both), sum(p['r'][j] > p['r'][i] for p in both), len(both)


def windows(text, spans):
    """장소가 처음 나온 자리의 앞 18자, 뒤 46자를 같은 줄 안에서 자른다. 겹치면 잇는다. plan.js windows() 와 같은 규칙."""
    out = []
    for s, t in spans:
        ls, le = text.rfind('\n', 0, s) + 1, text.find('\n', t)
        le = len(text) if le < 0 else le
        a, b = max(ls, s - 18), min(le, t + 46)
        if a > ls and text.find(' ', a, s) >= 0:
            a = text.find(' ', a, s) + 1
        if b < le and text.rfind(' ', t, b) >= 0:
            b = text.rfind(' ', t, b)
        if out and a <= out[-1]['b'] and out[-1]['ls'] == ls:
            out[-1].update(b=max(b, out[-1]['b']), tail=max(b, out[-1]['b']) < le)
            out[-1]['at'].append((s, t))
        else:
            out.append({'a': a, 'b': b, 'ls': ls, 'head': a > ls, 'tail': b < le, 'at': [(s, t)]})
    return out


def clean(t):
    return re.sub(r'\s+', ' ', re.sub(r'[*_#`|]', '', t))


def scene_html(data, text, spans, i):
    """AI 답 위에 쉬는 날 도장. plan.js drawScene() 과 같은 구조. spans: (장소, 시작, 끝)."""
    day = day_ko(dt.date.fromisoformat(data['days'][i]))
    by = {s: p for p, s, _ in spans}
    shut = sum(p['c'][i] == 1 for p, _, _ in spans)
    head = f'{day}에 가면 <b>쉽니다</b>' if shut and len(spans) == 1 else f'{day}에 가면 {len(spans)}곳 가운데 <b>{shut}곳이 쉽니다</b>' if shut else f'{day}, 쉬는 날로 확인된 곳은 없습니다'
    ps = ''
    for w in windows(text, [(s, t) for _, s, t in spans]):
        k, h = w['a'], '…' if w['head'] else ''
        for s, t in w['at']:
            off = by[s]['c'][i] == 1
            josa = re.match(r'[*_]*(?:은|는|이|가|을|를|의|에|과|와|도|로|으로|에서)(?=[\s,.]|$)', text[t:w['b']]) if off else None  # 도장은 조사 뒤에
            josa = josa.group() if josa else ''
            h += e(clean(text[k:s])) + f'<b class="hit{" shut" if off else ""}">{e(clean(text[s:t]))}</b>{clean(josa)}' + (f'<span class="stamp"><small>{day}</small> 쉽니다</span>' if off else '')
            k = t + len(josa)
        ps += f'<p>{h}{e(clean(text[k:w["b"]]))}{"…" if w["tail"] else ""}</p>'
    return f'<h2 id="scene-h">{head}</h2><div class="paper">{ps}</div>'


AI = ['ChatGPT', 'Claude', 'Gemini', '구글 AI 개요', '네이버 AI 브리핑', '네이버 AI탭']
AI_SHORT = ['ChatGPT', 'Claude', 'Gemini', '구글', '네이버', 'AI탭']


def slip_hits(data, q, i):
    """그 질문의 답 가운데 그날 쉬는 곳이 한 곳이라도 나온 답의 수."""
    return sum(any(data['places'][x]['c'][i] == 1 for x in a[2]) for a in q['a'])


def door_list(data, q):
    """그 질문의 답에 많이 나온 곳 여섯. 휴관일을 공식 안내에서 확인한 곳부터. plan.js doorList() 와 같은 규칙."""
    c = collections.Counter(x for a in q['a'] for x in a[2])
    return sorted(c, key=lambda x: (not data['places'][x]['src'], -c[x], x))[:6], c


def iam(n):
    """이에요/예요. plan 화면의 call.js iam() 과 같은 규칙."""
    c = ord(n[-1])
    return n + ('이에요' if ((c - 0xAC00) % 28 if 0xAC00 <= c <= 0xD7A3 else n[-1] in '013678') else '예요')


def next_open(p, i):
    return next((k for k in range(i + 1, len(p['c'])) if p['c'][k] == 0), None) if p['c'][i] == 1 else None


def call_lines(p, days, i, weeks):
    """추천받은 장소가 전화로 하는 말. 추천 수는 GenRank.com 답, 쉬는 날은 공식 안내. call.js lines() 와 같은 문장."""
    say = lambda d: f'{d.month}월 {d.day}일 {W[d.weekday()]}요일'
    c, k = p['c'][i], next_open(p, i)
    out = [f'여보세요, {iam(p["n"])}.']
    out.append(f'AI가 {weeks}주 동안 저를 {p["m"][1]}번 추천했어요.' + ('' if p['m'][2] is None else f' 쉬는 요일을 맞게 알려 준 건 {p["m"][2]}번이고요.') if p['m'] else '요즘 AI 답에는 제가 안 나와요.')
    out.append(f'그런데 저 {say(days[i])}에는 쉬어요.' if c == 1 else '제가 쉬는 날은 아직 확인되지 않았어요. 오기 전에 꼭 알아봐 주세요.' if c is None else '저는 정해진 휴관일이 없어요.' if p['o'] else f'{say(days[i])}에는 문 열어요.')
    if c == 1:
        out.append(f'{say(days[k])}에 오세요. 기다릴게요.' if k is not None else '앞으로 30일 안에는 여는 날을 찾지 못했어요.')
    elif c == 0:
        out.append('오기 전에 휴관 공지를 한 번만 더 봐 주세요.')
    return out


def call_html(data, p, i, one=None):
    """전화 한 통. one = 첫 화면 주소(전화 페이지일 때). static/call.js draw() 와 같은 구조."""
    days = [dt.date.fromisoformat(d) for d in data['days']]
    k = next_open(p, i)
    t = i if k is None else k
    h = 'h1' if one else 'h2'
    said = ''.join(f'<li class="{"no" if p["c"][i] == 1 and n == 2 else ""}">{e(x)}</li>' for n, x in enumerate(call_lines(p, days, i, data['weeks'])))
    if k is None:
        go = f'<a class="btn" href="https://map.naver.com/p/search/{quote(p["n"])}" rel="noopener">길찾기</a>'
    elif one:
        go = f'<a class="btn" href="{one}#d={data["days"][k]}&amp;p={quote(p["n"])}" rel="noopener">{day_ko(days[k])} 일정 보기</a>'
    else:
        go = f'<button type="button" class="btn" data-c="" data-d="{k}">{day_ko(days[k])}로 바꾸기</button>'
    gr = f'<a href="{p["g"]}" rel="noopener">GenRank.com: AI {p["m"][0]}곳이 {p["m"][1]}번 추천</a> <span>측정 주 {data["mw"]}</span>' if p['m'] and p['g'] else f'<a href="{p["g"]}" rel="noopener">GenRank.com에서 보기</a>' if p['g'] else '최근 AI 답에는 나오지 않음'
    src = f'<a href="{e(p["src"])}" rel="noopener">{e(p["by"])} 안내</a>' if p['src'] else '가진 자료'
    return (f'<section class="call ring" aria-labelledby="call-n"><p class="ct">전화가 왔어요</p><{h} id="call-n">{e(p["n"])}</{h}><p class="cd">{day_ko(days[i])}에 갈 곳</p>'
            '<div class="cb"><button type="button" class="btn yes" data-c="take">받기</button><button type="button" class="btn" data-c="read">글로 보기</button><button type="button" class="btn" data-c="end">끊기</button></div>'
            f'<ol class="said">{said}</ol><div class="ca">{go}<button type="button" class="btn" data-c="share">가족에게 이 전화 보내기</button>'
            + ('<button type="button" class="btn" data-c="later">가기 전날 저녁 8시에 또 받기</button>' if t > 0 and p['c'][t] != 1 else '')
            + f'</div><p class="cw">{gr}</p><p class="cn">장소가 직접 거는 전화가 아닙니다. 붐빔예보가 {src}를 대신 읽습니다.</p></section>')


def caller(data, q, i):
    """처음 전화를 거는 곳: 그날 쉬는 곳 가운데 가장 많이 추천된 곳."""
    ls, _ = door_list(data, q)
    return next((x for x in ls if data['places'][x]['c'][i] == 1), ls[0])


def call_page(site, data, p):
    """/call/<장소>/ 가족에게 보내는 전화 한 통. 날짜는 주소의 # 뒤에서 읽는다."""
    days = [dt.date.fromisoformat(d) for d in data['days']]
    i = next((n for n in range(1, len(days)) if p['c'][n] == 1), 1)
    off = ', '.join(day_ko(d) for d, c in zip(days, p['c']) if c == 1)
    x = data['places'].index(p)
    qs = [q for q in data['qs'] if any(x in a[2] for a in q['a'])][:5]
    ql = ''.join(f'<li><a href="{GR}/q/{quote(q["s"])}" rel="noopener">{e(q["t"])}</a> 답 {len(q["a"])}건 중 {sum(x in a[2] for a in q["a"])}건</li>' for q in qs)
    st = {'p': p, 'days': data['days'], 'i': i, 'weeks': data['weeks'], 'week': data['mw'], 'one': 1}
    return f'''<main class="one"><p class="note" id="late" role="status" hidden></p><div id="callbox">{call_html(data, p, i, site + "/")}</div>
<h2>앞으로 30일 동안 쉬는 날</h2>
<p>{off or "없습니다"}. <a href="{e(p["src"])}" rel="noopener">{e(p["t"])}</a></p>
{f"<h2>AI가 이 질문에 {e(p['n'])} 추천</h2><ul>{ql}</ul><p class='note'>출처: GenRank.com, 측정 주 {data['wk'][0]}~{data['wk'][-1][5:]}</p>" if ql else ""}
<p><a class="btn" href="{site}/">내가 받은 AI 답도 확인하기</a></p></main>
<script>window.HOME_URL={json.dumps(site + "/")};</script>
<script type="application/json" id="one">{json.dumps(st, ensure_ascii=False).replace("<", chr(92) + "u003c")}</script>
<script src="{site}/call.js?v={asset("call.js")}" defer></script>'''


def doors_html(data, q, i):
    """장소 하나 = 문 하나. 쉬는 날이면 닫힌 문에 팻말이 걸린다."""
    ls, c = door_list(data, q)
    on = caller(data, q, i)
    out = ''
    for x in ls:
        p = data['places'][x]
        s = p['c'][i]
        cls, lab, sign = ('shut', '쉬는 날', '쉽니다') if s == 1 else ('unk', '휴관일 확인 못 함', '모름') if s is None else ('open', '여는 날', '엽니다')
        out += (f'<div class="dw"><button type="button" class="door {cls}{" on" if x == on else ""}" data-p="{x}" aria-pressed="{"true" if x == on else "false"}" aria-label="{e(p["n"])}, {lab}, 답 {len(q["a"])}건 중 {c[x]}건이 추천">'
                f'<b>{e(p["n"])}</b><span class="leaf"><em>{sign}</em></span></button>'
                + (f'<a href="{p["g"]}" rel="noopener">GenRank 답 {c[x]}건</a>' if p['g'] else f'<span>답 {c[x]}건</span>') + '</div>')
    return f'<div class="doors intro" role="group" aria-label="AI가 추천한 곳의 문">{out}</div>'


def fresh_text(data, q):
    """마지막 측정 주에 새로 추천된 곳과 빠진 곳. plan.js freshText() 와 같은 문장."""
    last = len(data['wk']) - 1
    now, old = ({x for a in q['a'] if a[0] == w for x in a[2]} for w in (last, last - 1))
    names = lambda v: ', '.join(data['places'][x]['n'] for x in sorted(v)[:2]) + (f' 외 {len(v) - 2}곳' if len(v) > 2 else '')
    t = [f'새로 추천한 곳 {names(now - old)}' if now - old else '', f'빠진 곳 {names(old - now)}' if old - now else '']
    return ('이번 주 AI가 ' + ' · '.join(x for x in t if x)) if any(t) else '이번 주 AI가 추천한 곳은 지난주와 같습니다'


def week_ko(iso, add=0):
    d = dt.date.fromisoformat(iso) + dt.timedelta(days=add)
    return f'{d.month}월 {d.day}일'


def slips_html(data, q, i):
    """고른 질문과 날의 문(장소마다)과, 접어 둔 4주치 답(AI마다 한 칸). plan.js drawSlips() 와 같은 구조."""
    days = [dt.date.fromisoformat(d) for d in data['days']]
    n, hit = len(q['a']), slip_hits(data, q, i)
    gr = f'<a href="{GR}/q/{quote(q["s"])}" title="GenRank.com에서 이 질문의 답 보기" rel="noopener">AI 답</a>'
    head = f'{day_ko(days[i])}에 가면 {gr} <b>{n}건 모두</b>에 쉬는 곳이 있습니다' if hit == n else f'{day_ko(days[i])}에 가면 {gr} {n}건 중 <b>{hit}건</b>에 쉬는 곳이 있습니다' if hit else f'{day_ko(days[i])}, {gr} {n}건에 쉬는 날로 확인된 곳은 없습니다'
    out = '<span></span>' + ''.join(f'<span class="wd">{x}</span>' for x in AI_SHORT)
    at = {(w, a): v for w, a, v in q['a']}
    for w, wk in enumerate(data['wk']):
        out += f'<span class="wk">{int(wk[5:7])}/{int(wk[8:])}</span>'
        for a, ai in enumerate(AI):
            v = at.get((w, a))
            if v is None:
                out += '<span class="no" title="서울 장소가 나오지 않음">–</span>'
                continue
            s = sum(data['places'][x]['c'][i] == 1 for x in v)
            out += f'<button type="button" class="s{" shut" if s else ""}" data-slip="{w}-{a}" aria-label="{ai}, {wk} 주, 장소 {len(v)}곳 중 {s}곳 쉼"><b>{f"{s}곳 쉼" if s else "0곳"}</b></button>'
    wk = ''
    for k in range(i - days[i].weekday(), i - days[i].weekday() + 7):   # 고른 날이 든 주(월~일)
        if k < 0 or k >= len(days):
            wk += '<span></span>'
            continue
        m = slip_hits(data, q, k)
        wk += (f'<button type="button" class="d{" shut" if m else ""}{" sel" if k == i else ""}" data-d="{k}" aria-pressed="{"true" if k == i else "false"}" '
               f'aria-label="{day_ko(days[k])}, 답 {n}건 중 {m}건에 쉬는 곳"><b>{W[days[k].weekday()]} {days[k].day}</b><i>{m}건</i></button>')
    return (f'<h2 id="odds-h">{head}</h2><div class="week" role="group" aria-label="이 주의 날마다 쉬는 곳이 나온 답 수">{wk}</div>{doors_html(data, q, i)}'
            f'<details class="all"><summary>AI 6곳의 답 {n}건 하나씩 보기</summary><div class="slips" role="group" aria-label="측정 주와 AI마다 그날 쉬는 곳 수">{out}</div></details>'
            f'<p class="note">답 {n}건, 측정 주 {data["wk"][0]}~{data["wk"][-1][5:]}, <a href="{GR}/q/{quote(q["s"])}" rel="noopener">GenRank.com 원문</a></p>')


def told_html(data, ps):
    """이 장소들을 AI가 몇 번 추천했고 쉬는 요일은 몇 번 말했나. plan.js told() 와 같은 문장."""
    m = [p['m'] for p in ps if p['m']]
    if not m:
        return ''
    j = [x for x in m if x[2] is not None]
    if j:
        return (f'AI는 요일을 정해 쉬는 {len(j)}곳을 {data["weeks"]}주 동안 {sum(x[1] for x in j)}번 추천하면서 '
                f'쉬는 요일은 <b>{sum(x[2] for x in j)}번</b> 맞게 말했습니다.')
    return f'AI는 이 가운데 {len(m)}곳을 {data["weeks"]}주 동안 <b>{sum(x[1] for x in m)}번</b> 추천했습니다.'


def told_src(data, ps):
    """위 문장의 추천 수를 장소마다 나눠 GenRank.com 장소 페이지로 잇는다. plan.js toldSrc() 와 같은 구조."""
    m = [p for p in ps if p['m'] and p['g']]
    m = [p for p in m if p['m'][2] is not None] or m
    if not m:
        return ''
    return 'GenRank.com: ' + ' · '.join(f'<a href="{p["g"]}" rel="noopener">{e(p["n"])} {p["m"][1]}번</a>' for p in m[:3]) + (f' 외 {len(m) - 3}곳' if len(m) > 3 else '') + f', 측정 주 {data["mw"]}'


def place_told(p):
    if not p['m']:
        return '최근 AI 답에는 나오지 않음', ''
    ai, n, right = p['m']
    return f'GenRank.com: AI {ai}곳이 {n}번 추천', '' if right is None else f', 요일 {right}번 맞힘'


def cal_html(data, ps, i, j, today=0):
    """30일 달력: 날마다 쉬는 곳 수. 고른 날은 먹색, 권하는 날은 초록 테두리. plan.js cal() 과 같은 구조."""
    days = [dt.date.fromisoformat(d) for d in data['days']]
    out = ''.join(f'<span class="wd">{x}</span>' for x in W) + '<span></span>' * days[0].weekday()
    for k, d in enumerate(days):
        s = sum(p['c'][k] == 1 for p in ps)
        cls = 'd' + (' shut' if s else '') + (' best' if k == j else '') + (' sel' if k == i else '')
        lab = f'{day_ko(d)}, ' + (f'{s}곳 쉼' if s else '쉬는 곳 없음') + (', 권하는 날' if k == j else '')
        num = f'{d.month}/{d.day}' if d.day == 1 or k == 0 else str(d.day)
        out += (f'<button type="button" class="{cls}" data-day="{k}" aria-label="{lab}" aria-pressed="{"true" if k == i else "false"}"{" disabled" if k < today else ""}>'
                f'<b>{num}</b><i>{f"{s}곳 쉼" if s else "추천" if k == j else ""}</i></button>')
    return f'<div class="cal" role="group" aria-label="날짜마다 쉬는 곳 수">{out}</div>'


def result_html(data, ps, i, weekend=True):
    """static/plan.js 의 draw() 와 같은 구조."""
    days = [dt.date.fromisoformat(d) for d in data['days']]
    unk = [p for p in ps if p['c'][i] is None]
    j = best_day(data, ps, i, weekend)
    stay = j != i and not better(ps, i, j)
    j = i if stay else j
    lis = []
    for p in ps:
        c = p['c'][i]
        lab, cls = ('쉬는 날', 'shut') if c == 1 else ('확인 못 함', 'unk') if c is None else ('휴관일 없음', 'open') if p['o'] else ('여는 날', 'open')
        rule = f'<a href="{e(p["src"])}" title="출처: {e(p["by"])}" rel="noopener">{e(p["t"])}</a>' + (f' · {e(p["p"])}' if p['p'] and c == 1 else '') if p['src'] else ''
        if p['r'] and p['r'][i] is not None:
            crowd = f' 집중률 {p["r"][i]}' + (f' → {p["r"][j]}' if j != i and p['r'][j] is not None else '')
        else:
            crowd = ' 날짜별 예보 없음'
        links = f'<a class="btn go" href="https://map.naver.com/p/search/{quote(p["n"])}" rel="noopener">길찾기</a>'
        a, b = place_told(p)
        gr = (f'<a href="{p["g"]}" title="GenRank.com에서 {e(p["n"])} 보기" rel="noopener">{a}</a>' if p['g'] else a) + b
        name = f'<a href="{p["u"]}">{e(p["n"])}</a>' if p['u'] else e(p['n'])
        lis.append(f'<li><p class="pn"><b>{name}</b><span class="tag {cls}">{lab}</span><span class="pc">{crowd}</span></p><p class="pm">{gr}</p>' + (f'<p class="pd">{rule}</p>' if rule else '') + f'{links}</li>')
    lo, hi, n = lower_count(ps, i, j)
    if stay:
        move = f'<h2 id="res-h" class="move">앞으로 30일{"의 주말" if weekend else ""} 가운데 {day_ko(days[i])}보다 나은 날은 없습니다.</h2>'
    elif j == i:
        move = f'<h2 id="res-h" class="move">{day_ko(days[i])}이 앞으로 30일{"의 주말" if weekend else ""} 가운데 이 일정에 가장 나은 날입니다.</h2>'
    else:
        sj = sum(p['c'][j] == 1 for p in ps)
        move = (f'<div class="mv"><h2 id="res-h" class="move"><b>{day_ko(days[j])}</b>로 옮기면 {"쉬는 날로 확인된 곳이 없고" if not sj else f"쉬는 곳이 {sj}곳이고"}'
                + ((f', 예보로는 {lo}곳이 덜, {hi}곳이 더 몰립니다.') if n else ' 날짜별 예보는 없습니다.') + '</h2><button class="btn" type="button" id="move">이날로 바꾸기</button></div>')
    note = f'<p class="note">GenRank.com은 AI 답 기록, 휴관일은 공식 안내로 갑니다. 집중률{"(고른 날 → 권하는 날)" if j != i else ""}은 높을수록 몰립니다.' + (f' 휴관일을 확인하지 못한 {len(unk)}곳은 가기 전에 직접 확인하세요.' if unk else '') + '</p>'
    return f'{move}{cal_html(data, ps, i, j)}<details class="all each"><summary>{len(ps)}곳의 휴관일과 길찾기</summary><ol class="plan">{"".join(lis)}</ol>{note}</details>'


def first_day(data):
    """처음 보여 줄 날: 열흘 안의 새해 첫날이나 27일 안의 설날(그 뒤 여는 날까지 30일 안에 들게), 없으면 다음 월요일."""
    big = [n for n, d in enumerate(data['days']) if n and (n <= 10 and d[5:] == '01-01' or n <= 27 and d == visit.SEOLLAL)]
    return big[0] if big else next((n for n, d in enumerate(data['days']) if n and dt.date.fromisoformat(d).weekday() == 0), 0)


def hook_html(site, stats, today):
    """첫 문장의 숫자. 1월 1일까지는 1월 1일, 그 뒤에는 설날, 설날이 지나면 지난 일로 적는다."""
    sd = dt.date.fromisoformat(visit.SEOLLAL)
    h, day = (stats['newyear'], '1월 1일') if today <= dt.date(2027, 1, 1) else (stats['seollal'], f'설날({sd.month}월 {sd.day}일)')
    h, past = h['mus'], today > sd
    many = f'{h["n"]}건 모두에' if h['n'] == h['shut'] else f'{h["n"]}건 중 {h["shut"]}건에'
    return (f'<p class="hook"><a href="{GR}/q/cultural-best-general-8" rel="noopener">박물관</a>·<a href="{GR}/q/cultural-best-general-9" rel="noopener">미술관</a>을 권한 AI 답 {many} {day} '
            + ('쉰 곳이 있었고' if past else '쉬는 곳이 있고') + f', 그날 쉰다고 알려 준 답은 <b>{h["told"]}건</b>' + ('이었습니다' if past else '입니다') + f'. <a href="{site}/method/">센 방법</a></p>')


def render(site, snap, data, examples, stats, kfind, week_link, warn='', load_js='', again=None):
    i = first_day(data)
    by = {p['n']: p for p in data['places']}
    ex = examples[0]
    spans = [(by[x['name']], s, t) for x, s, t in visit.find(ex['text'], spans=True)]
    ps = [p for p, _, _ in spans]
    res = result_html(data, ps, i)
    qi = next((q for q in data['qs'] if q['s'] == ex['slug']), data['qs'][0])
    qopt = ''.join(f'<option value="{e(q["s"])}"{" selected" if q is qi else ""}>{e(q["t"])}</option>' for q in data['qs'])
    opts = f'min="{data["days"][0]}" max="{data["days"][-1]}" value="{data["days"][i]}"'
    ex_js = json.dumps(examples, ensure_ascii=False).replace('<', '\\u003c')
    return f'''<header class="top">
<p class="brand"><a href="{site}/">붐빔예보</a></p>
<h1>AI가 추천한 곳에서 전화가 왔어요. “저 그날 쉬어요.”</h1>
<p class="lede">부모님께 “여기 가요” 하기 전에 받아 보세요.</p>
{hook_html(site, stats, dt.date.fromisoformat(data["days"][0]))}
</header>
<main class="home">{warn}
<section id="saved" class="saved" aria-live="polite" hidden></section>
<div id="callbox" class="callbox">{call_html(data, data["places"][caller(data, qi, i)], i)}</div>
<div class="ask"><section id="odds" class="odds" aria-labelledby="odds-h">
<div class="pick"><label for="qsel">AI에게 이렇게 물었나요?</label><input type="date" id="day" form="plan" aria-label="갈 날" {opts}><select id="qsel">{qopt}</select></div>
<div id="slips">{slips_html(data, qi, i)}</div>
<div class="fresh"><p><a id="fresh" href="{GR}/q/{quote(qi["s"])}" rel="noopener">{fresh_text(data, qi)}</a> <span id="nextwk">다음 답은 {week_ko(data["wk"][-1], 7)} 주</span></p><button class="btn" type="button" id="next">새 답 알림 받기</button></div>
</section>
<form id="plan" aria-label="일정 확인">
<p class="lab"><label for="txt">내가 받은 AI 답으로 확인하기</label><button class="btn" type="button" id="paste">복사한 답 붙여넣기</button></p>
<textarea id="txt" rows="1" maxlength="20000" placeholder="ChatGPT, Gemini 등에서 받은 답을 그대로 붙여 넣으세요">{e(ex["text"])}</textarea>
<div class="go2"><button class="btn main" type="submit">이날 문 여는지 보기</button><label class="wk"><input type="checkbox" id="weekend" checked> 옮길 날은 토·일만</label></div>
<p class="net" id="net" role="status" data-slow="휴관일과 예보를 받는 중입니다. 연결이 느려 조금 걸립니다." data-fail="휴관일과 예보를 받지 못했습니다. 예시는 미리 만들어 둔 것이라 그대로 볼 수 있습니다." hidden></p>
<noscript><p class="net">자바스크립트가 꺼져 있어 직접 확인하기는 쓸 수 없습니다. 위의 예시와 아래 장소 목록은 볼 수 있습니다.</p></noscript>
<p class="note" id="where">글은 이 브라우저 안에서만 읽고 어디로도 보내지 않습니다.</p>
</form></div>
<section id="fixed" class="fixed" aria-live="polite" aria-labelledby="fixed-h" hidden></section>
<section id="scene" class="scene" aria-live="polite" aria-labelledby="scene-h">
<p class="who"><span id="who">{e(ex["ai"])}의 답</span> <span id="exnote">발췌, 측정 주 {e(ex["week"])}, <a href="{GR}/q/{quote(ex["slug"])}" rel="noopener">GenRank.com 원문</a></span></p>
<div id="ans">{scene_html(data, ex["text"], spans, i)}</div>
<p class="told" id="told">{told_html(data, ps)}</p>
<p class="note" id="toldsrc">{told_src(data, ps)}</p>
</section>
<section id="res" class="res" aria-live="polite" aria-labelledby="res-h">{res}</section>
<div class="acts" id="acts"><button class="btn" type="button" id="card">그림 보내기</button><button class="btn" type="button" id="ics">캘린더 담기</button><button class="btn" type="button" id="share">일정 보내기</button><button class="btn" type="button" id="keep">저장하기</button><p class="note" id="kept" aria-live="polite" hidden></p></div>
<details id="again" class="again"><summary>AI에게 되물으면 고칠까요?</summary>
<p>한 주 뒤 또 추천한 {stats["again"]["n"]}번 중 맞힌 것은 <b>{stats["again"]["right"]}번</b>입니다.</p>
<div class="two"><button class="btn" type="button" id="ask">1. 되물을 말 복사</button><button class="btn" type="button" id="newans">2. 새 답 붙여넣기</button><button class="btn" type="button" id="weeks">한 주 뒤 답과 견주기</button></div>
<p class="note" id="asked" role="status" hidden></p></details>
<nav class="links" aria-label="더 보기">
<a href="{site}/map/">지도·혼잡도</a>
<a href="{site}/q/">질문 {week_link}개</a>
<a href="{site}/places/">휴관일 {len(data["places"])}곳</a>
<a href="webcal://{site.split("://", 1)[1]}/feed.ics">주말 예보 구독</a>
</nav>
</main>
<script type="application/json" id="examples">{ex_js}</script>
<script type="application/json" id="weekly">{json.dumps(again, ensure_ascii=False).replace("<", chr(92) + "u003c")}</script>
<script>window.PLAN_URL={json.dumps(site + "/plan.json")};window.HOME_URL={json.dumps(site + "/")};</script>
<script>
{load_js}</script>
<script src="{site}/call.js?v={asset("call.js")}" defer></script>
<script src="{site}/ear.js?v={asset("ear.js")}" defer></script>
<script src="{site}/plan.js?v={asset("plan.js")}" defer></script>'''


def places_page(site, data):
    rows = ''
    for p in sorted(data['places'], key=lambda p: (p['src'] is None, p['o'], p['n'])):
        src = f'<a href="{e(p["src"])}" rel="noopener">{e(p["by"])}</a>' if p['src'] else ''
        nm = f'<a href="{p["u"]}">{e(p["n"])}</a>' if p['u'] else e(p['n'])
        rows += f'<tr><th scope="row">{nm}</th><td>{e(p["t"])}{" · " + e(p["p"]) if p["p"] else ""} {src}</td><td>{f'<a href="{p["g"]}" title="GenRank.com에서 {e(p["n"])} 보기" rel="noopener">{str(p["m"][1]) + "번" if p["m"] else "GenRank.com"}</a>' if p["g"] else str(p["m"][1]) + "번" if p["m"] else "없음"}</td><td>{"있음" if p["r"] else "없음"}</td></tr>'
    known = sum(bool(p['src']) for p in data['places'])
    return f'''<header class="top"><p class="brand"><a href="{site}/">붐빔예보</a></p>
<h1>알아보는 서울 장소 {len(data["places"])}곳</h1>
<p class="lede">붙여 넣은 글에서 이 이름들을 찾습니다. 휴관일은 공식 안내에서 직접 읽은 {known}곳만 적었고, 나머지는 짐작하지 않습니다.</p></header>
<main><div class="heatwrap"><table class="gaptable"><thead><tr><th scope="col">장소</th><th scope="col">휴관일({e(data["checked"])} 확인)</th><th scope="col">AI 추천(GenRank.com, {data["mw"]})</th><th scope="col">30일 예보</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="note">임시 휴관과 명절 운영은 반영하지 못합니다. 가기 전에 공식 안내를 한 번 더 확인하세요.</p>
<p class="back"><a href="{site}/">← 내 일정 확인하기</a></p></main>'''


def closed_finding(kall):
    r = closed_days.table(kall) if all(x['knto'] in kall for x in visit.entries() if x['knto']) else []
    return {'n': len(r), 'shut': sum(x['wk_low_closed'] for x in r), 'rows': r}


def questions_page(site, qlist, snap):
    li = ''.join(f'<li class="q"><a href="{site}/q/{d["slug"]}/"><span class="qt">“{e(d["text"])}”</span><span class="qa">AI가 답한 서울 {len(d["list"])}곳</span></a> <a class="gr" href="{GR}/q/{quote(d["slug"])}" rel="noopener">GenRank.com 원문</a></li>' for d in qlist)
    return f'''<header class="top"><p class="brand"><a href="{site}/">붐빔예보</a></p><h1>AI에게 물은 질문 {len(qlist)}개</h1>
<p class="lede">GenRank.com이 AI 6곳에 물은 질문 가운데 서울 장소가 답에 나온 것입니다. 측정 주 {e(snap["week_start"])}.</p></header>
<main><ol class="qs-grid">{li}</ol><p class="back"><a href="{site}/">← 내 일정 확인하기</a></p></main>'''


def method_page(site, ans, kfind, snap):
    pa = sorted(((n, v) for n, v in place_answers()['places'].items() if v['right'] is not None), key=lambda x: -x[1]['n'])
    pr = ''.join(f'<tr><th scope="row"><a href="{GR}/e/{quote(v["slug"])}" rel="noopener">{e(n)}</a></th><td>{v["ai"]}곳</td><td>{v["n"]}번</td><td>{v["right"]}번</td></tr>' for n, v in pa)
    rows = ''.join(f'<tr><th scope="row">{e(x["name"])}</th><td>{x["wk_low"][1].month}/{x["wk_low"][1].day}({W[x["wk_low"][1].weekday()]}) {x["wk_low"][0]:.0f}</td><td>{"쉬는 날" if x["wk_low_closed"] else "여는 날"}</td></tr>' for x in kfind['rows'])
    wr = ''.join(f'<li>{e(x["ai"])}, “<a href="{GR}/q/{quote(x["slug"])}" rel="noopener">{e(x["q"])}</a>”(측정 주 {e(x["week"])}): {e(x["said"])}. 공식 안내는 {e(x["fact"])}.</li>' for x in ans.get('wrong', []))
    return f'''<header class="top"><p class="brand"><a href="{site}/">붐빔예보</a></p><h1>어떻게 셌나</h1>
<p class="lede">첫 화면의 숫자가 나온 방법과 한계입니다.</p></header>
<main class="prose">
<h2>AI 답은 쉬는 날을 말해 줄까</h2>
<p>{ans["method"]}</p>
<ul>{"".join(f"<li>{e(x)}</li>" for x in ans["results"])}</ul>
{f"<h3>틀리게 말한 답</h3><ul>{wr}</ul>" if wr else ""}
<h3>월요일에 나가면</h3>
<p>GenRank.com이 답에서 뽑은 장소 이름으로 셌습니다. 우리가 아는 서울 장소가 한 곳이라도 나온 답은 {ans["monday"]["n"]}건이고, 그중 매주 월요일에 쉬는 곳이 든 답은 {ans["monday"]["shut"]}건입니다. 이 {ans["monday"]["shut"]}건에서 쉬는 요일을 한 곳이라도 맞게 말한 답은 {ans["monday"]["told"]}건입니다. 답에는 여는 곳도 함께 나오므로 하루를 통째로 헛걸음한다는 뜻은 아닙니다. 휴관일을 확인하지 못한 곳은 쉬는 곳으로 세지 않았습니다. 첫 화면 표도 같은 방법으로 세며 새 측정 주마다 한 줄씩 바뀝니다.</p>
<h3>1월 1일과 설날에 나가면</h3>
<p>국내 <a href="{GR}/q/cultural-best-general-8" rel="noopener">박물관</a>과 요즘 가볼 만한 <a href="{GR}/q/cultural-best-general-9" rel="noopener">미술관</a>을 물은 두 질문의 답 {ans["newyear"]["mus"]["n"]}건 중 2027년 1월 1일에 쉬는 곳이 든 답은 {ans["newyear"]["mus"]["shut"]}건입니다. 답 원문에서 1월 1일이나 신정에 쉰다고 적은 문장을 찾았고 {ans["newyear"]["mus"]["told"]}건이었습니다. 서울 장소가 나온 답 전체로 넓히면 {ans["newyear"]["all"]["shut"]}건 중 {ans["newyear"]["all"]["told"]}건입니다. 두 질문은 날짜를 묻지 않았습니다. 1월 1일에 갈 거라고 물으면 답이 다를 수 있습니다.</p>
<p>설날(2월 7일)도 같은 답으로 셌습니다. 쉬는 곳이 든 답은 {ans["seollal"]["mus"]["n"]}건 중 {ans["seollal"]["mus"]["shut"]}건이고, 설날이나 명절에 쉰다고 적은 답은 그중 {ans["seollal"]["mus"]["told"]}건입니다. 첫 화면은 1월 1일까지는 1월 1일을, 그 뒤에는 설날을 보여 줍니다.</p>
<h3>다음 주에는 고쳤나</h3>
<p>쉬는 요일을 맞게 말하지 않고 추천한 곳을 같은 AI가 다음 주 같은 질문에 또 추천한 경우는 {ans["again"]["n"]}번이고, 이때 쉬는 요일을 맞게 말한 것은 {ans["again"]["right"]}번입니다. 되물어 본 결과는 아닙니다. 답이 빠진 주와 다음 주에 추천하지 않은 곳은 세지 않았습니다.</p>
<h3>장소마다</h3>
<table class="gaptable"><thead><tr><th scope="col">장소(GenRank.com)</th><th scope="col">추천한 AI</th><th scope="col">추천</th><th scope="col">쉬는 요일을 맞게 말함</th></tr></thead><tbody>{pr}</tbody></table>
<h2>가장 한산한 평일과 쉬는 날</h2>
<p>요일을 정해 쉬는 {kfind["n"]}곳마다 한국관광공사 30일 예측에서 평일 중 집중률이 가장 낮은 날을 찾아 휴관일과 맞췄습니다. 서로 다른 장소의 집중률은 견주지 않았습니다.</p>
<table class="gaptable"><thead><tr><th scope="col">장소</th><th scope="col">평일 최저일</th><th scope="col">그날</th></tr></thead><tbody>{rows}</tbody></table>
<h2>한계</h2>
<ul><li>{e(ans["limit"])}</li>
<li>쉬는 날이라 방문이 적어서 예보가 낮을 수 있습니다. 그래서 낮은 숫자만 보고 날을 고르면 닫힌 문 앞에 서게 됩니다.</li>
<li>집중률은 관광지마다 그곳 기준으로 매긴 예측값입니다. 매뉴얼에 계산식이 없어 사람 수로 바꾸지 않습니다.</li>
<li>임시 휴관, 명절 운영, 행사로 바뀐 일정은 반영하지 못합니다.</li></ul>
<p class="back"><a href="{site}/">← 내 일정 확인하기</a></p></main>'''
