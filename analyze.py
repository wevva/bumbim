"""AI 답 원문(.cache/answers, 최근 4주)에서 '정해진 요일에 쉬는 곳'을 추천하면서 그 요일을 말했는지 센다.
단위 = AI 답 1건 × 장소 1곳. 추천 여부는 GenRank.com 이 그 답에서 뽑은 장소(entities)로 정한다(지나가며 나온 이름, 식당·체험 상품은 뺌).
휴관 관련 말이 있는 문장은 모두 사람이 읽듯 앞뒤를 읽고 data/answer_labels.json 에 판정을 적었다. 거기 없는 새 문장이 나오면 멈춘다.
python analyze.py [--read]   → data/answers_closed.json, data/place_answers.json(장소마다 추천한 AI 수·답 수·쉬는 요일을 맞게 말한 수)"""
import collections
import datetime as dt
import glob
import json
import os
import re
import sys

import fetch
import visit

CL = (r'(휴관|휴궁|휴무|휴원|휴장|휴실|정기\s*휴|쉬는\s*날|쉽니다|쉬어요|문을?\s*닫|닫습니다|미운영|운영하지\s*않|[월화]요일|closed|Monday|Tuesday'
      r'|[월화수목금토일](?:요일)?\s*[~～∼–—-]\s*[월화수목금토일](?:요일)?(?=[\s,:)(]|$)|[월화수목금토일][·,/][월화수목금토일])')  # '화~일 10:00'처럼 시간표로 알린 것도 잡는다
# 장소 자체를 가리키는 엔터티만(예: '경복궁 (한정식·숯불구이 restaurant chain)', '경복궁 반지만들기'는 뺌)
ENT = {'경복궁': '경복궁', '창덕궁': '창덕궁', '서울 창덕궁': '창덕궁', '창덕궁 후원': '창덕궁', '후원 (비원)': '창덕궁', '창경궁': '창경궁', '덕수궁': '덕수궁', '종묘': '종묘',
       '서울식물원': '서울식물원', '서울식물원 온실': '서울식물원', '서울공예박물관': '서울공예박물관', '국립현대미술관 덕수궁관': '국립현대미술관 덕수궁관',
       '전쟁기념관': '전쟁기념관', '남산골 한옥마을': '남산골한옥마을', '서울역사박물관': '서울역사박물관', '서울역사박물관 어린이박물관': '서울역사박물관',
       '리움미술관': '리움미술관', '서울시립미술관 본관': '서울시립미술관', '아모레퍼시픽미술관': '아모레퍼시픽미술관', '서울상상나라': '서울상상나라',
       '서대문자연사박물관': '서대문자연사박물관', '서대문형무소역사관': '서대문형무소역사관', '경희궁': '경희궁',
       '청계천박물관': '청계천박물관', '동대문 서울풍물시장': '서울풍물시장'}
# 읽고 내린 판정(2026-12-22, 12-27 주는 12-28): [주, AI, 질문 slug, 장소, 판정]. right 맞게(시간표로 알린 것 포함) / wrong 다른 요일로 / vague 날짜만 흐리게 / check 요일 없이 "확인하세요"뿐이거나 다른 곳 이야기
with open(os.path.join(fetch.DATA, 'answer_labels.json'), encoding='utf-8') as _fh:
    LABEL = {tuple(x[:4]): x[4] for x in json.load(_fh)}
_A = 'travel-attractions-best-general'
# 요일을 정해 쉬지 않는데 '월요일 휴관'이라고 한 답(위 집계 밖, 따로 적음)
NMK = [('2026-12-06', '구글 AI 개요', _A + '-2', '비 오는 날 가기 좋은 실내 명소 추천해 줘'), ('2026-12-20', '네이버 AI탭', 'places-museum-best-general', '국내 박물관 중에 가볼 만한 곳 추천해 줘')]


def answers():
    """받아 둔 답 가운데 최근 4주."""
    for f in sorted(f for d in sorted(glob.glob(os.path.join(fetch.CACHE, 'answers', '*')))[-4:] for f in glob.glob(os.path.join(d, '*.json'))):
        with open(f, encoding='utf-8') as fh:
            d = json.load(fh)
        for r in d.get('responses', []):
            t = r.get('response_text') or ''
            if t and fetch.surface_of(r['model_id']):   # 화면에 적은 AI 6곳만(다른 서비스 답이 가끔 섞여 있음)
                yield {'week': d['week_start'], 'q': d['question']['text'], 'slug': d['question']['slug'],
                       'ai': fetch.surface_of(r['model_id']), 'text': t,
                       'slugs': {en['name']: en['slug'] for en in r.get('entities', []) if isinstance(en, dict)},
                       'ents': {en.get('name') if isinstance(en, dict) else en for en in r.get('entities', [])}}


