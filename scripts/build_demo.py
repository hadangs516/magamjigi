"""docs/run-records/ → docs/index.html (GitHub Pages 데모 페이지)."""
from __future__ import annotations

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORDS = ROOT / "docs" / "run-records"

LABELS = {
    "E1": ("C-101 공고 정정", "마감 연기·서류 추가·제출처 변경을 대조표로 정리"),
    "E2": ("같은 공지 재도착", "같은 원문이라 모델을 부르지 않고 침묵"),
    "E3": ("이미 낸 공모전 안내", "제출완료 이력을 확인하고 개입하지 않음"),
    "E4": ("만 18세 이상 공모전", "마감이 임박해도 자격이 안 되면 권하지 않음"),
    "E5": ("C-106 정정 공고", "분량·마감·제출 방식 변경을 표로 정리"),
    "E6": ("참가비 3만 원 (선호 A)", "참가비 있는 공모전 제외 → 보류"),
    "E7": ("같은 공지 (선호 B)", "참가비 3만 원까지 허용 → 행동"),
    "E8": ("제출처가 모순된 공고", "확인 메일 초안 → 승인 대기 → 사용자 거절"),
    "E9": ("접수 확인이 필요한 공고", "확인 메일 초안 → 승인 대기 → 사용자 승인(발송 대기열)"),
}
BADGE = {"action": ("행동", "act"), "silence": ("침묵", "sil"), "hold": ("보류", "hold")}


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def load_runs() -> list[dict]:
    runs = []
    for d in sorted(p for p in RECORDS.iterdir() if p.is_dir()):
        rec = json.loads((d / "record.json").read_text(encoding="utf-8"))
        dec_path = d / "decision.json"
        dec = json.loads(dec_path.read_text(encoding="utf-8")) if dec_path.exists() else {}
        arts = []
        for f in sorted((d / "artifacts").glob("*")) if (d / "artifacts").exists() else []:
            arts.append({"name": f.name, "text": f.read_text(encoding="utf-8")})
        trace = []
        tpath = d / "trace.jsonl"
        if tpath.exists():
            for line in tpath.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                if row.get("type") == "AIMessage" and row.get("tool_calls"):
                    continue
                elif row.get("type") == "ToolMessage":
                    trace.append(f"{row.get('tool')}")
        pri = []
        ppath = d / "priority.json"
        if ppath.exists():
            pri = json.loads(ppath.read_text(encoding="utf-8"))
        approvals = []
        apath = d / "approvals.jsonl"
        if apath.exists():
            approvals = [json.loads(l) for l in apath.read_text(encoding="utf-8").splitlines() if l.strip()]
        runs.append({"record": rec, "decision": dec, "artifacts": arts, "trace": trace, "approvals": approvals, "priority": pri})
    return runs


def card(run: dict) -> str:
    rec = run["record"]
    dec = run["decision"]
    title, sub = LABELS.get(rec["event_id"], (rec["event_id"], ""))
    label, cls = BADGE.get(rec["decision"], (rec["decision"], "act"))
    evidence = "".join(f"<li><code>{esc(e)}</code></li>" for e in (dec.get("evidence") or []))
    arts = "".join(
        f"<details><summary>결과물 · {esc(a['name'])}</summary><pre>{esc(a['text'])}</pre></details>"
        for a in run["artifacts"]
    )
    approval = ""
    if rec.get("pending"):
        note = run["approvals"][0]["note"] if run["approvals"] else ""
        status = run["approvals"][0]["decision"] if run["approvals"] else "pending"
        approval = (
            f"<div class='approval'><b>승인 대기 {esc(', '.join(rec['pending']))}</b>"
            f"<span>결과: {esc(status)}</span>"
            + (f"<span>사용자 메모: {esc(note)}</span>" if note else "")
            + "</div>"
        )
    return f"""
    <article class="card">
      <div class="card-top"><span class="ev">{esc(rec['event_id'])}</span><span class="badge {cls}">{esc(label)}</span></div>
      <h3>{esc(title)}</h3>
      <p class="sub">{esc(sub)}</p>
      <p class="reason">{esc(dec.get('reason',''))}</p>
      {f'<ul class="ev-list">근거 {evidence}</ul>' if evidence else ''}
      {f'<p class="trace">도구 호출: {" → ".join(esc(t) for t in run["trace"])}</p>' if run["trace"] else '<p class="trace">모델 호출 없음(관문에서 종료)</p>'}
      {f'<p class="priority">지금 할 일 1순위: <b>{esc(run["priority"][0]["title"])}</b> · {run["priority"][0]["est_minutes"]}분 · {esc(run["priority"][0]["due"])}</p>' if run["priority"] else ''}
      {approval}
      {arts}
    </article>"""


