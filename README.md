# 마감지기 (Magamjigi)

> 고등학생 한 명의 **마감과 제출**을 지키는 Deep Agents 퍼스널 에이전트.
> 2026 LangChain Personal Agent Hackathon 출품작 · 개인 참가(한지유)

## 한 줄

공지·일정이 바뀌었을 때, **내가 물어보지 않아도** 알아차리고,
**바로 쓸 수 있는 결과물**(바뀐 항목이 표시된 마감표, 근거가 붙은 회신 초안,
그리고 **지금 할 일 Top 1~3** — 우선순위·소요시간·마감)까지 준비한다.
바뀐 게 없으면 **아무 말도 하지 않고**, 밖으로 나가는 행동은 **승인 전에는 하지 않는다.**

## 왜 만들었나

공모전·대회에 내는 일은 "글을 쓰는 일"보다 "바뀐 것을 따라가는 일"에서 더 자주 무너진다.

- 공고가 정정된다: 마감이 나흘 밀리고, 제출 형식이 늘고, 제출 메일 주소가 바뀐다.
- 같은 공지가 학급 단체방·집계 사이트·주최 메일로 세 번 도착한다.
- 이미 낸 공모전의 안내 메일이 다시 온다.
- 상금이 커 보이는 공고가 **만 18세 이상**이라, 마감이 임박해도 나는 낼 수 없다.
- 참가비가 있는 공고, 생성형 AI를 금지하는 공고는 볼 필요도 없다.

사람이 하면 매번 원문을 다시 열어 "무엇이 달라졌는지"를 대조해야 하고,
AI 비서가 흔히 하는 실수는 반대다. **별일 아닌 것까지 알리고, 이미 처리한 것도 다시 알린다.**
그래서 이 에이전트의 중심은 "무엇을 할까"가 아니라 **"무엇을 하지 않을까"**에 있다.

## 사용자

| 항목 | 값(샘플) |
|---|---|
| 대상 | 고등학생 2학년, 자연계 |
| 목표 | 이번 학기 공모전 2건 이상 수상 |
| 선호 | 참가비 있는 공모전 제외 · 만 18세 이상 전용 제외 · 생성형 AI 금지 공모전 제외 · 상금 10만 원 미만은 알리지 않음 |

선호는 `data/profile.yaml` 한 파일이다. **이 파일 한 줄을 바꾸면 같은 공지에 대한 판단이 바뀐다**(아래 '개인화' 참고).

## 동작 (한 이벤트가 지나가는 길)

```
이벤트(공지 도착·일정 변경)
   │
   ├─ ① 관문(gate, 규칙 기반·모델 호출 없음)  ← src/magamjigi/gate.py
   │     · 이미 제출·수상·종료된 건인가?      → 침묵
   │     · 같은 내용(해시)이 이미 처리됐는가?  → 침묵
   │     · 보드가 이미 그 원문을 반영 중인가?  → 침묵
   │     └ 아니면 통과
   │
   ├─ ② 판단(Deep Agents)                    ← src/magamjigi/agent.py
   │     read_notice(원문) · get_board(이전 상태) · get_history(내 이력) · get_profile(선호)
   │     → 무엇이 달라졌고, 이 사용자가 낼 수 있는 건인지 판단
   │
   ├─ ③ 결과물                              ← src/magamjigi/tools.py
   │     write_artifact('C-101_공지변경.md')  (바뀐 항목 표시 + 줄 번호 근거)
   │     또는 record_decision('silence'|'hold'|'action', 이유)
   │
   ├─ ③-1 조립 (모델 호출 없음)              ← src/magamjigi/priority.py
   │     원문·이전 원문·보드·선호에서 '지금 할 일 Top 1~3'을 계산해 결과물 끝에 붙인다
   │     (우선순위 = 차단성 2.0 + 필수성 1.5 + 긴급도 + 0.5×소요/60)
   │
   └─ ④ 통제
         queue_outbound(메일 초안) → **승인 대기**로만 남는다. 발송하지 않는다.
         사용자가 `magamjigi resolve … --reject` 하면 '보내지 않음'이 기록된다.
```

### Deep Agents를 쓴 지점

- 에이전트 본체는 `deepagents.create_deep_agent(...)`다. 도구 선택·반복·종료 판단을
  모델이 하고, 실행기(`runner.py`)는 이벤트를 넘기고 결과를 기록만 한다.