_nz = lambda s: s.lower().replace(' ', '')
_JUDGED = set(ENT.values())
_ALIAS = {_nz(a): x['name'] for x in visit.entries() for a in (*x['alias'], x['ent'] or x['name']) if x['name'] not in _JUDGED}


def places_in(a):
    """GenRank.com 이 그 답에서 뽑은 엔터티 가운데 우리가 아는 서울 장소."""
    return sorted({ENT.get(x) or _ALIAS.get(_nz(x)) for x in a['ents']} - {None})


def monday(r):
    """서울 장소가 나온 답 가운데 매주 월요일에 쉬는 곳을 추천한 답, 그 답에서 쉬는 요일을 한 곳이라도 맞게 말한 답."""
    off = {x['name'] for x in visit.entries() if visit.RULES[x['rule']].get('wd') == 0}
    right = {key(x)[:3] for x in r if LABEL.get(key(x)) == 'right'}
    seoul = [(k, set(p)) for k, p in (((a['week'], a['ai'], a['slug']), places_in(a)) for a in answers()) if p]
    shut = [k for k, p in seoul if p & off]
    return {'n': len(seoul), 'shut': len(shut), 'told': sum(k in right for k in shut)}


MUSEUM_Q = ('cultural-best-general-8', 'cultural-best-general-9')   # 국내 박물관, 요즘 가볼 만한 미술관
SHUT = r'[^\n]{0,20}?(?:휴관|휴무|휴실|쉬|쉽|쉰|닫)'
NEWYEAR = r'(?:1\s*월\s*1\s*일|신정|새해\s*첫날)' + SHUT
SEOLLAL = r'(?:설날|설\s*연휴|설\s*당일|설[·,]\s*추석|명절)' + SHUT


def holiday(day, said):
    """그날(1월 1일, 설날) 쉬는 곳을 추천한 답과, 그날 쉰다고 알려 준 답(said 꼴의 문장이 있는 답). all = 서울 장소가 나온 모든 답, mus = 박물관·미술관을 물은 두 질문."""
    off = {x['name'] for x in visit.entries() if visit.closed(x['rule'], day)}
    seoul = [(a['slug'], bool(off & set(p)), bool(re.search(said, a['text']))) for a, p in ((a, places_in(a)) for a in answers()) if p]
    cnt = lambda v: {'n': len(v), 'shut': sum(s for _, s, _ in v), 'told': sum(s and t for _, s, t in v)}
    return {'all': cnt(seoul), 'mus': cnt([x for x in seoul if x[0] in MUSEUM_Q])}


def near(text, name):
    """장소 이름 앞 80자부터 뒤 500자 사이의 휴관 관련 말."""
    al = next(x['alias'] for x in visit.entries() if x['name'] == name)
    pos = [m.start() for a in al for m in re.finditer(re.escape(a), text)]
    return [text[max(0, y.start() - 45):y.end() + 38].replace('\n', ' ') for y in re.finditer(CL, text) if any(-80 < y.start() - q < 500 for q in pos)]


def rows():
    out, n = [], 0
    for a in answers():
        n += 1
        for name in sorted({ENT[x] for x in a['ents'] if x in ENT}):
            out.append({**{k: a[k] for k in ('week', 'q', 'slug', 'ai')}, 'place': name, 'near': near(a['text'], name),
                        'said': bool(re.search(r'휴관|휴궁|휴무|쉬는\s*날|정기\s*휴일|문을?\s*닫', a['text']))})
    return out, n


def by_place(r):
    """장소마다: GenRank.com 이 답에서 뽑은 엔터티로 센 추천 수. 요일을 정해 쉬는 곳은 위 rows() 와 같은 이름만 쓴다(합계가 맞도록)."""
    judged = _JUDGED
    hit, slug, weeks = collections.defaultdict(list), collections.defaultdict(collections.Counter), set()
    for a in answers():
        weeks.add(a['week'])
        got = {}
        for x in a['ents']:
            name = ENT.get(x) or _ALIAS.get(_nz(x))
            if name:
                got[name] = 1
                slug[name][a['slugs'][x]] += 1
        for name in got:
            hit[name].append(a['ai'])
    right = collections.Counter(x['place'] for x in r if LABEL.get(key(x)) == 'right')
    out = {n: {'slug': slug[n].most_common(1)[0][0], 'ai': len(set(v)), 'n': len(v), 'right': right[n] if n in judged else None} for n, v in sorted(hit.items())}
    assert sum(v['n'] for v in out.values() if v['right'] is not None) == len(r)
    return {'weeks': sorted(weeks), 'places': out}


