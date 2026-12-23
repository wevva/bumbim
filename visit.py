"""붙여넣은 글에서 찾을 서울 장소 이름표와 휴관일.
- 이름표: Claude Code가 GenRank.com 엔터티 이름과 관광공사 관광지 이름을 대조해 작성. 다른 지역에 같은 이름이 있는 곳(예: 불국사)은 넣지 않음.
- 휴관일: 공식 누리집에서 2026-12-22에 읽은 규칙만 적음. 못 읽은 곳은 '확인 못 함'으로 두고 추정하지 않음."""
import datetime as dt
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CHECKED = '2026-12-22'
# 관공서 공휴일(대체공휴일 포함). 정기휴일이 공휴일과 겹치면 여는 곳이 있어 계산에 씀
HOLIDAYS = ['2026-12-25', '2027-01-01', '2027-02-06', '2027-02-07', '2027-02-08', '2027-02-09', '2027-03-01']
SEOLLAL = '2027-02-07'

ROYAL = 'https://royal.khs.go.kr/ROYAL/contents/R702000000.do'
# wd: 쉬는 요일(월=0), hol: 그 요일이 공휴일이면 'shift' 열고 다음 평일에 쉼 / 'next' 열고 다음 날 쉼 / 'open' 열고 끝, last: 매달 마지막 그 요일, days: 해마다 쉬는 날, part: 일부만 쉼
RULES = {
    'royal_mon': {'wd': 0, 'hol': 'shift', 'txt': '매주 월요일 휴궁', 'src': ROYAL, 'by': '궁능유적본부'},
    'royal_tue': {'wd': 1, 'hol': 'shift', 'txt': '매주 화요일 휴궁', 'src': ROYAL, 'by': '궁능유적본부'},
    'gate_mon': {'wd': 0, 'hol': 'shift', 'txt': '매주 월요일 문 안쪽 관람 쉼', 'part': '밖에서 보는 것은 언제나 됨', 'src': ROYAL, 'by': '궁능유적본부'},
    'nmk': {'days': ['01-01', 'seollal'], 'txt': '1월 1일, 설날·추석 당일 휴관. 3·6·9·12월 첫째 월요일 전시실 휴실', 'src': 'https://www.museum.go.kr/MUSEUM/contents/M0101000000.do', 'by': '국립중앙박물관'},
    'mmca_ds': {'wd': 0, 'days': ['01-01'], 'txt': '매주 월요일, 1월 1일 휴관', 'src': 'https://www.mmca.go.kr/visitingInfo/deoksugungInfo.do', 'by': '국립현대미술관'},
    'mmca_s': {'days': ['01-01', 'seollal'], 'txt': '1월 1일, 설날·추석 휴관', 'src': 'https://www.mmca.go.kr/visitingInfo/seoulInfo.do', 'by': '국립현대미술관'},
    'nfm': {'days': ['01-01', 'seollal'], 'txt': '1월 1일, 설날·추석 당일 휴관', 'src': 'https://www.nfm.go.kr/home/subIndex/1239.do', 'by': '국립민속박물관'},
    'much': {'days': ['01-01', 'seollal'], 'txt': '1월 1일, 설날·추석 당일 휴관', 'src': 'https://www.much.go.kr/', 'by': '대한민국역사박물관'},
    'war': {'wd': 0, 'hol': 'shift', 'txt': '매주 월요일 휴관', 'src': 'https://www.warmemo.or.kr/', 'by': '전쟁기념관'},
    'hist': {'wd': 0, 'hol': 'open', 'days': ['01-01'], 'txt': '매주 월요일, 1월 1일 휴관', 'src': 'https://museum.seoul.go.kr/www/guide/vis/infomation.jsp?sso=ok', 'by': '서울역사박물관'},
    'cgcm': {'wd': 0, 'days': ['01-01'], 'txt': '매주 월요일, 1월 1일 휴관', 'src': 'https://museum.seoul.go.kr/cgcm/index.do', 'by': '청계천박물관'},
    'ddp': {'days': ['01-01', 'seollal'], 'txt': '1월 1일, 설날·추석 당일 휴무', 'src': 'https://ddp.or.kr/', 'by': 'DDP'},
    'craft': {'wd': 0, 'txt': '매주 월요일 휴관', 'src': 'https://www.mcst.go.kr/kor/s_culture/culture/cultureView.jsp?pSeq=75630', 'by': '문화체육관광부 문화예술공연 안내'},
    'botanic': {'wd': 0, 'txt': '매주 월요일 온실·주제정원 휴관', 'part': '호수원·열린숲은 열려 있음', 'src': 'https://botanicpark.seoul.go.kr/front/img/%EC%95%88%EB%82%B4%EB%8F%84.pdf', 'by': '서울식물원'},
    'hanok': {'wd': 0, 'hol': 'open', 'txt': '매주 월요일 전통가옥 휴관', 'part': '전통정원은 열려 있음', 'src': 'https://www.hanokmaeul.co.kr/', 'by': '남산골한옥마을'},
    'pungmul': {'wd': 1, 'txt': '매주 화요일 휴장', 'src': 'https://news.seoul.go.kr/economy/pungmul-time', 'by': '서울시'},
    'allyear': {'txt': '연중무휴', 'src': 'https://www.sisul.or.kr/open_content/childrenpark/', 'by': '서울시설공단'},
    'gogung': {'last': 0, 'days': ['01-01', 'seollal'], 'txt': '매달 마지막 월요일, 1월 1일, 설날·추석 휴관', 'src': 'https://www.gogung.go.kr/', 'by': '국립고궁박물관'},
    'ghg': {'wd': 0, 'days': ['01-01'], 'txt': '매주 월요일, 1월 1일 휴관', 'src': 'https://museum.seoul.go.kr/www/intro/annexIntro/annex_20/annex_20_01.jsp?sso=ok', 'by': '서울역사박물관'},
    'sema': {'wd': 0, 'hol': 'open', 'days': ['01-01'], 'txt': '매주 월요일, 1월 1일 휴관', 'src': 'https://sema.seoul.go.kr/kr/visit/seosomun', 'by': '서울시립미술관'},
    'leeum': {'wd': 0, 'days': ['01-01', 'seollal'], 'txt': '매주 월요일, 1월 1일, 설날·추석 당일 휴관', 'src': 'https://www.leeumhoam.org/leeum/info/visit', 'by': '리움미술관'},
    'apma': {'wd': 0, 'days': ['01-01', '02-06', 'seollal', '02-08'], 'txt': '매주 월요일, 1월 1일, 설·추석 연휴 휴관', 'src': 'https://apma.amorepacific.com/index.do', 'by': '아모레퍼시픽미술관'},
    'sphh': {'wd': 0, 'hol': 'next', 'days': ['01-01', 'seollal'], 'txt': '매주 월요일, 1월 1일, 설날·추석 휴관', 'src': 'https://sphh.sscmc.or.kr/', 'by': '서대문형무소역사관'},
    'namu': {'wd': 0, 'hol': 'next', 'days': ['01-01', 'seollal'], 'txt': '매주 월요일, 1월 1일, 설날·추석 휴관', 'src': 'https://namu.sdm.go.kr/', 'by': '서대문자연사박물관'},
    'sangsang': {'wd': 0, 'days': ['01-01', '02-06', 'seollal', '02-08'], 'txt': '매주 월요일, 1월 1일, 설·추석 연휴 휴관', 'src': 'https://www.seoulchildrensmuseum.org/', 'by': '서울상상나라'},
    'grand': {'txt': '동물원·식물원 연중무휴', 'src': 'https://grandpark.seoul.go.kr/main/ko.do', 'by': '서울대공원'},
    'street': {'txt': '거리·공원·산이라 정해진 휴관일이 없음', 'open': True},
    'unknown': {'txt': '휴관일 확인 못 함'},
}

