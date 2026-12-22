"""AI 답 원문 받기: 서울 나들이 질문마다 GenRank.com GET /api/v2/questions/{slug}/results 를 주별로 받는다.
원문은 .cache/answers/{주}/ 에만 두고(저장소에 올리지 않음) analyze.py 가 필요한 집계와 짧은 근거만 추린다.
python fetch_answers.py [주 수, 기본 4]"""
import datetime as dt
import json
import os
import sys

import fetch

OUT = os.path.join(fetch.CACHE, 'answers')


def questions():
    snap = json.load(open(os.path.join(fetch.DATA, 'snapshot.json'), encoding='utf-8'))
    return snap['week_start'], {x['slug']: x['text'] for v in snap['genrank'].values() for en in v['entities'] for x in en['questions']}


def one_week(wk, qs):
    """그 주의 답을 질문마다 받고 못 받은 질문 수를 돌려준다."""
    miss = 0
    for s in sorted(qs):
        try:
            fetch.gr_get(f'/questions/{s}/results', os.path.join(OUT, wk), week=wk)
        except Exception as ex:
            miss += 1
            if miss > 15:   # 장애일 때 질문마다 오래 기다리지 않는다
                break
            print(wk, s, type(ex).__name__, ex, file=sys.stderr)
    print(wk, '질문', len(qs), '실패', miss, flush=True)
    return miss


def main(weeks=4):
    last, qs = questions()
    for i in range(weeks):
        one_week((dt.date.fromisoformat(last) - dt.timedelta(days=7 * i)).isoformat(), qs)


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