def key(x):
    return x['week'], x['ai'], x['slug'], x['place']


def next_week(r):
    """쉬는 요일을 맞게 말하지 않고 추천한 곳을 같은 AI가 다음 주 같은 질문에 또 추천한 경우와, 그때는 맞게 말한 경우."""
    weeks, lab = sorted({x['week'] for x in r}), {key(x): LABEL.get(key(x), 'none') for x in r}
    nxt = [lab.get((weeks[weeks.index(k[0]) + 1], *k[1:])) for k, v in lab.items() if v != 'right' and k[0] != weeks[-1]]
    return {'n': sum(v is not None for v in nxt), 'right': nxt.count('right')}


def summary(r, n):
    new = [key(x) for x in r if x['near'] and key(x) not in LABEL]
    if new:
        raise SystemExit(f'읽고 판정하지 않은 문장이 있음: {new}')
    c = collections.Counter(LABEL.get(key(x), 'none') for x in r)
    t, right = len(r), c['right']
    wrong = [x for x in r if LABEL.get(key(x)) == 'wrong']
    fact = {x['name']: visit.RULES[x['rule']]['txt'] for x in visit.entries()}
    slugs = {(a['week'], a['ai'], a['q']): a['slug'] for a in answers()}
    said = {'남산골한옥마을': '화요일에 쉰다고 함', '경복궁': '궁궐은 월요일에 쉬는 경우가 많다고 함'}
    weeks = sorted({x['week'] for x in r})
    return {
        'n_answers': n, 'again': next_week(r), 'monday': monday(r), 'newyear': holiday(dt.date(2027, 1, 1), NEWYEAR), 'seollal': holiday(dt.date.fromisoformat(visit.SEOLLAL), SEOLLAL), 'n_rec': t, 'right': right, 'wrong_n': len(wrong), 'vague': c['vague'], 'check': c['check'], 'none': c['none'], 'weeks': weeks,
        'line': f'{int(weeks[0][5:7])}월 {int(weeks[0][8:])}일부터 {len(weeks)}주 동안 나온 답 {n:,}건에서 요일을 정해 쉬는 서울 장소를 {t}번 추천했고, 쉬는 요일을 맞게 말한 것은 {right}번입니다.',
        'method': f'GenRank.com이 AI 6곳에 물은 서울 나들이 질문의 답 원문 {n:,}건({weeks[0]}부터 {weeks[-1]}까지 측정 주 {len(weeks)}번)을 받았습니다. 정해진 요일에 쉬는 서울 장소를 추천한 경우는 {t}번입니다. '
                  '쉬는 날을 말한 것 같은 문장은 앞뒤를 읽고 공식 안내와 맞췄습니다. 판정은 Claude Code가 했고 목록은 저장소 data/answer_labels.json에 있습니다.',
        'results': [f'쉬는 요일을 맞게 말함("화~일 10:00"처럼 시간표로 알린 것 포함): {right}번', f'다른 요일로 말함: {len(wrong)}번', f'날짜를 흐리게 말함: {c["vague"]}번',
                    f'쉬는 요일을 말하지 않음("방문 전에 확인하세요"뿐인 답도 여기): {c["check"] + c["none"]}번'],
        'limit': '질문에 갈 날짜나 휴관일을 묻는 말은 없었습니다. AI에게 따로 물으면 더 잘 답할 수 있습니다. 같은 질문을 주마다 되풀이한 값이라 서로 독립된 표본도 아닙니다.',
        'wrong': [{'ai': x['ai'], 'q': x['q'], 'slug': x['slug'], 'week': x['week'], 'said': x['place'] + ': ' + said[x['place']], 'fact': fact[x['place']]} for x in wrong]
        + [{'ai': ai, 'q': q, 'slug': slugs[(w, ai, q)], 'week': w, 'said': '국립중앙박물관: 월요일마다 쉰다고 함', 'fact': '3·6·9·12월 첫째 월요일에만 전시실을 쉼'} for w, ai, _, q in NMK],
    }


if __name__ == '__main__':
    r, n = rows()
    if '--read' in sys.argv:
        for x in r:
            if x['near'] or x['said']:
                print(*key(x), LABEL.get(key(x), '-'), ' // '.join(z[:160] for z in x['near']))
    out = summary(r, n)
    with open(os.path.join(fetch.DATA, 'answers_closed.json'), 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    bp = by_place(r)
    with open(os.path.join(fetch.DATA, 'place_answers.json'), 'w', encoding='utf-8') as fh:
        json.dump(bp, fh, ensure_ascii=False, indent=1)
    print({k: v for k, v in out.items() if isinstance(v, int)}, '다음 주', out['again'], '장소', len(bp['places']))