def eval_table() -> str:
    path = ROOT / "docs" / "eval" / "latest.json"
    if not path.exists():
        return ""
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data["summary"]["rows"]
    body = "".join(
        f"<tr><td>{esc(r['id'])}</td><td>{esc(r['label'])}</td><td>{esc(r['expect'])}</td>"
        f"<td>{esc(r['actual'] or '미실행(무료 한도)')}</td><td>{'일치' if r['actual'] == r['expect'] else ('—' if not r['actual'] else '불일치')}</td></tr>"
        for r in rows
    )
    return (
        "<table class=\"cases\"><tr><th>케이스</th><th>내용</th><th>기대</th><th>실제</th><th>판정</th></tr>"
        + body
        + "</table>"
    )


def build() -> None:
    runs = load_runs()
    etable = eval_table()
    cards = "\n".join(card(r) for r in runs)
    page = f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>마감지기 — 마감과 제출을 지키는 개인 에이전트</title>
<style>
  :root {{ --navy:#12233F; --blue:#1B4F8A; --ink:#22282F; --gray:#5B6573; --line:#DCE4EE; --bg:#F7F9FC;
           --act:#0E7C86; --sil:#6B7280; --hold:#A45A00; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:"Pretendard","Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif; color:var(--ink); background:#fff; line-height:1.6; }}
  .wrap {{ max-width:980px; margin:0 auto; padding:0 20px; }}
  header {{ background:var(--navy); color:#fff; padding:56px 0 44px; }}
  header h1 {{ font-size:34px; margin:0 0 6px; letter-spacing:-0.02em; }}
  header .tag {{ font-size:15px; color:#C8D6EA; margin:0 0 18px; }}
  header p.lead {{ font-size:17px; color:#E6EEF9; max-width:720px; }}
  .pill {{ display:inline-block; font-size:12px; padding:4px 10px; border:1px solid rgba(255,255,255,.35); border-radius:999px; margin-right:6px; color:#DCE8F7; }}
  section {{ padding:44px 0; border-bottom:1px solid var(--line); }}
  h2 {{ font-size:22px; color:var(--navy); margin:0 0 14px; }}
  .flow {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; }}
  .step {{ border:1px solid var(--line); border-radius:12px; padding:14px; background:var(--bg); }}
  .step b {{ display:block; color:var(--blue); font-size:13px; margin-bottom:6px; }}
  .step span {{ font-size:13.5px; color:var(--gray); }}
  .cards {{ display:grid; grid-template-columns:repeat(2,1fr); gap:16px; }}
  .card {{ border:1px solid var(--line); border-radius:14px; padding:18px; background:#fff; }}
  .card-top {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:8px; }}
  .ev {{ font-size:12px; color:var(--gray); letter-spacing:.08em; }}
  .badge {{ font-size:12px; font-weight:700; color:#fff; padding:3px 10px; border-radius:999px; }}
  .badge.act {{ background:var(--act); }} .badge.sil {{ background:var(--sil); }} .badge.hold {{ background:var(--hold); }}
  .card h3 {{ font-size:16px; margin:0 0 4px; }}
  .sub {{ font-size:13.5px; color:var(--gray); margin:0 0 10px; }}
  .reason {{ font-size:14px; margin:0 0 10px; }}
  .ev-list {{ font-size:12.5px; color:var(--gray); margin:0 0 10px; padding-left:18px; }}
  .trace {{ font-size:12px; color:var(--blue); background:var(--bg); padding:8px 10px; border-radius:8px; margin:0 0 10px; }}
  .priority {{ font-size:13px; color:var(--navy); background:#F0F7F6; border-left:3px solid var(--act); padding:8px 10px; border-radius:6px; margin:0 0 10px; }}
  .metric {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; }}
  .metric div {{ border:1px solid var(--line); border-radius:12px; padding:14px; background:var(--bg); }}
  .metric b {{ display:block; font-size:24px; color:var(--navy); }}
  .metric span {{ font-size:12.5px; color:var(--gray); }}
  table.cases {{ width:100%; border-collapse:collapse; font-size:13px; }}
  table.cases th, table.cases td {{ border:1px solid var(--line); padding:6px 8px; text-align:left; }}
  table.cases th {{ background:var(--navy); color:#fff; font-weight:600; }}
  .approval {{ border-left:3px solid var(--hold); background:#FFF8EF; padding:10px 12px; border-radius:6px; font-size:13px; margin-bottom:10px; }}
  .approval span {{ display:block; color:var(--gray); }}
  details {{ border-top:1px solid var(--line); padding-top:8px; }}
  summary {{ cursor:pointer; font-size:13px; color:var(--blue); font-weight:600; }}
  pre {{ white-space:pre-wrap; font-size:12.5px; background:var(--bg); padding:12px; border-radius:8px; overflow:auto; }}
  .split {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; }}
  .box {{ border:1px solid var(--line); border-radius:12px; padding:16px; }}
  .box h3 {{ margin:0 0 8px; font-size:15px; color:var(--navy); }}
  code {{ background:var(--bg); padding:1px 5px; border-radius:4px; font-size:12.5px; }}
  pre.cmd {{ background:var(--navy); color:#EAF1FA; }}
  footer {{ padding:30px 0 60px; color:var(--gray); font-size:13px; }}
  @media (max-width:760px) {{ .flow, .cards, .split, .metric {{ grid-template-columns:1fr; }} header h1 {{ font-size:26px; }} }}
</style>
</head>
<body>
<header><div class="wrap">
  <span class="pill">2026 LangChain Personal Agent Hackathon</span><span class="pill">Deep Agents</span><span class="pill">개인 참가</span>
  <h1>마감지기</h1>
  <p class="tag">Magamjigi · 마감과 제출을 지키는 개인 에이전트</p>
  <p class="lead">공지와 일정이 바뀌었을 때, 묻지 않아도 알아차리고 <b>바로 쓸 수 있는 결과물</b>을 만들어 둡니다.
  바뀐 것이 없으면 아무 말도 하지 않고, 밖으로 나가는 행동은 승인 전에는 하지 않습니다.</p>
  <p style="margin-top:18px"><a href="마감지기_시연영상.mp4" style="color:#8FD6FF">▶ 시연 영상 보기 (3분 30초)</a></p>
</div></header>

<section><div class="wrap">
  <h2>한 이벤트가 지나가는 길</h2>
  <div class="flow">
    <div class="step"><b>① 관문</b><span>중복·해결된 건·변경 없음은 모델을 부르지 않고 침묵</span></div>
    <div class="step"><b>② 판단 (Deep Agents)</b><span>공지 원문·보드·이력·선호를 읽고 무엇이 달라졌는지 판단</span></div>
    <div class="step"><b>③ 결과물</b><span>바뀐 항목 대조표, 근거 붙은 회신 초안</span></div>
    <div class="step"><b>④ 통제</b><span>외부 발송은 승인 대기로만. 거절하면 아무 것도 보내지 않음</span></div>
  </div>
</div></section>

<section><div class="wrap">
  <h2>실제 실행 기록 9건</h2>
  <p class="sub">2026-12-11 실행. 카드를 열면 결과물 원문과 호출 순서를 볼 수 있습니다.</p>
  <div class="cards">{cards}</div>
</div></section>

<section><div class="wrap">
  <h2>대조표 다음에 오는 것 — 지금 할 일 Top 1~3</h2>
  <p class="sub">판단이 '행동'이면 결과물 끝에 <b>우선순위·예상 소요·마감</b>이 붙습니다. 모델이 쓴 문장이 아니라 공지 원문·이전 원문·보드·선호에서 규칙으로 계산합니다(같은 입력 → 같은 목록).</p>
  <div class="split">
    <div class="box">
      <h3>점수 = 차단성 2.0 + 필수성 1.5 + 긴급도 + 0.5×소요/60</h3>
      <p class="sub">차단성: 제출처 모순·주소 변경·참가비 미입금처럼 이것 때문에 접수가 안 되는 항목<br>
      필수성: 공고가 요구하는 산출물(포스터·원고·영상·보고서)<br>
      긴급도: D-2 이하 10 · D-4 8 · D-7 6 · D-14 4 · 그 밖 2</p>
    </div>
    <div class="box">
      <h3>E1 실행의 실제 출력</h3>
      <table class="cases">
        <tr><th>순위</th><th>할 일</th><th>소요</th><th>마감</th></tr>
        <tr><td>1</td><td>A3 포스터 PDF 1장 만들기</td><td>90분</td><td>12-18 (D-7)</td></tr>
        <tr><td>2</td><td>새 주소로 제출 메일 보내기</td><td>10분</td><td>12-18 (D-7)</td></tr>
        <tr><td>3</td><td>달력의 마감 고치기</td><td>5분</td><td>12-18 (D-7)</td></tr>
      </table>
    </div>
  </div>
</div></section>

<section><div class="wrap">
  <h2>자동 평가 — 정확도와 오탐률</h2>
  <div class="metric">
    <div><b>9/9</b><span>판단 정확도(실행 9건)</span></div>
    <div><b>12/12</b><span>관문 정확도(12건)</span></div>
    <div><b>0%</b><span>오탐률(0/4)</span></div>
    <div><b>66.7%</b><span>'모두 알린다' 기준선</span></div>
  </div>
  <p class="sub">정답 라벨을 붙인 12건(<code>data/eval/cases.json</code>)을 케이스마다 격리된 폴더에서 실행해 채점합니다. 무료 엔드포인트 일일 한도로 3건(EV8·EV9·EV12)은 다음 날로 미뤘고, 지표는 실제 실행한 건으로 계산했습니다.</p>
  {etable}
</div></section>

<section><div class="wrap">
  <h2>같은 공지, 선호만 바꾸면</h2>
  <div class="split">
    <div class="box"><h3>선호 A · 참가비 있는 공모전 제외</h3><p>참가비 3만 원 → <b>보류</b>. 사유만 남기고 결과물을 만들지 않습니다.</p></div>
    <div class="box"><h3>선호 B · 참가비 3만 원까지 허용</h3><p>같은 공지 → <b>행동</b>. 요건 대조표와 준비 체크리스트를 만듭니다.</p></div>
  </div>
  <p class="sub">입력은 같고 <code>data/profile.yaml</code>만 다릅니다. 판단이 바뀌는 지점이 사용자의 선호라는 것을 실행 기록 E6·E7이 보여줍니다.</p>
</div></section>

<section><div class="wrap">
  <h2>직접 실행해 보기</h2>
  <pre class="cmd">git clone https://github.com/hadangs516/magamjigi
cd magamjigi &amp;&amp; pip install -r requirements.txt
python -m magamjigi replay data/events/E1_C101_notice_update.json
python -m magamjigi replay --all          # 9건 (E2·E3은 모델 호출 없이 침묵)
python -m magamjigi plan data/events/E1_C101_notice_update.json   # 지금 할 일(모델 0회)
python -m magamjigi eval --gate-only     # 관문 12건 즉시 채점(모델 0회)
python -m magamjigi resolve &lt;run_id&gt; &lt;ticket&gt; --reject   # 승인 거절</pre>
  <p class="sub">기본값은 무료·익명 OpenAI 호환 엔드포인트라 키 없이 바로 돕니다. OpenAI·Ollama 등 원하는 모델로 바꿀 수 있습니다.
  테스트는 <code>pytest -q</code> → 21 passed.</p>
</div></section>

<footer><div class="wrap">
  만든 사람: 한지유 · 저장소 <a href="https://github.com/hadangs516/magamjigi">github.com/hadangs516/magamjigi</a> ·
  설계 설명서 <a href="마감지기_설명서.pdf">PDF</a> · MIT License<br>
  만든 방법: LangChain Deep Agents로 구성하고, 기획·문안·교차 점검은 ChatGPT와 Claude를 함께 썼습니다. 샘플 사용자·공모전은 모두 가상입니다.
</div></footer>
</body></html>
"""
    (ROOT / "docs" / "index.html").write_text(page, encoding="utf-8")
    print("wrote docs/index.html", len(page), "bytes")


if __name__ == "__main__":
    build()