- **읽기 도구로 원문을 먼저 확인**한다(`read_notice`, `get_board`, `get_history`). 요약본을 믿지 않는다.
- **통제**는 도구 설계로 강제한다. 외부 발송 도구는 `queue_outbound` 하나뿐이고,
  이 도구는 승인 대기 파일만 만든다. 승인 없이 나가는 경로가 코드에 없다.
- 기록은 `runs/<run_id>/trace.jsonl`(모델·도구 호출 순서), `decision.json`(판단·근거),
  `record.json`(요약), `approvals.jsonl`(승인/거절)로 남는다.

## 최소 구현 범위 대응

| 요구 | 구현 |
|---|---|
| 사용자 — 대상·목표·선호 | `data/profile.yaml` (대상·목표·선호 3가지) |
| 입력 — 이벤트 하나 이상 | `data/events/*.json` 재생(공지 도착·정정) — 실시간 연동 없이 **로컬 이벤트 재생** 방식 |
| 판단 — Deep Agents + 읽기 도구 | `create_deep_agent` + `read_notice`/`get_board`/`get_history` |
| 결과 — 바로 쓸 수 있는 결과물 | `artifacts/*.md` — 변경 대조표, 근거 붙은 회신 초안, **지금 할 일 Top 1~3**(`priority.json`) |
| 통제 — 무개입·승인 후 실행 | 규칙 관문(침묵) + `queue_outbound` 승인 대기 + `resolve --reject` |
| 기록 — 입력·근거·도구 호출·행동/보류 사유 | `trace.jsonl` + `decision.json` + `approvals.jsonl` |

## 설치·실행 (3분)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1) 이벤트 하나 재생
python -m magamjigi replay data/events/E1_C101_notice_update.json

# 2) 전체 재생(관문에서 침묵하는 건 포함) — 마지막은 개인화 비교(프로필 변경)
python -m magamjigi replay --all

# 3) 지금 할 일만 계산(모델 0회) · 판단 정확도 자동 평가
python -m magamjigi plan data/events/E1_C101_notice_update.json
python -m magamjigi eval --gate-only     # 관문만 즉시(모델 0회)
python -m magamjigi eval                  # 12건 전체(모델 필요)

# 4) 승인 대기 확인 → 거절
python -m magamjigi list
python -m magamjigi resolve <run_id> AP-xxxxxxxx --reject --note "내가 직접 전화한다"
```

### 모델 설정

기본값은 **무료·익명 OpenAI 호환 엔드포인트**다(키 발급 없이 바로 실행, 호출 간격 제한 있음).

```bash
# 어떤 OpenAI 호환 엔드포인트든
export MAGAM_BASE_URL=https://api.openai.com/v1
export MAGAM_MODEL_NAME=gpt-4o-mini
export MAGAM_API_KEY=sk-...

