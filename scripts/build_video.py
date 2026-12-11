"""3분 이내 시연 영상 생성 (1280x720, 무음 + 한국어 캡션).

실행: python3 scripts/build_video.py  → docs/마감지기_시연영상.mp4
"""
from __future__ import annotations

import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1280, 720, 30
OUT = Path(__file__).resolve().parents[1] / "docs" / "마감지기_시연영상.mp4"

NAVY = (18, 35, 63)
INK = (34, 40, 47)
PAPER = (247, 249, 252)
WHITE = (255, 255, 255)
MUTED = (200, 214, 234)
GRAY = (120, 134, 153)
TEAL = (26, 160, 168)
AMBER = (212, 148, 42)
RED = (190, 84, 84)
DARK_TXT = (28, 36, 48)

F = "/workspace/Pretendard-{}.otf"
MONO = "/usr/share/fonts/pickle-hwp/NotoSansMonoCJKkr-Regular.otf"


def font(size: int, weight: str = "Regular") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(F.format(weight), size)


def mono(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(MONO, size)


def ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def fade(local: float, start: float, dur: float) -> int:
    a = ease((local - start) / dur)
    return int(255 * a)


def wrap(d: ImageDraw.ImageDraw, text: str, f, maxw: int) -> list[str]:
    words = text.split(" ")
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if d.textlength(trial, font=f) <= maxw:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def para(d, xy, text, f, fill, maxw, lh, alpha=255, anchor_left=True):
    lines = wrap(d, text, f, maxw)
    x, y = xy
    col = fill if alpha >= 255 else tuple(int(c * alpha / 255 + bgv * (1 - alpha / 255)) for c, bgv in zip(fill, BG))
    for line in lines:
        d.text((x, y), line, font=f, fill=col)
        y += lh
    return y


def typewriter(text: str, local: float, start: float, cps: float = 45) -> str:
    n = int(max(0.0, local - start) * cps)
    return text[:n]


def bg(base=NAVY):
    return Image.new("RGB", (W, H), base)


def chip(d, xy, text, f, bgc, fgc, pad=(14, 8)):
    x, y = xy
    w = d.textlength(text, font=f) + pad[0] * 2
    h = f.size + pad[1] * 2
    d.rounded_rectangle([x, y, x + w, y + h], radius=12, fill=bgc)
    d.text((x + pad[0], y + pad[1] - 2), text, font=f, fill=fgc)
    return w, h


def brand(d, dark=False):
    d.text((56, H - 46), "마감지기 · Deep Agents 개인 에이전트", font=font(15), fill=GRAY if not dark else (150, 162, 178))
    d.text((W - 56, H - 46), "2026 LangChain Personal Agent Hackathon", font=font(15), fill=GRAY if not dark else (150, 162, 178), anchor="ra")


SCENES = []


def scene(dur):
    def deco(fn):
        SCENES.append((dur, fn))
        return fn

    return deco


@scene(13)
def s1(d, img, t, dur):
    """문제: 공고가 바뀐다."""
    d.text((80, 92), "공고는 조용히 바뀐다", font=font(46, "Bold"), fill=WHITE)
    items = [
        ("마감", "12월 14일  →  12월 18일", 0.8),
        ("서류", "기획서 5쪽  →  + A3 포스터", 1.8),
        ("제출처", "contest@  →  dataidea2026@", 2.8),
        ("같은 공지", "단체방·집계 사이트·메일로 3번", 3.8),
    ]
    y = 200
    for label, value, st in items:
        a = fade(t, st, 0.6)
        if a <= 0:
            continue
        x = 80 + int((1 - ease((t - st) / 0.6)) * 30)
        d.rounded_rectangle([x, y, x + 1060, y + 86], radius=14, fill=(26, 46, 78))
        d.text((x + 28, y + 16), label, font=font(20, "SemiBold"), fill=TEAL)
        d.text((x + 28, y + 44), value, font=font(26), fill=(230, 238, 249))
        y += 100
    if t > 5.2:
        d.text((80, 640), "사람은 매번 원문을 다시 열어 눈으로 대조한다.", font=font(24), fill=MUTED)


@scene(14)
def s2(d, img, t, dur):
    d.text((80, 92), "사용자 한 명, 기준은 네 줄", font=font(44, "Bold"), fill=WHITE)
    a = fade(t, 0.4, 0.6)
    d.rounded_rectangle([80, 190, 1200, 300], radius=16, fill=(26, 46, 78))
    d.text((110, 212), "고등학생 2학년 민서", font=font(28, "Bold"), fill=WHITE)
    d.text((110, 252), "목표: 이번 학기 공모전 2건 이상 수상", font=font(22), fill=MUTED)
    prefs = ["참가비 있는 공모전 제외", "만 18세 이상 전용 제외", "생성형 AI 금지 제외", "상금 10만 원 미만 알리지 않음"]
    y = 340
    for i, p in enumerate(prefs):
        aa = fade(t, 1.2 + i * 0.55, 0.5)
        if aa > 0:
            chip(d, (80, y), p, font(21), (32, 58, 96), (215, 228, 245))
        y += 62
    if t > 4.6:
        d.text((80, 620), "이 네 줄이 '무엇을 알릴지'를 정한다.", font=font(24), fill=MUTED)


@scene(18)
def s3(d, img, t, dur):
    d.text((80, 84), "한 이벤트가 지나가는 길", font=font(44, "Bold"), fill=WHITE)
    steps = [
        ("① 관문", "중복·해결된 건·변경 없음은\n모델을 부르지 않고 침묵", TEAL, 0.6),
        ("② 판단", "Deep Agents가 원문·보드·이력·\n선호를 읽고 판단", (90, 140, 210), 1.9),
        ("③ 결과물", "바뀐 항목 대조표,\n근거 붙은 회신 초안", (120, 110, 190), 3.2),
        ("④ 통제", "외부 발송은 승인 대기로만.\n거절하면 아무것도 보내지 않음", AMBER, 4.5),
    ]
    x = 60
    for i, (title, body, color, st) in enumerate(steps):
        a = fade(t, st, 0.6)
        if a > 0:
            yy = 250 - int((1 - ease((t - st) / 0.6)) * 20)
            d.rounded_rectangle([x, yy, x + 270, yy + 250], radius=16, fill=(26, 46, 78))
            d.rectangle([x, yy, x + 270, yy + 6], fill=color)
            d.text((x + 22, yy + 26), title, font=font(26, "Bold"), fill=WHITE)
            for j, line in enumerate(body.split("\n")):
                d.text((x + 22, yy + 84 + j * 32), line, font=font(19), fill=MUTED)
            if i < 3:
                d.text((x + 285, yy + 120), "→", font=font(30), fill=(110, 130, 160))
        x += 295
    if t > 6.2:
        d.text((80, 560), "관문이 비용과 정확성을 동시에 지킨다. 실행 9건 중 2건은 모델 호출 0회로 침묵했다.",
               font=font(22), fill=MUTED)


@scene(32)
def s4(d, img, t, dur):
    d.text((56, 44), "정상 작동 — 공고 정정 (E1)", font=font(34, "Bold"), fill=WHITE)
    # 터미널
    term = [90, 120, 1210, 380]
    d.rounded_rectangle(term, radius=14, fill=(10, 20, 36))
    d.rectangle([90, 120, 1210, 152], fill=(24, 38, 58))
    for i, c in enumerate([(210, 90, 90), (210, 170, 80), (110, 180, 110)]):
        d.ellipse([108 + i * 22, 130, 120 + i * 22, 142], fill=c)
    d.text((200, 128), "magamjigi", font=mono(15), fill=(150, 170, 195))
    lines = [
        ("$ python -m magamjigi replay data/events/E1_C101_notice_update.json", (200, 210, 225)),
        ("관문: notice-changed — 보드 반영본과 원문이 다름", (150, 200, 220)),
        ("  read_notice → C-101 공고 정정 (줄 1-12)", (160, 230, 200)),
        ("  get_board → 이전: 12-14 마감, 기획서 5쪽", (160, 230, 200)),
        ("  get_profile → 선호 4개 확인", (160, 230, 200)),
        ("판단: action — 마감 연기·포스터 추가·제출처 변경", (250, 220, 150)),
        ("결과물: C-101_공지변경_마감표.md", (200, 210, 225)),
    ]
    y = 176
    for i, (line, color) in enumerate(lines):
        shown = typewriter(line, t, 0.5 + i * 1.15, 55)
        if shown:
            d.text((112, y), shown, font=mono(17), fill=color)
        y += 27
    # 결과물 표
    if t > 9.5:
        a = ease((t - 9.5) / 0.8)
        rows = [
            ("항목", "이전", "정정", "변경"),
            ("제출 마감", "12-14 23:59", "12-18 23:59", "4일 연기"),
            ("제출 서류", "기획서 5쪽", "+ A3 포스터", "포스터 추가"),
            ("제출 방법", "contest@mdeaf", "dataidea2026@mdeaf", "주소 변경"),
        ]
        x0, y0 = 90, 410
        widths = [180, 260, 380, 240]
        for r, row in enumerate(rows):
            x = x0
            for c, cell in enumerate(row):
                if r == 0:
                    d.rectangle([x, y0, x + widths[c], y0 + 42], fill=(30, 52, 84))
                    d.text((x + 14, y0 + 10), cell, font=font(18, "SemiBold"), fill=(190, 210, 235))
                else:
                    fill = (24, 40, 64) if r % 2 else (20, 34, 56)
                    d.rectangle([x, y0 + r * 48, x + widths[c], y0 + r * 48 + 48], fill=fill)
                    col = (235, 240, 248) if c != 3 else (250, 210, 140)
                    d.text((x + 14, y0 + r * 48 + 14), cell, font=font(18), fill=col)
                x += widths[c]
    if t > 13:
        d.text((90, 620), "근거: data/inbox/C-101_notice_v2.md 줄 7–9, 11", font=font(19), fill=(150, 165, 185))


@scene(16)
def s4b(d, img, t, dur):
    """대조표 다음에 오는 것 — 지금 할 일 Top 3."""
    d.text((56, 44), "대조표 다음 — 지금 할 일 Top 3", font=font(34, "Bold"), fill=WHITE)
    if t > 0.3:
        para(d, (56, 104), "바뀐 항목만 알려주면 \"그래서 뭘 먼저?\"가 남는다. 판단이 '행동'이면 실행기가 우선순위·소요 시간·마감을 붙인다.",
             font(20), MUTED, 1160, 30)
    rows = [
        ("1", "A3 포스터 PDF 1장 만들기", "90분", "12-18 23:59 (D-7)", "정정으로 새로 추가된 제출물 (줄 8)"),
        ("2", "새 주소로 제출 메일 보내기", "10분", "12-18 23:59 (D-7)", "주소가 바뀌면 접수 자체가 안 됨 (줄 9)"),
        ("3", "달력의 마감 고치기", "5분", "12-18 23:59 (D-7)", "마감이 4일 미뤄짐 (줄 7)"),
    ]
    x0, y0 = 56, 200
    widths = [70, 420, 110, 250, 390]
    head = ["순위", "할 일", "소요", "마감", "왜 지금"]
    x = x0
    for c, h in enumerate(head):
        d.rectangle([x, y0, x + widths[c], y0 + 44], fill=(30, 52, 84))
        d.text((x + 14, y0 + 12), h, font=font(18, "SemiBold"), fill=(190, 210, 235))
        x += widths[c]
    for r, row in enumerate(rows):
        st = 1.4 + r * 1.15
        if t < st:
            continue
        y = y0 + 44 + r * 62
        x = x0
        for c, cell in enumerate(row):
            d.rectangle([x, y, x + widths[c], y + 62], fill=(22, 38, 62) if r % 2 == 0 else (19, 33, 55))
            col = (235, 240, 248)
            if c == 0:
                col = TEAL
            if c == 1:
                col = WHITE
            d.text((x + 14, y + 18), cell, font=font(18, "Bold" if c == 1 else "Regular"), fill=col)
            x += widths[c]
    if t > 6.0:
        d.text((56, 440), "점수 = 차단성 2.0 + 필수성 1.5 + 긴급도 + 0.5×소요/60", font=font(21, "SemiBold"), fill=TEAL)
        d.text((56, 476), "모델이 문장을 지어내는 것이 아니라 원문·이전 원문·보드·선호에서 계산한다. 같은 입력이면 같은 목록.", font=font(18), fill=MUTED)
    if t > 8.0:
        d.rounded_rectangle([56, 530, 1224, 620], radius=12, fill=(10, 20, 36))
        lines = [
            "## 지금 할 일 Top 3",
            "| 1 | A3 포스터 PDF 1장 만들기 | 90분 | 12-18 23:59 (D-7) |",
            "합계 예상 소요 1시간 45분. 위에서부터 하면 마감 전에 끝납니다.",
        ]
        y = 548
        for line in lines:
            d.text((76, y), line, font=mono(16), fill=(200, 215, 235))
            y += 26


@scene(11)
def s4c(d, img, t, dur):
    """자동 평가 — 정확도와 오탐률."""
    d.text((56, 44), "자동 평가 — 정확도와 오탐률", font=font(34, "Bold"), fill=WHITE)
    if t > 0.4:
        para(d, (56, 104), "정답 라벨을 붙인 12건을 케이스마다 격리된 폴더에서 실행하고 채점한다. 케이스 목록도 저장소에 공개돼 있다.",
             font(20), MUTED, 1160, 30)
    cards = [
        ("9/9", "판단 정확도", "판단까지 실행한 9건", 0.9),
        ("12/12", "관문 정확도", "모델을 부를 건/말 건", 1.7),
        ("0%", "오탐률", "알릴 필요 없는 4건에 알림 0", 2.5),
        ("66.7%", "모든 알림 기준선", "비교 기준", 3.3),
    ]
    x = 56
    for value, label, desc, st in cards:
        if t > st:
            d.rounded_rectangle([x, 190, x + 278, 420], radius=16, fill=(22, 38, 62))
            d.text((x + 24, 214), label, font=font(19, "SemiBold"), fill=TEAL)
            d.text((x + 24, 258), value, font=font(48, "Bold"), fill=WHITE)
            para(d, (x + 24, 340), desc, font(17), MUTED, 230, 26)
        x += 295
    if t > 5.4:
        d.text((56, 470), "무료 엔드포인트 일일 한도로 3건(EV8·EV9·EV12)은 다음 날로 미뤘다. 지표는 실제 실행한 건으로만 계산했다.", font=font(19), fill=MUTED)
    if t > 7.0:
        d.text((56, 520), "케이스·라벨·실행 스크립트가 모두 저장소에 있어 제3자가 같은 방식으로 다시 잴 수 있다.", font=font(19), fill=(150, 165, 185))


@scene(22)
def s5(d, img, t, dur):
    d.text((56, 44), "침묵과 보류 — 하지 않는 일", font=font(34, "Bold"), fill=WHITE)
    # 왼쪽: 침묵
    if t > 0.4:
        d.rounded_rectangle([56, 120, 620, 500], radius=16, fill=(22, 38, 62))
        d.text((86, 148), "E2 · 같은 공지 재도착", font=font(24, "Bold"), fill=TEAL)
        d.text((86, 196), "판단: 침묵 (silence)", font=font(22), fill=WHITE)
        d.text((86, 240), "같은 원문 해시가 이미 처리 이력에 있어", font=font(19), fill=MUTED)
        d.text((86, 268), "모델을 부르지 않고 즉시 종료.", font=font(19), fill=MUTED)
        if t > 2.2:
            d.text((86, 330), "모델 호출 0회", font=font(40, "Bold"), fill=TEAL)
        if t > 3.4:
            d.text((86, 400), "E3 · 이미 낸 공모전 안내도", font=font(18), fill=MUTED)
            d.text((86, 428), "이력의 '제출완료'를 확인하고 개입하지 않음.", font=font(18), fill=MUTED)
    # 오른쪽: 보류
    if t > 1.0:
        d.rounded_rectangle([660, 120, 1224, 500], radius=16, fill=(22, 38, 62))
        d.text((690, 148), "E4 · 만 18세 이상 대학생 전용", font=font(24, "Bold"), fill=AMBER)
        d.text((690, 196), "판단: 보류 (hold)", font=font(22), fill=WHITE)
        d.text((690, 240), "\"민서는 고등학생이며, 공고는 만 18세 이상", font=font(18), fill=MUTED)
        d.text((690, 266), "대학생만 참가 가능하고 고등학생 참가 불가라고", font=font(18), fill=MUTED)
        d.text((690, 292), "명시합니다.\"", font=font(18), fill=MUTED)
        if t > 3.0:
            d.text((690, 350), "상금 300만 원·마감 임박", font=font(20), fill=(230, 238, 249))
            d.text((690, 384), "→ 그래도 권하지 않는다", font=font(28, "Bold"), fill=AMBER)
    if t > 5.0:
        d.text((56, 560), "AI 비서의 흔한 실패는 '너무 많이 알리는 것'이다. 마감지기는 반대를 기본값으로 둔다.",
               font=font(21), fill=MUTED)


@scene(26)
def s6(d, img, t, dur):
    d.text((56, 44), "통제 — 보내기 전에 멈춘다 (E8)", font=font(34, "Bold"), fill=WHITE)
    if t > 0.3:
        para(d, (56, 110), "공고 본문은 contest@, 별첨은 submit@ — 제출처가 서로 다르다. 에이전트는 확인 메일 초안을 만들어 '승인 대기'에 올린다.",
             font(20), MUTED, 1160, 30)
    if t > 1.6:
        d.rounded_rectangle([56, 190, 1224, 470], radius=14, fill=(245, 247, 250))
        d.text((84, 210), "승인 대기 · AP-5c8ae017", font=font(20, "Bold"), fill=DARK_TXT)
        body = [
            "제목: 제5회 청소년 통계 활용 공모전 제출처 확인 요청",
            "",
            "청소년통계교육원 담당자님께,",
            "공고 본문 5항은 contest@youthstat.or.kr, 별첨은 submit@youthstat.or.kr 로",
            "적혀 있어 제출처 확인을 부탁드립니다.",
        ]
        y = 250
        for line in body:
            d.text((84, y), line, font=font(19), fill=(45, 55, 70))
            y += 30
        if t > 4.0:
            chip(d, (84, 420), "발송되지 않음", font(17, "SemiBold"), (255, 236, 214), (160, 96, 20))
    if t > 5.2:
        cmd = typewriter('$ python -m magamjigi resolve 20261211-204931-E8 AP-5c8ae017 --reject --note "내가 직접 전화한다"', t, 5.2, 60)
        d.rounded_rectangle([56, 500, 1224, 556], radius=10, fill=(10, 20, 36))
        d.text((76, 518), cmd, font=mono(16), fill=(200, 215, 235))
    if t > 9.0:
        d.rounded_rectangle([56, 576, 1224, 646], radius=10, fill=(46, 28, 32))
        d.text((76, 594), "결과: rejected — 아무 것도 보내지 않음", font=font(22, "Bold"), fill=(250, 190, 190))
        d.text((640, 600), "sent/ 폴더 없음 · approvals.jsonl 기록", font=font(17), fill=(220, 175, 175))


@scene(14)
def s7(d, img, t, dur):
    d.text((56, 44), "개인화 — 같은 공지, 선호만 바꾸면", font=font(34, "Bold"), fill=WHITE)
    pairs = [
        ("선호 A · 참가비 있는 공모전 제외", "보류", "결과물 없음, 사유만 기록", AMBER, 0.6),
        ("선호 B · 참가비 3만 원까지 허용", "행동", "요건 대조표 + 준비 체크리스트", TEAL, 1.8),
    ]
    x = 56
    for title, decision, desc, color, st in pairs:
        if t > st:
            d.rounded_rectangle([x, 130, x + 570, 430], radius=16, fill=(22, 38, 62))
            d.text((x + 28, 156), title, font=font(22, "Bold"), fill=WHITE)
            d.text((x + 28, 230), decision, font=font(52, "Bold"), fill=color)
            para(d, (x + 28, 310), desc, font(20), MUTED, 500, 30)
            d.text((x + 28, 380), "입력은 같고 data/profile.yaml 만 다름", font=font(16), fill=(140, 158, 182))
        x += 610
    if t > 3.6:
        d.text((56, 520), "판단이 바뀌는 지점이 '사용자의 선호'라는 것을 실행 기록 E6·E7이 보여준다.", font=font(21), fill=MUTED)


@scene(12)
def s8(d, img, t, dur):
    d.text((56, 120), "마감지기", font=font(64, "Bold"), fill=WHITE)
    d.text((58, 210), "바뀐 것만 알리고, 바로 쓸 결과물을 남기고, 밖으로 나가기 전에 멈춘다.", font=font(24), fill=MUTED)
    rows = [
        ("데모", "hadangs516.github.io/magamjigi"),
        ("저장소", "github.com/hadangs516/magamjigi"),
        ("설명서", "11쪽 · 실행 기록 9건 · 테스트 21 passed · 평가 12건"),
    ]
    y = 300
    for label, value in rows:
        if t > 0.4 + y / 4000:
            d.text((58, y), label, font=font(18, "SemiBold"), fill=TEAL)
            d.text((170, y - 2), value, font=font(22), fill=(232, 240, 250))
        y += 58
    if t > 4.0:
        d.text((58, 500), "샘플 사용자·공모전은 모두 가상이며, 외부로 나가는 행동은 승인 뒤에만 실행됩니다.", font=font(18), fill=(150, 165, 185))


def main() -> None:
    total = sum(s[0] for s in SCENES)
    print("total", total, "s")
    proc = subprocess.Popen(
        [
            "ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
            "-i", "-", "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(OUT),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    assert proc.stdin
    clock = 0.0
    for dur, fn in SCENES:
        frames = int(dur * FPS)
        for i in range(frames):
            t = i / FPS
            img = bg()
            d = ImageDraw.Draw(img)
            brand(d)
            fn(d, img, t, dur)
            proc.stdin.write(img.tobytes())
        clock += dur
    proc.stdin.close()
    proc.wait()
    print("wrote", OUT, OUT.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
