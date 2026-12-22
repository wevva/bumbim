"""공유 그림(1200×630 PNG). 장소마다 '기준 시각의 혼잡도 + AI 몇 곳 추천'을 큰 글씨로."""
import os
from PIL import Image, ImageDraw, ImageFont

PAPER = (244, 241, 234)
INK = (22, 22, 22)
LEVEL_COLOR = {'여유': (47, 133, 90), '보통': (196, 150, 0), '약간 붐빔': (220, 104, 28), '붐빔': (196, 48, 40)}
FONT = r'C:\Windows\Fonts\malgunbd.ttf'
FONT_R = r'C:\Windows\Fonts\malgun.ttf'


def font(size, bold=True):
    return ImageFont.truetype(FONT if bold else FONT_R, size)


def card(path, title, level, n, sub, foot):
    im = Image.new('RGB', (1200, 630), PAPER)
    d = ImageDraw.Draw(im)
    d.text((72, 60), '붐빔예보', font=font(34), fill=INK)
    d.text((72, 150), title, font=font(84), fill=INK)
    col = LEVEL_COLOR.get(level, INK)
    d.rectangle([72, 290, 72 + 30 + d.textlength(level or '정보 없음', font=font(64)) + 30, 390], fill=col)
    d.text((102, 300), level or '정보 없음', font=font(64), fill=(255, 255, 255))
    x = 72
    for i in range(6):
        d.rectangle([x, 430, x + 44, 474], fill=INK if i < n else (214, 208, 196))
        x += 56
    d.text((x + 12, 426), f'AI 6곳 중 {n}곳 추천', font=font(40), fill=INK)
    d.text((72, 520), sub, font=font(30, False), fill=INK)
    d.text((72, 566), foot, font=font(22, False), fill=(90, 90, 90))
    im.save(path, optimize=True)


def make_all(rows, snap, out_dir):
    t = snap['crowd_info'].get('data_time') or ''
    foot = f'혼잡도 {t} 기준 · 출처: GenRank.com, 서울시 실시간 도시데이터'
    for r in rows:
        bt = r['bt']
        sub = f'{bt["time"][11:16]}에 가면 {bt["level"]} 예보' if bt else '앞으로 12시간 혼잡 예보 보기'
        card(os.path.join(out_dir, r['p']['cd'] + '.png'), r['p']['short'], r['c'].get('level'), r['n'], sub, foot)
    im = Image.new('RGB', (1200, 630), PAPER)
    d = ImageDraw.Draw(im)
    d.text((72, 60), '붐빔예보', font=font(34), fill=INK)
    d.text((72, 160), 'AI가 추천한 서울,', font=font(92), fill=INK)
    d.text((72, 280), '그날 문 여나요?', font=font(92), fill=INK)
    d.text((72, 440), 'AI 답을 붙여 넣으면 쉬는 곳과 덜 몰리는 날을 찾아 줍니다', font=font(38, False), fill=INK)
    d.text((72, 566), '출처: GenRank.com, 한국관광공사, 각 기관 공식 안내', font=font(22, False), fill=(90, 90, 90))
    im.save(os.path.join(out_dir, 'index.png'), optimize=True)


def question_cards(qlist, by_cd, snap, out_dir):
    """질문마다 공유 그림: 질문 + 'AI 답 n곳 · 기준 시각에 붐빔 k곳'."""
    t = snap['crowd_info'].get('data_time') or ''
    for d in qlist:
        im = Image.new('RGB', (1200, 630), PAPER)
        dr = ImageDraw.Draw(im)
        dr.text((72, 60), '붐빔예보 · AI에게 물었습니다', font=font(30), fill=INK)
        text = '“' + d['text'] + '”'
        size = 72 if len(text) <= 16 else 58 if len(text) <= 22 else 46
        dr.text((72, 140), text, font=font(size), fill=INK)
        busy = len(d['busy'])
        dr.text((72, 300), f'AI가 답한 서울 {len(d["list"])}곳', font=font(52), fill=INK)
        col = LEVEL_COLOR['붐빔'] if busy else LEVEL_COLOR['여유']
        label = f'{t[5:16]} 약간 붐빔 이상 {busy}곳' if busy else f'{t[5:16]} 붐비는 곳 없음'
        w = dr.textlength(label, font=font(52))
        dr.rectangle([72, 380, 72 + w + 48, 460], fill=col)
        dr.text((96, 388), label, font=font(52), fill=(255, 255, 255))
        dr.text((72, 540), f'혼잡도 {t} 기준 · 출처: GenRank.com, 서울시 실시간 도시데이터', font=font(22, False), fill=(90, 90, 90))
        im.save(os.path.join(out_dir, f'q-{d["slug"]}.png'), optimize=True)
