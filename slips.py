"""질문마다 AI 6곳의 주별 답에 어떤 서울 장소가 나왔나 → data/slips.json. 첫 화면 맨 위 표가 쓴다.
원문은 싣지 않고 장소 이름만 남긴다. 장소는 GenRank.com 이 그 답에서 뽑은 것(entities)만 센다.
python slips.py            # 받아 둔 답(.cache/answers)으로 만들기
fetch.py 가 새 측정 주를 보면 refresh() 를 불러 그 주 답만 더 받고 가장 오래된 주를 뺀다."""
import json
import os
import sys

import analyze
import fetch
import visit

FILE = os.path.join(fetch.DATA, 'slips.json')
WEEKS = 4


def load():
    with open(FILE, encoding='utf-8') as fh:
        return json.load(fh)


def merge(old, rows, weeks):
    """rows = analyze.answers() 꼴. weeks 에 든 주만 새 것으로 바꾸고 최근 4주만 남긴다."""
    out = {}
    for s, q in (old or {}).get('q', {}).items():
        out[s] = {'t': q['t'], 'a': [a for a in q['a'] if a[0] not in weeks]}
    for a in rows:
        names = analyze.places_in(a)
        if a['week'] in weeks and names:
            out.setdefault(a['slug'], {'t': a['q'], 'a': []})['a'].append([a['week'], a['ai'], names])
    keep = sorted(set((old or {}).get('weeks', [])) | set(weeks))[-WEEKS:]
    for q in out.values():
        q['a'] = sorted(a for a in q['a'] if a[0] in keep)
    return {'weeks': keep, 'q': {s: q for s, q in sorted(out.items()) if q['a']}}


def save(d):
    tmp = FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(d, fh, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, FILE)


def refresh(week):
    """새 측정 주의 답을 받아 표에 한 줄 더한다. 질문 열다섯 개 넘게 못 받으면 지난 표를 그대로 둔다."""
    old = load()
    if week in old['weeks'] or week < old['weeks'][-1]:
        return False
    import fetch_answers
    qs = fetch_answers.questions()[1]
    miss = fetch_answers.one_week(week, qs)
    if miss > 15:
        print(f'{week} 답 {miss}개를 받지 못해 지난 표를 그대로 씀', file=sys.stderr)
        return False
    save(merge(old, (a for a in analyze.answers() if a['week'] == week), [week]))
    return True


if __name__ == '__main__':
    rows = list(analyze.answers())
    d = merge(None, rows, sorted({a['week'] for a in rows}))
    save(d)
    print(d['weeks'], '질문', len(d['q']), '답', sum(len(q['a']) for q in d['q'].values()))