# 이름 | 다른 이름들 | 관광공사 이름(없으면 -) | 휴관 규칙 | 장소 페이지 코드(없으면 -) | GenRank 엔터티 이름(없으면 -)
TABLE = """
경복궁||경복궁|royal_tue|POI008|경복궁
창덕궁|창덕궁 후원,비원|창덕궁과 후원 [유네스코 세계유산]|royal_mon|POI012|창덕궁
창경궁||창경궁|royal_mon|-|-
덕수궁||덕수궁|royal_mon|POI009|-
종묘||종묘 [유네스코 세계유산]|royal_tue|POI012|종묘
경희궁||경희궁|ghg|-|-
숭례문|남대문(숭례문)|숭례문|gate_mon|POI131|숭례문
국립중앙박물관|국중박|국립중앙박물관|nmk|POI089|국립중앙박물관
국립현대미술관 덕수궁관|국립현대미술관 덕수궁,MMCA 덕수궁|덕수궁|mmca_ds|POI009|국립현대미술관 덕수궁관
국립현대미술관 서울관|국립현대미술관 서울,MMCA 서울,국립현대미술관(서울|국립현대미술관 서울|mmca_s|-|-
국립민속박물관||-|nfm|-|-
국립고궁박물관||국립고궁박물관|gogung|-|-
대한민국역사박물관||대한민국역사박물관|much|-|-
전쟁기념관||전쟁기념관|war|-|-
서울역사박물관||서울역사박물관|hist|-|-
청계천박물관||청계천박물관|cgcm|-|-
서울공예박물관||서울공예박물관|craft|-|-
서울시립미술관|서울시립미술관 서소문본관,시립미술관 서소문|서울시립미술관(서소문본관)|sema|-|-
리움미술관|리움 미술관,리움|리움 미술관|leeum|-|-
아모레퍼시픽미술관||아모레퍼시픽미술관|apma|-|-
서대문형무소역사관|서대문형무소|서대문형무소역사관|sphh|-|-
서대문자연사박물관||서대문자연사박물관|namu|-|-
국립한글박물관||국립한글박물관|unknown|-|-
세종문화회관||세종문화회관|unknown|-|-
예술의전당|예술의 전당|예술의전당|unknown|-|-
청와대||청와대|unknown|-|-
DDP|동대문디자인플라자,동대문 디자인 플라자|-|ddp|POI083|DDP
서울식물원||서울식물원|botanic|POI032|서울식물원
남산골한옥마을|남산골 한옥마을|남산골한옥마을|hanok|POI091|남산골 한옥마을
서울풍물시장|풍물시장|서울풍물시장|pungmul|POI002|동대문 서울풍물시장
어린이대공원|서울어린이대공원|서울어린이대공원|allyear|POI104|어린이대공원
서울대공원|서울동물원|-|grand|POI100|서울대공원 동물원
서울상상나라||서울상상나라|sangsang|-|-
N서울타워|남산타워,남산서울타워,엔서울타워,서울타워|남산서울타워|unknown|POI091|N서울타워
남산 케이블카|남산케이블카|남산 케이블카|unknown|POI091|남산 케이블카
남산공원|남산 공원,남산 둘레길,남산둘레길|남산공원(서울)|street|POI091|남산 공원
롯데월드 어드벤처|롯데월드어드벤처,롯데월드|롯데월드 어드벤처|unknown|POI005|롯데월드 어드벤처
롯데월드 아쿠아리움|롯데월드아쿠아리움|롯데월드 아쿠아리움|unknown|POI005|롯데월드 아쿠아리움
롯데월드타워|롯데월드 타워,롯데월드몰,롯데월드 몰,서울스카이,서울 스카이|롯데월드타워&롯데월드몰|unknown|POI120|롯데월드타워
석촌호수|송파나루공원|송파나루공원(석촌호수)|street|POI120|석촌호수
별마당 도서관|별마당도서관|한국종합무역센터(코엑스)|unknown|POI001|별마당 도서관 (Starfield Library)
코엑스 아쿠아리움|코엑스아쿠아리움|한국종합무역센터(코엑스)|unknown|POI001|코엑스 아쿠아리움
코엑스|코엑스몰,스타필드 코엑스몰|한국종합무역센터(코엑스)|unknown|POI001|코엑스 (쇼핑몰)
더현대 서울|더현대서울,더현대|-|unknown|POI072|여의도 더현대 서울
IFC몰|IFC 몰|-|unknown|POI072|IFC몰 여의도
타임스퀘어|영등포 타임스퀘어|-|unknown|POI074|타임스퀘어 영등포
63스퀘어|63빌딩|63스퀘어|unknown|-|-
광장시장||광장시장|unknown|POI060|광장시장
남대문시장|남대문 시장|남대문시장|unknown|POI115|남대문시장
망원시장||망원시장|unknown|-|-
통인시장||통인시장|unknown|-|-
노량진수산시장|노량진 수산시장|노량진수산물도매시장|unknown|POI063|노량진수산시장
명동|명동거리|명동|street|POI003|명동
홍대|홍대거리,홍대입구|홍대|street|POI007|홍대
연남동||연남동 공방거리|street|POI073|연남동
성수동|성수 카페거리,연무장길,성수동 카페거리|성수동 수제화거리|street|POI068|성수동
서울숲||서울숲|street|POI101|서울숲
북촌한옥마을|북촌 한옥마을,북촌|북촌한옥마을|street|POI066|북촌 한옥마을
서촌|서촌마을|서촌마을|street|POI067|서촌
인사동|인사동길|인사동|street|POI078|인사동
익선동|익선동 한옥거리|익선동|street|POI116|익선동
은평한옥마을|은평 한옥마을|은평한옥마을|street|-|-
청계천|청계광장|청계광장|street|POI006|청계천
광화문광장|광화문 광장|광화문광장|street|POI088|광화문광장
대학로|혜화동|대학로|street|POI054|혜화역 대학로
낙산공원||낙산공원|street|-|-
압구정로데오|압구정 로데오,압구정 로데오거리|압구정 로데오거리|street|POI071|압구정로데오
가로수길|신사동 가로수길|-|street|POI059|신사동 가로수길
청담동|청담패션거리|청담패션거리|street|POI080|청담동
덕수궁 돌담길|덕수궁돌담길,정동길|-|street|POI064|덕수궁 돌담길
이태원|이태원 관광특구|이태원 관광특구|street|-|-
해방촌||해방촌마을|street|-|-
서울로 7017|서울로7017|서울로 7017|street|-|-
경의선숲길|경의선 숲길|경의선 숲길|street|-|-
하늘공원||하늘공원|street|-|-
월드컵공원||월드컵공원|street|-|-
올림픽공원||올림픽공원|street|-|-
선유도공원||선유도공원|street|-|-
노들섬||노들섬|street|POI092|노들섬
세빛섬|세빛둥둥섬|세빛섬|unknown|-|-
여의도한강공원|여의도 한강공원|여의도한강공원|street|POI105|여의도 한강공원
반포한강공원|반포 한강공원,달빛무지개분수|반포한강공원|street|POI095|반포한강공원
뚝섬한강공원|뚝섬 한강공원|뚝섬한강공원|street|POI093|서울 뚝섬 한강공원
잠실한강공원|잠실 한강공원|잠실한강공원|street|POI110|잠실 한강공원
이촌한강공원|이촌 한강공원|이촌한강공원|street|POI108|이촌한강공원
북서울꿈의숲|북서울 꿈의숲|북서울 꿈의숲|street|POI096|북서울꿈의숲
아차산||아차산|street|POI102|아차산
응봉산||응봉산(서울)|street|POI107|응봉산
청계산||청계산|street|POI112|청계산
인왕산||인왕산|street|-|-
북한산|북한산국립공원|북한산국립공원(서울)|street|-|-
관악산||관악산|street|-|-
도봉산||도봉산|street|-|-
용마산||용마산|street|-|-
홍제폭포|홍제천 인공폭포|-|street|POI128|홍제폭포
길상사||길상사(서울)|street|-|-
조계사||조계사(서울)|street|-|-
봉은사||봉은사(서울)|street|-|-
"""


