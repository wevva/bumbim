# 붐빔예보

**AI가 다 같이 추천한 서울 명소, 지금 가면 붐빌까?**

서비스: https://wevva.github.io/bumbim/

토요일 아침, 오늘 어디 갈지 고르는 사람을 위한 웹 서비스입니다. AI 서비스 6곳이 추천하는 서울 명소 46곳을 서울시 실시간 혼잡도·12시간 혼잡 예보와 겹쳐 보여 줍니다. "AI가 다 추천한 곳은 지금 붐비는가, 몇 시에 가면 덜 붐비는가"를 보고, 덜 붐비는 시각에 맞춰 바로 길찾기·캘린더 담기·친구에게 보내기까지 이어서 할 수 있습니다.

GenRank.com 개발·영상 공모전 2027 개발 트랙 출품작입니다.

## 무엇을 하나

- **AI 추천**: GenRank.com이 AI 서비스 6곳(ChatGPT, 네이버 AI 브리핑, 네이버 AI탭, Claude, Gemini, 구글 AI 개요)에 매주 같은 질문을 하고 답을 모은 데이터에서, 서울 장소마다 "6곳 중 몇 곳이 이곳을 말했는지"를 셉니다.
- **혼잡도**: 서울특별시 실시간 도시데이터에서 같은 장소의 지금 혼잡도(여유·보통·약간 붐빔·붐빔), 인구 범위, 앞으로 12시간 예보를 받습니다.
- **겹쳐 보기**: 두 데이터를 장소 46곳으로 이어 붙였습니다(`data/places.json`, 손으로 맞춤). 예: 서울시 「남산공원」 ← GenRank N서울타워·남산 케이블카·남산골 한옥마을.
- **이번 주 발견**: AI 6곳이 모두 추천한 곳과 3곳 이하만 말한 곳의 지금 혼잡도를 견줘 첫 화면에 숫자로 보여 줍니다(매시간 다시 계산).
- **이어서 하기**: 장소 페이지에서 덜 붐비는 시각을 골라 캘린더(.ics)에 담고, 네이버 지도·카카오맵으로 길찾기, 공유.

## 실행 방법

```bash
# 키는 환경변수나 상위 폴더 .env 에 둡니다(저장소에 올리지 않음)
export GENRANK_API_KEY=grk_...   # https://www.genrank.com/api-key
export SEOUL_API_KEY=...         # https://data.seoul.go.kr 일반 인증키
python fetch.py                  # data/snapshot.json 생성
python build.py                  # dist/ 정적 사이트 생성
python -m http.server -d dist 8765
```

필요한 것: Python 3.11+, Pillow(공유 그림).

## 쓴 GenRank.com API

| 경로 | 쓰는 곳 |
|---|---|
| `GET /api/v2/categories/{key}/rankings` (관광 명소, 쇼핑 명소, 박물관·문화 명소, 산·등산로) | 장소 이름 → 엔터티, 카테고리 순위 |
| `GET /api/v2/entities/{id}` | 질문별·AI 서비스별 최근 4주 언급 → "6곳 중 몇 곳" |

응답은 측정 주별로 저장해 두고 다시 쓰며, 새 주 측정이 나오면 다시 받습니다(`fetch.py`의 `gr_get`, `latest_week`). 화면의 AI 데이터 옆에는 측정 주를 적고, 엔터티·카테고리·질문마다 GenRank.com 페이지로 링크합니다.

## 출처와 사용 도구

- 데이터: 출처: GenRank.com / 서울특별시 실시간 도시데이터(서울 열린데이터광장)
- 지도: Leaflet(BSD-2), © OpenStreetMap contributors
- 글꼴: Pretendard(SIL OFL 1.1, CDN)
- AI 코딩 도구: Claude Code를 코드 작성·데이터 매칭 점검·문구 다듬기에 사용했습니다. 장소 46곳의 이름 맞춤은 사람이 직접 확인했습니다.
- "AI 추천"은 AI가 답에서 장소를 말한 횟수이며 장소의 품질이나 방문객 순위가 아닙니다.

## 라이선스

코드 MIT. 데이터는 각 출처의 이용 조건을 따릅니다.
