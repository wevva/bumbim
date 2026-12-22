"""덜 붐비는 동선 짜기 (순수 함수, 네트워크 없음).

AI가 한 질문에 답한 장소들 가운데 세 곳을 골라, 서울시 12시간 혼잡 예보를 보고
'몇 시에 어디부터 가면 덜 붐비는지' 순서와 시각을 정한다.
견줌 기준: AI가 많이 말한 순서대로 지금 출발했을 때.

- 머무는 시간 90분, 이동 시간 = 직선거리 / 시속 15km + 10분(대중교통 추정, 정확한 길찾기 아님)
- 도착 시각이 예보에 없으면(12시간 넘김) 그 코스는 쓰지 않는다
- 붐빔 점수: 여유 0, 보통 1, 약간 붐빔 2, 붐빔 3 을 도착 시각 예보로 더함(작을수록 좋음)
"""
import datetime as dt
import itertools
import math

LEVELS = ['여유', '보통', '약간 붐빔', '붐빔']
STAY_MIN = 90
SPEED_KMH = 15.0
TRANSFER_MIN = 10


def km(a, b):
    r = 6371.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def travel_min(a, b):
    return round(km(a, b) / SPEED_KMH * 60 + TRANSFER_MIN)


def parse(t):
    return dt.datetime.strptime(t[:16], '%Y-%m-%d %H:%M')


def level_at(fc, when):
    """예보 목록 [(시각문자열, 단계)]에서 when 이 속한 시각(정시 내림)의 단계 번호. 없으면 None."""
    key = when.replace(minute=0, second=0, microsecond=0)
    for t, lv in fc:
        if parse(t) == key and lv in LEVELS:
            return LEVELS.index(lv)
    return None


def simulate(order, start, places, forecasts):
    """order 순서대로 start 에 출발. 각 장소 도착 시각·예보 단계와 합계 점수. 예보 밖이면 None."""
    t = start
    stops, score, prev = [], 0, None
    for cd in order:
        if prev is not None:
            t = t + dt.timedelta(minutes=STAY_MIN + travel_min(places[prev], places[cd]))
        lv = level_at(forecasts.get(cd, []), t)
        if lv is None:
            return None
        stops.append({'cd': cd, 'arrive': t, 'level': LEVELS[lv],
                      'move_min': travel_min(places[prev], places[cd]) if prev else 0})
        score += lv
        prev = cd
    return {'stops': stops, 'score': score}


def plan(candidates, places, forecasts, now, n=3, pool=6):
    """candidates: AI가 많이 말한 순서의 장소 코드 목록. places: cd→(lat,lng). forecasts: cd→[(시각,단계)].
    돌려줌: {'best':…, 'naive':…, 'saved': 줄어든 단계 수} 또는 None(예보 부족·후보 부족)."""
    cands = [c for c in candidates if forecasts.get(c)][:pool]
    if len(cands) < n:
        return None
    first_hour = min(parse(t) for c in cands for t, _ in forecasts[c])
    base = max(first_hour, now.replace(minute=0, second=0, microsecond=0))
    naive = simulate(cands[:n], base, places, forecasts)
    best = None
    for combo in itertools.combinations(cands, n):
        # 너무 멀리 흩어진 조합은 빼기(두 곳 사이 12km 넘으면)
        if any(km(places[a], places[b]) > 12 for a, b in itertools.combinations(combo, 2)):
            continue
        ai_rank = sum(cands.index(c) for c in combo)  # 같은 점수면 AI가 더 많이 말한 곳 우선
        for order in itertools.permutations(combo):
            for h in range(0, 7):
                r = simulate(order, base + dt.timedelta(hours=h), places, forecasts)
                if r is None:
                    continue
                key = (r['score'], ai_rank, h)
                if best is None or key < best[0]:
                    best = (key, r)
    if best is None:
        return None
    out = {'best': best[1], 'naive': naive}
    out['saved'] = (naive['score'] - best[1]['score']) if naive else None
    return out