def entries():
    out = []
    for line in TABLE.strip().splitlines():
        name, al, kn, rule, cd, ent = line.split('|')
        out.append({'name': name, 'alias': [name] + [a for a in al.split(',') if a], 'knto': None if kn == '-' else kn,
                    'rule': rule, 'cd': None if cd == '-' else cd, 'ent': None if ent == '-' else ent})
    return out


def closed(rule, day):
    """그날 정기 휴관이면 True, 여는 날이면 False, 모르면 None."""
    r = RULES[rule]
    if rule == 'unknown':
        return None
    iso = day.isoformat()
    for d in r.get('days', []):
        if (d == 'seollal' and iso == SEOLLAL) or iso[5:] == d:
            return True
    if 'last' in r:  # 매달 마지막 그 요일. 공휴일이면 공휴일이 끝난 다음 날
        p = day
        while (p - dt.timedelta(days=1)).isoformat() in HOLIDAYS and p.isoformat() not in HOLIDAYS:
            p -= dt.timedelta(days=1)
        return any(q.weekday() == r['last'] and (q + dt.timedelta(days=7)).month != q.month and ((q == day) != (q.isoformat() in HOLIDAYS))
                   for q in (day, *(day - dt.timedelta(days=n) for n in range(1, (day - p).days + 1))))
    if 'wd' not in r:
        return False
    hol = r.get('hol')
    if day.weekday() == r['wd']:
        return not (hol and iso in HOLIDAYS)
    if hol == 'next' and iso not in HOLIDAYS:  # 정기휴일이 공휴일이면 바로 다음 날(다음 날도 공휴일이면 그 뒤) 쉼
        p = day - dt.timedelta(days=1)
        while p.isoformat() in HOLIDAYS:
            if p.weekday() == r['wd']:
                return True
            p -= dt.timedelta(days=1)
    if hol == 'shift' and iso not in HOLIDAYS and day.weekday() < 5:  # 공휴일이라 연 정기휴일 뒤 첫 평일에 쉼
        p = day - dt.timedelta(days=1)
        while p.isoformat() in HOLIDAYS or p.weekday() >= 5:
            if p.weekday() == r['wd'] and p.isoformat() in HOLIDAYS:
                return True
            p -= dt.timedelta(days=1)
    return False


