<div align="center">

<img src="assets/readme/continuum-mark.svg" width="64" height="64" alt="Continuum" />

# Continuum

**에이전트의 작업을, 세션의 수명보다 길게.**

Codex의 네이티브 실행은 그대로 두고, 작업의 상태와 권한, 체크포인트를 관리하는 작업 연속성 계층입니다.

[한국어](README.md) · [English](README.en.md)<br />
[시작하기](#시작하기) · [검증 현황](#검증-현황) · [동작 방식](#동작-방식) · [로드맵](#로드맵)

</div>

> **Experimental Preview** — 현재 Ubuntu 24.04.4 / Codex CLI 0.172.0에서 제한된 실환경 검증을 진행하고 있습니다. 쿼터 기반 자동 재개는 아직 활성화되지 않았습니다.

## 왜 Continuum인가

에이전트에게 작업을 한 번 맡겼다면 사용량 한도나 프로세스 종료 때문에 같은 요청을 다시 설명하고, 작업 상태를 수동으로 복원해야 하는 일이 줄어들어야 합니다.

Continuum은 최초 요청과 완료 조건을 작업 단위로 보존하고, 정확한 네이티브 세션과 작업 공간에 연결합니다. 에이전트 자체를 다시 구현하지 않습니다. 모델 추론, 파일 편집, 네이티브 세션 저장은 Codex가 담당하고, Continuum은 실행의 경계와 작업 연속성을 관리합니다.

현재는 **Codex 단일 플랫폼의 반응형 재개(Reactive Resume)** 를 우선 검증합니다. 선제적 사용량 예측 및 다른 에이전트로의 작업 이전은 후속 범위입니다.

## 시작하기

현재 실행 모드는 정식 설치형 제품이 아닌 소스 체크아웃 기반 실험 기능입니다. Python 3.11 이상, Git, 검증된 Codex CLI 0.172.0 환경을 사용합니다. 실제 작업 실행에는 기존 ChatGPT 인증과 명시적인 승인이 필요합니다.

```bash
git clone https://github.com/ByeonDoHyeon06/continuum.git
cd continuum

# 합성 시나리오 실행 (모델 호출 없음)
python3 -m continuum demo

# 로컬 Codex 환경 확인
python3 -m continuum setup-status --provider codex --check-local
```

### 네이티브 개발 작업

`run-native`는 승인된 Git 커밋에서 격리 작업 공간을 만들고, 원래 요청과 변경 범위 및 완료 조건을 기록합니다. Codex가 내장 편집 기능으로 작업하고, Continuum은 지정된 테스트와 변경사항을 별도로 검증합니다.

다음은 [실환경 개발 실험](evidence/live/native-workspace/second-development.md)에 사용된 과제의 실행 미리보기입니다.

```bash
python3 -m continuum run-native --preview 'Add a manual recovery status hint.' \
  --change experiments/live/experimental_runtime.py \
  --change tests/test_experimental_runtime.py \
  --require-text experiments/live/experimental_runtime.py=manual_recovery_required \
  --require-text tests/test_experimental_runtime.py=test_status_exposes_manual_recovery_required \
  --test test_experimental_runtime.py --min-tests 14
```

미리보기는 모델 Turn을 실행하지 않습니다. 실제 실행하려면 `--preview`를 제거하고 표시된 실행 범위를 검토한 뒤 `run`을 입력해 승인합니다. 기본 모드는 독립 Thread 하나, 모델 Turn 하나, 지정된 파일 범위와 테스트 명령 하나로 제한됩니다. [PR #38](https://github.com/ByeonDoHyeon06/continuum/pull/38)의 실험용 옵션 `--max-turns 2`는 같은 Thread에서 독립 검증이 미충족 조건을 확인한 경우에만 두 번째 Turn을 허용합니다. 모델의 셸 실행, 네트워크, 외부 서비스 변경, 권한 확대, 자동 커밋 및 Push는 지원하지 않습니다. 결과는 격리 작업 공간에 남으며 원본 체크아웃에 자동 반영되지 않습니다.

Experimental Continuity를 명시적으로 선택하면 승인 미리보기에 전경 Turn 한도와 전체 유효기간이 표시됩니다. 재개용으로 남겨 둔 슬롯은 전경에서 사용할 수 없습니다. 자연 제한이 확인되면 승인된 범위에서 체크포인트와 읽기 전용 관측을 준비합니다. 실제 Canary는 비활성입니다. [사용 절차와 프로젝트별 설정 검토](docs/design/integrated-continuity-rehearsal.md)

### 작업 관리

```bash
python3 -m continuum status
python3 -m continuum status --task TASK_ID
python3 -m continuum cancel --task TASK_ID --confirm
python3 -m continuum status --task TASK_ID --recovery
```

기본 상태 저장소와 작업 ID는 네이티브 모드에서 자동 관리됩니다. 복구 출력에는 비공개 요청과 세션 식별 정보가 포함될 수 있으므로 외부에 공유하지 마세요.

- [네이티브 작업 모드](docs/design/codex-native-workspace.md) — 미리보기, 실행 범위, 취소
- [단일 파일 Experimental Runtime](docs/design/codex-experimental-runtime.md) — 제한된 산출물 생성 실험
- [로컬 등록 CLI](docs/design/operator-contract.md#use-the-current-registration-cli) — 실행 없이 등록·상태 조회·정리

## 검증 현황

아래 상태는 2026년 12월 15일 기준입니다. 기본 실행 경로는 PR #36에서 병합됐으며, 복수 Turn Pilot은 별도의 실험 브랜치에서 검증했습니다. 실환경 검증 범위는 각 기록의 승인된 격리 실험에 한정됩니다.

| 기능 | 상태 | 근거 |
| --- | --- | --- |
| 단일 파일 작업 실행 및 완료 검증 | 실환경 검증 | [첫 Runtime 실행](evidence/live/experimental-runtime/first-live.md) |
| 네이티브 다중 파일 편집 및 테스트 | 실환경 검증 | [개발 재실험](evidence/live/native-workspace/second-development.md) |
| 활성 Turn 취소 | 실환경 검증 (첫 편집 전) | [취소 실험](evidence/live/native-workspace/active-cancellation-after-trust-fix.md) |
| 안전 중단·동일 Thread 복구 | 실환경 검증 (주입된 중단 신호) | [복구 실험](evidence/live/controller-restart/first-live.md) |
| 체크포인트 이후 Controller 강제 종료·반복 복구 | 실환경 검증 (격리 fixture) | [후속 복구 실험](evidence/live/controller-restart/follow-up.md) |
| 5시간·7일 쿼터 조회 및 Shadow 저장 | 실환경 검증 (읽기 전용) | [Shadow 관측](evidence/live/quota-performance/shadow-60s.md) |
| systemd 예약 조회 및 중복 차단 | 개별 실환경 검증 | [예약 조회](evidence/live/scheduled-quota/report.md) · [소비된 Wake 재호출](evidence/live/scheduled-quota/consumed-wake.md) |
| 자연 제한 체크포인트 → 예약 관측 | 오프라인 검증 | [통합 fixture](evidence/live/native-workspace/continuity-offline.md) |
| 복수 Turn 실행 관리 | 실환경 검증 · 동일 Thread에서 조건부 두 번째 Turn | [첫 실환경 Pilot](evidence/live/native-workspace/first-pilot.md) |
| Pilot 개발 과제 완료 | 실패 · 독립 검증에서 상태 계약 오류 확인 | [실패 분석](evidence/live/native-workspace/first-pilot-follow-up.md) |
| 터미널 종료 이후 사용자 타이머 | 실환경 검증 (합성 Wake 한 건) | [터미널 종료 실험](evidence/live/systemd/terminal-close.md) |
| 계정 단위 Advisory | 실환경 검증 · 계정 일치, 읽기 전용 조회 1회 | [Advisory 실측](evidence/live/quota-performance/account-advisory.md) |
| 실험용 Continuity | 실제 개발 과제 1 Turn 정상 완료 · 합성 Wake로 실제 Advisory 예약 조회 통과 · 자연 제한 이후 경로 미검증 · Canary 비활성 | [첫 통합 실사용](evidence/live/native-workspace/first-integrated.md), [예약 실측](evidence/live/scheduled-quota/advisory-retry.md) |

### 실측 기록

| 실험 | 관측 결과 |
| --- | --- |
| 최초 Experimental Runtime | 14.30초 · 1 Turn · 단일 산출물 검증 |
| 네이티브 개발 재실험 | 18.75초 · 1 Turn · 두 파일 수정 · 14개 테스트 통과 |
| 활성 Turn 취소 | 중단 요청부터 종료 이벤트까지 18.74ms |
| 예약 기반 쿼터 조회 | 예정 시각부터 콜백 진입까지 1.129초 · 조회 1회 · 모델 Turn 0회 |

위 수치는 개별 실험의 관측값으로, 평균 성능이나 네이티브 대비 개선율이 아닙니다. 실제 공급자 쿼터 차감량은 확인되지 않았습니다. 최초 네이티브 개발 실험이 설정 무결성 검사에서 차단된 [기록](evidence/live/native-workspace/first-development.md)도 보존합니다.

## 동작 방식

```mermaid
flowchart TD
    A["원래 요청 · 완료 조건 · 실행 승인"] --> B["Codex 네이티브 실행"]
    B --> C{"종료 결과 검증"}
    C -->|완료 조건 충족| D["작업 완료"]
    C -->|안전한 제한 종료| E["SQLite 체크포인트"]
    C -->|미확정 효과 또는 설정 변경| F["차단 · 수동 검토"]
    E --> G["현재: 수동 복구 대기"]
    E -.-> H["검증 중: 예약 기반 쿼터 관측"]
    H -.-> I["목표: 승인된 동일 Thread 재개"]
```

현재 네이티브 실행은 안전하게 확인된 제한 종료를 수동 복구 대상으로 저장하도록 구현되어 있으며, 실제 자연 제한에서의 동작은 아직 검증되지 않았습니다. 점선은 통합 검증 중인 경로와 향후 목표입니다.

- **작업 계약:** 요청, 완료 조건, 실행 범위와 정확한 Thread/Turn을 영속화합니다.
- **네이티브 실행:** Codex가 추론과 파일 편집을 담당합니다. Continuum은 승인 범위, 작업 영수증, Git 변경사항 및 테스트를 검증합니다.
- **복구와 예약:** SQLite를 상태의 기준으로 사용하고, Wake·Lease를 통해 중복 실행을 방지합니다. 장시간 대기 중 App Server와 Controller를 종료하는 구조는 개별 예약 조회 실험에서 검증했습니다.
- **쿼터 관측:** 관측된 초기화 힌트와 실제 실행 허가를 구분합니다. 불확실한 계정·모델 적용 범위 또는 미확정 효과를 허가로 해석하지 않습니다.

## 로드맵

현재 목표는 사용자가 승인한 실제 개발 작업이 자연스러운 한도 제한을 경험한 뒤, 동일 세션에서 사용자 개입 없이 원래 완료 조건까지 도달하는 Codex MVP입니다.

| 단계 | 범위 |
| --- | --- |
| 현재 | 제한적 네이티브 실행, 체크포인트, Shadow 관측, 예약 및 복구 기반 |
| 다음 | Pilot의 성공적인 완료 검증, 자연 제한 및 초기화 관측, 일회성 재개 검증 |
| MVP | 실제 무인 자동 재개, 설치·제거, 호스트 생명주기 검증 |
| 이후 | 네이티브 대비 가치 평가, 선제적 예측 재검토, Claude Code·Gemini CLI 및 명시적 작업 이전 |

고정 15% 선제 중단 정책은 [M6.2 합성 비교](evidence/m6/comparison.md)에서 강제 중단 사례를 줄였지만 전체 합성 실행 시간이 21.29% 증가해 사전 기준을 통과하지 못했습니다. 해당 정책은 채택하지 않았습니다. 다른 에이전트로의 실제 작업 이전 역시 아직 검증되지 않았으며, 모델이나 계정을 임의로 전환하지 않습니다.

자세한 개발 단계와 승인 조건은 [로드맵](docs/roadmap.md)을 확인하세요.

## 문서

[아키텍처](docs/design/architecture.md) · [Codex MVP](docs/design/codex-reactive-mvp.md) · [Pilot 설계](docs/design/native-continuity-pilot.md) · [호환성](docs/design/compatibility.md) · [검증 게이트](docs/design/live-validation-gates.md) · [작업 이전](docs/design/task-portability.md) · [평가 기준](docs/design/evaluation.md) · [전체 문서](docs/README.md)

<sub>Continuum은 개발 중인 실험적 프로젝트입니다. 실제 한도 기반 자동 재개, 재부팅·절전 이후 복구 및 정식 배포는 검증이 완료되지 않았습니다.</sub>
