"""같은 장소의 30일 예보만 써서: 요일 휴관이 있는 곳에서 '가장 덜 몰리는 날'이 쉬는 날인 경우를 센다.
서로 다른 장소의 집중률은 견주지 않는다. python closed_days.py"""
import datetime as dt
import json
import os
import statistics as st
import visit

W = '월화수목금토일'


def d(x):
    return dt.date(int(x[:4]), int(x[4:6]), int(x[6:]))


def table(k):
    out, seen = [], set()
    for x in visit.entries():
        if 'wd' not in visit.RULES[x['rule']] or not x['knto'] or x['knto'] in seen or x['rule'] == 'gate_mon':
            continue  # 숭례문은 밖에서 볼 수 있어 뺌, 같은 예보를 쓰는 곳은 한 번만
        seen.add(x['knto'])
        days = sorted(((v, d(a)) for a, v in k[x['knto']]['days']), key=lambda t: (t[0], t[1]))
        c = {day: visit.closed(x['rule'], day) for _, day in days}
        wk = [t for t in days if t[1].weekday() < 5]
        op = [t for t in days if not c[t[1]]]
        out.append({'name': x['name'], 'low': days[0], 'low_closed': c[days[0][1]], 'low5': sum(c[t[1]] for t in days[:5]),
                    'wk_low': wk[0], 'wk_low_closed': c[wk[0][1]], 'n_closed': sum(c.values()), 'n': len(days), 'open_low': op[0]})
    return out


if __name__ == '__main__':
    k = json.load(open(os.path.join(visit.HERE, 'data', 'knto.json'), encoding='utf-8'))
    r = table(k)
    for x in r:
        print(f"{x['name']:12} 최저 {x['low'][1]:%m/%d}({W[x['low'][1].weekday()]}) {x['low'][0]:.0f} {'쉼' if x['low_closed'] else ''} | 덜 몰리는 5일 중 쉬는 날 {x['low5']} | 평일 최저 {x['wk_low'][1]:%m/%d}({W[x['wk_low'][1].weekday()]}) {'쉼' if x['wk_low_closed'] else ''} | 여는 날 최저 {x['open_low'][1]:%m/%d} {x['open_low'][0]:.0f}")
    n = len(r)
    print(f"{n}곳: 30일 최저일이 쉬는 날 {sum(x['low_closed'] for x in r)}, 평일 최저일이 쉬는 날 {sum(x['wk_low_closed'] for x in r)}, 덜 몰리는 5일 중 쉬는 날 {sum(x['low5'] for x in r)}/{5 * n}"
          f" (우연이면 {sum(5 * x['n_closed'] / x['n'] for x in r):.1f})")