# 또는 LangChain provider 문자열
export MAGAM_MODEL=openai:gpt-4o-mini
export MAGAM_MODEL=ollama:qwen2.5
```

- `MAGAM_MIN_INTERVAL`(기본 48초): 무료 엔드포인트의 호출 간격 제한 대응. 유료/로컬 모델은 `0`으로.
- 모델이 도구를 부르지 못하는 경우에도 관문과 승인 흐름은 그대로 동작한다(판단만 '보류'로 기록).

## 실행 기록 (제출물)

`docs/run-records/` 에 실제 실행 9건이 있다(모델 호출 포함, 2026-12-11 3차 제출).

| 실행 | 이벤트 | 관문 | 판단 | 지금 할 일 1순위 |
|---|---|---|---|---|
| E1 | C-101 공고 정정 | notice-changed | **행동** | A3 포스터 PDF 1장 만들기 (90분, D-7) |
| E2 | 같은 공지 재도착 | duplicate-content | 침묵 | — (모델 0회) |
| E3 | 이미 낸 공모전 안내 | already-closed | 침묵 | — (모델 0회) |
| E4 | 만 18세 이상 공모전 | new-contest | **보류** | — |
| E5 | C-106 정정(분량·마감) | notice-changed | **행동** | 원고를 원고지 20매로 맞추기 (100분, D-10) |
| E6 | 참가비 3만 원 공모전 | new-contest | **보류** | — |
| E7 | 같은 공지 · 선호 변경 | personalization-replay | **행동** | 세로형 60초 영상 제작 (150분, D-9) |
| E8 | 제출처가 모순된 공고 | new-contest | **행동 + 승인 대기 → 거절** | 제출처 확인·최종 주소 확정 (10분) |
| E9 | 접수 확인이 필요한 공고 | new-contest | **행동 + 승인 대기 → 승인** | 기사형 보고서 6쪽 작성 (90분, D-14) |

## 자동 평가 (정답 라벨 12건)

`data/eval/cases.json` 에 기대 판단(action/silence/hold)을 붙인 12건을 두고, 케이스마다 격리된 폴더에서 실행해 채점한다.

| 지표 | 값 |
|---|---|
| 3분류 정확도 | 9/9 (100%) — 판단까지 실행한 9건 |
| '모두 알린다' 기준선 | 66.7% |
| 관문 정확도 | 12/12 (100%) |
| 오탐률(알릴 필요 없는 건에 알림) | 0% (0/4) |
| 놓친 알림 | 0% (0/3) |
| 우선순위 블록 포함 · 1순위 일치 | 100% (3/3) |

미실행 3건(EV8·EV9·EV12)은 무료 엔드포인트의 일일 한도(IP당 100회)로 판단까지 가지 못했다.
`python scripts/eval_run.py --case EV8` 로 이어서 돌리고 `--report` 로 보고서를 다시 쓴다.

## 개인화 (같은 이벤트, 다른 선호)

`data/profile.yaml`(참가비 있는 공모전 제외) → **보류**.
`data/profiles/prize-agnostic.yaml`(참가비 3만 원까지 허용) → **행동**(준비 체크리스트 생성).
같은 원문·같은 이벤트(E6/E7)로 실행한 결과가 `docs/run-records/`에 나란히 있다.

## 기존 자산과 새로 구현한 범위

- 기존 자산: `deepagents`(LangChain), LangChain 코어 메시지/도구 규약. 그 외 외부 서비스 없음.
- 새로 구현: 관문(중복·해결·변경 없음 판정), 도구 8종, 승인 대기/거절 흐름, 실행기·기록 형식,
  샘플 이벤트·공지 7종, 무료 엔드포인트용 호출 간격·재시도 래퍼.
- 쓰지 않은 것: 실제 메일 발송, 실제 공모전 사이트 접속, 사용자 개인정보.

## 알려진 한계

1. **이벤트는 로컬 재생 방식**이다(`data/events/*.json` → 실행기 → 관문). 실제 메일함·캘린더에 붙이려면 같은 형식으로 이벤트를 만들어 넣는 입력 어댑터만 추가하면 된다(관문·판단·통제부는 그대로).
2. 무료 엔드포인트는 호출 간격(45초), 프롬프트 길이(16,000자), **IP당 하루 100회** 제한이 있어,
   실행기가 호출 간격을 지키고 도구 스키마를 8개로 줄였다. 유료·로컬 모델에서는 `MAGAM_MIN_INTERVAL=0`.
3. 근거 인용의 줄 번호는 모델이 도구 출력에서 옮겨 적는다. 실행 기록에서 한 건은 인용 범위가
   실제 파일보다 한 줄 넓게 적혔다(E8: `줄 9–11` → 실제 9–10). 문장 내용은 원문과 일치한다.
4. 공모전 사이트의 실제 제출 자동화는 하지 않는다(약관·실수 위험). '승인 대기'까지만 만든다.
5. 샘플 사용자(민서)와 공모전은 모두 가상이다. 실제 개인정보·API 키는 저장소에 없다.
6. **지금 할 일 계산은 규칙 기반**이라 공고 문구가 예상 밖이면 항목을 놓칠 수 있다. 그때는
   "공지 원문의 자격·마감·제출물 다시 확인"만 남기고, 틀린 소요시간을 지어내지 않는다.

## 폴더

```
data/            프로필·보드·이력·공지 원문·이벤트(재생용)·평가 라벨(eval/)
src/magamjigi/   gate.py agent.py tools.py priority.py evaluate.py runner.py model.py cli.py
docs/            설명서(11쪽) · 실행 기록 · 자동 평가 보고서 · 데모 페이지(GitHub Pages)
tests/           관문·도구·승인 테스트
```

## 라이선스

MIT
