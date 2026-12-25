"""데이터 받기: GenRank.com API(주 1회 바뀜, 주차별로 저장해 다시 쓰기) + 서울시 실시간 도시데이터(매시간)
+ 한국관광공사 관광지 집중률 30일 예측(하루 1번).
결과는 data/snapshot.json 에 이 서비스에 필요한 값만 추려 저장한다(GenRank 원자료를 통째로 다시 내보내지 않음).

키는 환경변수 GENRANK_API_KEY, SEOUL_API_KEY, DATAGO_API_KEY 또는 상위 폴더의 .env 에서 읽는다. 키는 저장소에 넣지 않는다.
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
CACHE = os.path.join(HERE, '.cache')
GR = 'https://www.genrank.com/api/v2'
KST = dt.timezone(dt.timedelta(hours=9))

# GenRank.com이 측정하는 AI 서비스 6곳 (GET /models 의 model_id → 화면 이름)
SURFACES = {
    'openai/': 'ChatGPT',
    'serpapi/naver-ai-overview': '네이버 AI 브리핑',
    'serpapi/naver-ai-mode': '네이버 AI탭',
    'anthropic/': 'Claude',
    'google/gemini': 'Gemini',
    'serpapi/google-ai-overview': '구글 AI 개요',
}
CATEGORIES = ['places-travel-attractions', 'places-shopping', 'places-cultural', 'places-travel-mountains']
LEVELS = ['여유', '보통', '약간 붐빔', '붐빔']
BACKOFF = [1, 1.5, 2.5, 4]  # 429·5xx·시간 초과 때 쉬는 초(체크리스트 규칙)
# 장애 주입: FAULT="genrank=500,seoul=timeout" 처럼 주면 그 API가 실패한 것처럼 동작(시험용)
FAULT = dict(x.split('=', 1) for x in os.environ.get('FAULT', '').split(',') if '=' in x)
LOG = []


def log(msg):
    line = f'{dt.datetime.now(KST):%H:%M:%S.%f}'[:-3] + ' ' + msg
    LOG.append(line)
    print(line, file=sys.stderr)


def fault(name):
    kind = FAULT.get(name)
    if kind == 'timeout':
        raise TimeoutError('장애 주입: ' + name)
    if kind and kind.isdigit():
        raise urllib.error.HTTPError('fault://' + name, int(kind), '장애 주입', {}, None)


def env(name):
    if os.environ.get(name):
        return os.environ[name]
    p = os.path.join(HERE, '..', '.env')
    if os.path.exists(p):
        for line in open(p, encoding='utf-8'):
            if line.startswith(name + '='):
                return line.split('=', 1)[1].strip()
    return None


def surface_of(model_id):
    for prefix, name in SURFACES.items():
        if model_id.startswith(prefix):
            return name
    return None


def gr_get(path, week_dir, **params):
    """GenRank GET. 같은 주에 받은 응답은 .cache/genrank/<주>/ 에서 다시 쓴다."""
    params.setdefault('language', 'ko')
    url = GR + path + '?' + urllib.parse.urlencode(params)
    os.makedirs(week_dir, exist_ok=True)
    fn = os.path.join(week_dir, urllib.parse.quote(path + '?' + urllib.parse.urlencode(params), safe='')[:180] + '.json')
    if os.path.exists(fn):
        return json.load(open(fn, encoding='utf-8'))
    req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + env('GENRANK_API_KEY'),
                                               'User-Agent': 'bumbim-build'})
    for attempt, wait in enumerate(BACKOFF):
        t0 = time.time()
        try:
            fault('genrank')
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.load(r)
            json.dump(data, open(fn, 'w', encoding='utf-8'), ensure_ascii=False)
            log(f'GenRank {path} {int((time.time() - t0) * 1000)}ms')
            time.sleep(2.1)  # 분당 30건 아래
            return data
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                ra = e.headers.get('Retry-After') if e.headers else None
                log(f'GenRank {path} {e.code}, {ra or wait}초 쉼 ({attempt + 1}/{len(BACKOFF)})')
                time.sleep(min(float(ra), 60) if ra and ra.isdigit() else wait)
                continue
            raise
        except (TimeoutError, urllib.error.URLError) as e:
            log(f'GenRank {path} {type(e).__name__}, {wait}초 쉼 ({attempt + 1}/{len(BACKOFF)})')
            time.sleep(wait)
    raise RuntimeError('GenRank 응답 없음: ' + path)


def latest_week():
    """순위(/categories/{key}/rankings)를 한 줄만 받아 순위가 나온 가장 최근 측정 주를 돌려준다."""
    tmp = os.path.join(CACHE, 'genrank', '_runs_' + dt.datetime.now(KST).strftime('%Y%m%d%H'))
    r = gr_get('/categories/places-travel-attractions/rankings', tmp, limit='1')
    return r['meta'].get('week_start') or r.get('week_start')


def fetch_genrank(places):
    week = latest_week()
    wd = os.path.join(CACHE, 'genrank', week)
    # 1) 네 카테고리 순위 전체 → 이름으로 엔터티 찾기
    by_name = {}
    for cat in CATEGORIES:
        off = 0
        while True:
            r = gr_get(f'/categories/{cat}/rankings', wd, limit='100', offset=str(off))
            for x in r.get('rankings', []):
                e = by_name.setdefault(x['name'], {'id': x['id'], 'slug': x['slug'], 'name': x['name'], 'ranks': {}})
                e['ranks'][cat] = {'rank': x['rank'], 'score': round(x['score'], 1), 'previous_rank': x.get('previous_rank')}
            off += 100
            if off >= r.get('total', 0) or not r.get('rankings'):
                break
    # 2) 엔터티마다 질문별·AI별 4주 결과
    out = {}
    for p in places:
        ents = []
        for name in p['genrank']:
            e = by_name.get(name)
            if not e:
                print('GenRank 순위에 없음:', name, file=sys.stderr)
                continue
            d = gr_get('/entities/' + e['id'], wd)
            qs = []
            for q in d.get('questions', []):
                said = sorted({surface_of(m['model_id']) for m in q.get('models', [])
                               if surface_of(m['model_id']) and (m.get('mentions') or 0) > 0})
                if said:
                    qs.append({'slug': q['slug'], 'text': q['text'], 'surfaces': said,
                               'mean_rank': q.get('mean_rank'), 'inclusion': q.get('inclusion_rate_4w')})
            qs.sort(key=lambda q: (-len(q['surfaces']), q['mean_rank'] or 99))
            best = max(e['ranks'].items(), key=lambda kv: kv[1]['score'])
            ents.append({'name': e['name'], 'slug': e['slug'], 'best_cat': best[0], 'rank': best[1]['rank'],
                         'score': best[1]['score'], 'previous_rank': best[1]['previous_rank'],
                         'mentions_4w': (d.get('entity', {}).get('score_summary') or {}).get('mentions_4w'),
                         'questions': qs[:5]})
        ents.sort(key=lambda x: -x['score'])
        surfaces = sorted({s for e in ents for q in e['questions'] for s in q['surfaces']})
        out[p['cd']] = {'entities': ents, 'ai_score': round(sum(e['score'] for e in ents), 1),
                        'surfaces': surfaces}
    return week, out


def fetch_crowd(places):
    key = env('SEOUL_API_KEY')
    out, fails = {}, 0
    for p in places:
        if fails >= 5:
            break
        url = f'http://openapi.seoul.go.kr:8088/{key}/json/citydata_ppltn/1/5/{p["cd"]}'
        try:
            fault('seoul')
            with urllib.request.urlopen(url, timeout=8) as r:
                rows = json.load(r).get('SeoulRtd.citydata_ppltn') or []
            if not rows:
                fails += 1
                continue
            x = rows[0]
            out[p['cd']] = {
                'level': x.get('AREA_CONGEST_LVL'), 'msg': x.get('AREA_CONGEST_MSG'),
                'min': int(x.get('AREA_PPLTN_MIN') or 0), 'max': int(x.get('AREA_PPLTN_MAX') or 0),
                'time': x.get('PPLTN_TIME'),
                'forecast': [{'time': f.get('FCST_TIME'), 'level': f.get('FCST_CONGEST_LVL'),
                              'min': int(f.get('FCST_PPLTN_MIN') or 0), 'max': int(f.get('FCST_PPLTN_MAX') or 0)}
                             for f in (x.get('FCST_PPLTN') or [])]}
            fails = 0
        except Exception as e:  # 서울시 서버 장애·시간 초과
            fails += 1
            print('혼잡도 실패', p['cd'], type(e).__name__, file=sys.stderr)
        time.sleep(0.3)
    return out


# 한국관광공사 관광지 집중률(이동통신 방문자 기반, 오늘부터 30일 예측, 하루 1번 갱신). 서울 25개 구.
KNTO = 'https://apis.data.go.kr/B551011/TatsCnctrRateService/tatsCnctrRatedList'
SEOUL_GU = ['11110', '11140', '11170', '11200', '11215', '11230', '11260', '11290', '11305', '11320', '11350', '11380', '11410',
            '11440', '11470', '11500', '11530', '11545', '11560', '11590', '11620', '11650', '11680', '11710', '11740']


def knto_get(gu, page, day_dir):
    fn = os.path.join(day_dir, f'{gu}_{page}.json')
    if os.path.exists(fn):
        return json.load(open(fn, encoding='utf-8'))
    q = urllib.parse.urlencode({'numOfRows': '1000', 'pageNo': str(page), 'MobileOS': 'WEB', 'MobileApp': 'bumbim',
                                '_type': 'json', 'areaCd': '11', 'signguCd': gu})
    url = KNTO + '?serviceKey=' + env('DATAGO_API_KEY') + '&' + q
    for attempt, wait in enumerate(BACKOFF):
        t0 = time.time()
        try:
            fault('knto')
            with urllib.request.urlopen(url, timeout=20) as r:
                raw = r.read().decode('utf-8')
            data = json.loads(raw)  # 오류는 XML로 오므로 여기서 걸러진다
            body = data['response']['body']
            os.makedirs(day_dir, exist_ok=True)
            json.dump(body, open(fn, 'w', encoding='utf-8'), ensure_ascii=False)
            log(f'관광공사 {gu} p{page} {int((time.time() - t0) * 1000)}ms')
            return body
        except (ValueError, KeyError):
            raise RuntimeError('관광공사 응답 오류: ' + raw[:200].replace(env('DATAGO_API_KEY'), '***'))
        except (TimeoutError, urllib.error.URLError) as e:
            log(f'관광공사 {gu} {type(e).__name__}, {wait}초 쉼 ({attempt + 1}/{len(BACKOFF)})')
            time.sleep(wait)
    raise RuntimeError('관광공사 응답 없음: ' + gu)


def fetch_knto():
    """{관광지명: {'gu': 구, 'days': [[YYYYMMDD, 집중률], ...]}} — 같은 날 받은 응답은 다시 쓰기"""
    day_dir = os.path.join(CACHE, 'knto', dt.datetime.now(KST).strftime('%Y%m%d'))
    out = {}
    for gu in SEOUL_GU:
        page = 1
        while True:
            body = knto_get(gu, page, day_dir)
            items = (body.get('items') or {}).get('item') or []
            if isinstance(items, dict):
                items = [items]
            for i in items:
                e = out.setdefault(i['tAtsNm'], {'gu': i.get('signguNm'), 'days': []})
                e['days'].append([i['baseYmd'], float(i['cnctrRate'])])
            if page * 1000 >= int(body.get('totalCount') or 0) or not items:
                break
            page += 1
    for e in out.values():
        e['days'].sort()
    return out


def update_history(crowd, keep_days=14):
    """매시간 받은 혼잡 단계를 data/history.json 에 쌓는다(장소별 [시각, 단계 번호]). 14일 넘은 것은 지운다."""
    path = os.path.join(DATA, 'history.json')
    h = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else {}
    cut = (dt.datetime.now(KST) - dt.timedelta(days=keep_days)).strftime('%Y-%m-%d %H:%M')
    for cd, c in crowd.items():
        if c.get('level') in LEVELS and c.get('time'):
            rows = [r for r in h.get(cd, []) if r[0] >= cut and r[0] != c['time']]
            rows.append([c['time'], LEVELS.index(c['level'])])
            h[cd] = sorted(rows)
    json.dump(h, open(path, 'w', encoding='utf-8'), ensure_ascii=False)


def main():
    lock = os.path.join(HERE, '.cache', 'fetch.lock')
    os.makedirs(os.path.dirname(lock), exist_ok=True)
    if os.path.exists(lock) and time.time() - os.path.getmtime(lock) < 1800:
        print('다른 받기 작업이 돌고 있어 이번에는 건너뜀', file=sys.stderr)
        return
    open(lock, 'w').close()
    t_all = time.time()
    try:
        _main()
    finally:
        os.remove(lock)
        log(f'전체 {int(time.time() - t_all)}초')
        os.makedirs(os.path.join(HERE, '.cache', 'logs'), exist_ok=True)
        with open(os.path.join(HERE, '.cache', 'logs', f'fetch_{dt.datetime.now(KST):%Y%m%d}.log'), 'a', encoding='utf-8') as f:
            f.write('\n'.join(LOG) + '\n')


def _main():
    places = json.load(open(os.path.join(DATA, 'places.json'), encoding='utf-8'))['places']
    snap_path = os.path.join(DATA, 'snapshot.json')
    old = json.load(open(snap_path, encoding='utf-8')) if os.path.exists(snap_path) else {}
    now = dt.datetime.now(KST).strftime('%Y-%m-%d %H:%M')
    try:
        week, gr = fetch_genrank(places)
        genrank_info = {'ok': True, 'tried_at': now}
    except Exception as e:  # GenRank 장애·한도 초과: 지난 주 값을 쓰고 화면에 알린다
        if not old.get('genrank'):
            raise
        print('GenRank 실패, 지난 값 사용:', type(e).__name__, e, file=sys.stderr)
        week, gr = old['week_start'], old['genrank']
        genrank_info = {'ok': False, 'tried_at': now}
    all_places = json.load(open(os.path.join(DATA, 'seoul_places.json'), encoding='utf-8'))['places'] \
        if os.path.exists(os.path.join(DATA, 'seoul_places.json')) else places
    crowd = fetch_crowd(all_places)  # 서울시 121곳 전부(AI가 말하지 않는 곳까지 견주려고)
    if crowd:
        update_history(crowd)
    if len(crowd) < len(places) // 2 and old.get('crowd'):
        # 서울시 서버가 응답하지 않으면 지난 혼잡도를 그대로 쓰고, 화면에 그 시각을 알린다
        crowd_info = {'ok': False, 'tried_at': now, 'data_time': old.get('crowd_info', {}).get('data_time')}
        crowd = old['crowd']
    else:
        crowd_info = {'ok': True, 'tried_at': now,
                      'data_time': max((c['time'] for c in crowd.values() if c.get('time')), default=now)}
    # 관광공사 30일 집중률 예측: 장소마다 이어 붙인 관광지들의 날짜별 평균. 실패하면 지난 값
    try:
        raw = fetch_knto()
        json.dump(raw, open(os.path.join(DATA, 'knto.json'), 'w', encoding='utf-8'), ensure_ascii=False)  # 붙여넣은 장소의 날짜별 예보(서울 전체)
        knto = {}
        for p in places:
            per = {}
            for name in p.get('knto', []):
                for ymd, v in raw.get(name, {}).get('days', []):
                    per.setdefault(ymd, []).append(v)
            if per:
                knto[p['cd']] = [[d, round(sum(v) / len(v), 1)] for d, v in sorted(per.items())]
        if not knto:
            raise RuntimeError('관광공사 집중률 비어 있음')
        knto_info = {'ok': True, 'tried_at': now, 'base': min(d[0][0] for d in knto.values())}
    except Exception as e:
        print('관광공사 실패, 지난 값 사용:', type(e).__name__, e, file=sys.stderr)
        knto = old.get('knto', {})
        knto_info = {'ok': False, 'tried_at': now, 'base': old.get('knto_info', {}).get('base')}
    snap = {'week_start': week, 'built_at': now, 'crowd_info': crowd_info, 'genrank_info': genrank_info, 'genrank': gr, 'crowd': crowd,
            'knto': knto, 'knto_info': knto_info}
    json.dump(snap, open(snap_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    try:   # 새 측정 주면 첫 화면 표에 그 주 답을 한 줄 더한다. 못 받으면 지난 표를 그대로 쓰고 다음 시각에 다시 받는다
        import slips
        if slips.refresh(week):
            print('첫 화면 표에 새 주를 더함:', week)
    except Exception as e:
        print('첫 화면 표 갱신 실패, 지난 표 사용:', type(e).__name__, e, file=sys.stderr)
    print(f'GenRank 주 {week}, 관광공사 집중률 {len(knto)}곳, 혼잡도 {len(crowd)}곳, 서울시 응답 {"정상" if crowd_info["ok"] else "없음(지난 값 사용)"}')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