def find(text, table=None, spans=False):
    """글에서 장소를 찾는다. 긴 이름부터 잡고, 잡은 글자는 다시 쓰지 않는다(static/plan.js 와 같은 규칙)."""
    table = table or entries()
    pairs = sorted(((a, i) for i, x in enumerate(table) for a in x['alias']), key=lambda p: (-len(p[0]), p[0]))
    low, used, hit = text.lower(), [False] * len(text), {}
    pos = [k for k, ch in enumerate(low) if ch not in ' \u00a0\u3000\t']   # 띄어쓰기를 뺀 글과 원래 자리
    tight = ''.join(low[k] for k in pos)
    for a, i in pairs:   # 다섯 글자 이상이면 '국립 중앙 박물관'처럼 띄어 써도 찾는다
        b = a.lower().replace(' ', '')
        if len(b) < 5:
            continue
        q = tight.find(b)
        while q >= 0:
            s, end = pos[q], pos[q + len(b) - 1] + 1
            if not any(used[s:end]):
                used[s:end] = [True] * (end - s)
                if not (low[end:end + 1] == '역' and low[end + 1:end + 2] != '사'):
                    hit[i] = min(hit.get(i, (s, end)), (s, end))
            q = tight.find(b, q + 1)
    for a, i in pairs:
        if len(a.replace(' ', '')) >= 5:
            continue
        s = low.find(a.lower())
        while s >= 0:
            if not any(used[s:s + len(a)]) and not (len(a) <= 2 and s and '가' <= low[s - 1] <= '힣'):  # '아쿠아리움' 속 '리움'은 뺌
                for j in range(s, s + len(a)):
                    used[j] = True
                end = s + len(a)
                if not (low[end:end + 1] == '역' and low[end + 1:end + 2] != '사'):  # 경복궁역 같은 역 이름은 뺌
                    hit[i] = min(hit.get(i, (s, end)), (s, end))
            s = low.find(a.lower(), s + 1)
    out = sorted(hit.items(), key=lambda kv: kv[1])
    return [(table[i], *se) for i, se in out] if spans else [table[i] for i, _ in out]


if __name__ == '__main__':
    es = entries()
    k = json.load(open(os.path.join(HERE, 'data', 'knto.json'), encoding='utf-8'))
    ents = {n for p in json.load(open(os.path.join(HERE, 'data', 'places.json'), encoding='utf-8'))['places'] for n in p['genrank']}
    print('이름표', len(es), '별칭', sum(len(x['alias']) for x in es))
    print('없는 관광공사 이름', [x['knto'] for x in es if x['knto'] and x['knto'] not in k])
    print('없는 엔터티', [x['ent'] for x in es if x['ent'] and x['ent'] not in ents])
    al = [a for x in es for a in x['alias']]
    print('겹치는 별칭', {a for a in al if al.count(a) > 1})
    print('예보 있음', sum(bool(x['knto']) for x in es), '휴관일 확인', sum(x['rule'] not in ('unknown', 'street') for x in es), '거리·공원', sum(x['rule'] == 'street' for x in es), '모름', [x['name'] for x in es if x['rule'] == 'unknown'])
