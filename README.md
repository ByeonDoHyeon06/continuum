<div align="center">

<img src="assets/readme/continuum-mark.svg" width="68" height="68" alt="" />

# Continuum

**Codex 작업의 상태와 승인 범위를 보존합니다.**

격리된 Git 작업 공간에서 Codex를 실행하고, 원래 요청·완료 조건·Thread를 기록합니다.<br />
작업 결과는 변경 범위와 지정한 테스트를 기준으로 검증합니다.

[English](README.en.md) · [시작하기](#시작하기) · [동작 방식](#동작-방식) · [검증 현황](#검증-현황)

<picture>
  <source media="(max-width: 600px)" srcset="assets/readme/native-preview-mobile.png" />
  <img src="assets/readme/native-preview.png" width="800" alt="run-native 미리보기. 변경 파일 한 개, 지정 테스트, 전경 실행 1 Turn과 120초, 네트워크 비활성." />
</picture>

<sub>실제 <code>run-native --preview</code> 출력에서 실행 범위를 발췌했습니다.</sub>

</div>

> **Experimental Preview** · Codex로 실제 개발 과제를 수행해 결과까지 검증했습니다. 자연적으로 발생한 사용량 제한 이후 동일 Thread 재개는 실환경 검증이 남아 있으며, 실제 Canary와 자동 재개는 비활성입니다.

## 시작하기

### 1. 로컬 환경 확인

소스 체크아웃에서 실행합니다. Python 3.11 이상과 Git이 필요합니다. 인증된 실행은 **Ubuntu 24.04 · Codex CLI 0.172.0** 조합에서 검증했습니다. 실제 작업에는 기존 ChatGPT 인증과 명시적 승인이 필요하며, 예약 관측은 사용자 systemd를 사용합니다.

```bash
git clone https://github.com/ByeonDoHyeon06/continuum.git
cd continuum

python3 -m continuum setup-status --provider codex --check-local
python3 -m continuum demo
```

환경 확인과 합성 데모는 모델 호출이나 쿼터 조회 없이 실행됩니다.

### 2. 작업 미리보기

예제는 Controller가 사라졌을 때 표시할 다음 단계 안내를 추가하는 작업입니다. 자신의 작업에서는 요청, 변경 파일, 검증 조건을 실제 범위에 맞춰 지정하세요.

```bash
python3 -m continuum run-native --preview \
  'Add a next-step hint when the task Controller is unavailable.' \
  --change experiments/live/experimental_runtime.py \
  --require-text 'experiments/live/experimental_runtime.py=Inspect the saved task state before continuing.' \
  --test test_experimental_runtime.py --min-tests 14 \
  --model gpt-6.2-sol --effort default
```

미리보기에서 소스 커밋, 쓰기 범위, 모델·추론 설정, 실행 예산과 테스트를 확인하세요. 실제로 실행하려면 같은 명령에서 `--preview`를 빼고 `run`을 입력해 승인합니다. 결과는 원본 저장소와 분리된 작업 공간에 남습니다.

기본 실행은 Thread 하나, 모델 Turn 하나, 승인된 파일 범위와 지정 테스트 명령 하나로 제한됩니다. 모델의 셸 실행, 네트워크 접근, 권한 상승, 자동 커밋·푸시는 허용되지 않습니다. 복수 Turn, 예약 관측 권한, 프로젝트별 반복 옵션은 [실사용 가이드](docs/design/integrated-continuity-rehearsal.md#reuse-project-defaults)를 참고하세요.

### 3. 작업 관리

| 명령 | 용도 |
| --- | --- |
| `python3 -m continuum status` | 관리 중인 작업 목록 확인 |
| `python3 -m continuum status --task TASK_ID` | 상태, 남은 실행 한도, 다음 관측 시각 확인 |
| `python3 -m continuum status --task TASK_ID --recovery` | 복구에 필요한 체크포인트, 작업 공간, 정확한 Thread 확인 |
| `python3 -m continuum cancel --task TASK_ID --confirm` | 작업 승인 취소 및 예약이 있으면 정리 |

기본 로컬 상태 경로와 작업 ID는 자동으로 정해집니다. `--db`를 사용했다면 상태 확인에도 같은 경로를 지정하세요. 복구 출력에는 비공개 요청과 세션 식별자가 포함될 수 있습니다.

## 동작 방식

```mermaid
flowchart TD
    A["작업 미리보기 · 사용자 승인"] --> B["격리 작업 공간에서 Codex 실행"]
    B -->|변경사항과 독립 테스트 검증| C["완료"]
    B -->|사용량 제한으로 종료 확인| D["SQLite 체크포인트"]
    D -->|별도로 승인된 읽기만 실행| E["예약 쿼터 관측"]
    D --> F["수동 복구 상태 확인"]
    E -.->|오프라인 검증| G["사전 승인된 동일 Thread 재개"]
```

Codex는 편집과 모델 실행을 담당합니다. Continuum은 작업의 승인 범위와 완료 조건을 보존하고, 재개가 필요한 경우 정확한 Thread와 변경사항을 검증합니다. 예약 관측은 읽기 전용이며 별도의 실행 권한을 부여하지 않습니다. 자연 제한 시 확인할 상태와 `canary-approval` 절차는 [자연 제한 복구 가이드](docs/design/integrated-continuity-rehearsal.md#from-a-terminal-limit-to-scheduled-observation)에 있습니다.

## 검증 현황

| 기능 | 확인한 범위 |
| --- | --- |
| 네이티브 파일 편집과 독립 완료 검증 | 실환경에서 통합 개발 과제 1 Turn, 지정 테스트 14개, 독립 미리보기 검사 4개 통과. [첫 통합 실사용](evidence/live/native-workspace/first-integrated.md) |
| 중단과 동일 Thread 복구 | 주입된 중단 신호로 Controller 재시작, 체크포인트 저장 이후 강제 종료, 반복 복구를 실환경에서 확인. [재시작](evidence/live/controller-restart/first-live.md) · [후속 실험](evidence/live/controller-restart/follow-up.md) |
| 예약 기반 쿼터 관측 | 합성 Wake로 실제 읽기 1회, 같은 계정 확인, SQLite 재열기 및 중복 차단. [예약 Advisory 재실험](evidence/live/scheduled-quota/advisory-retry.md) |
| 사용량 제한 이후 Canary 실행 | 체크포인트별 사전 승인, 60초 신선도 검사, 단일 실행 예약, 동일 Thread 및 독립 완료 검증을 오프라인에서 확인. [Canary 검증 범위](docs/design/integrated-continuity-rehearsal.md#keep-approval-separate-from-the-60-second-evidence-window) |

첫 통합 개발 과제의 전체 CLI 실행 시간은 **21.90초**였습니다. 이는 해당 실험 한 건의 관측값입니다. 초기 [설정 무결성 차단](evidence/live/native-workspace/first-development.md), [복수 Turn 과제의 완료 검증 실패](evidence/live/native-workspace/first-pilot-follow-up.md), [예약 Advisory 최초 실패](evidence/live/scheduled-quota/advisory-first.md)도 기록에 남아 있습니다.

다음 관문은 실제 개발 작업에서 자연 한도가 발생했을 때 체크포인트와 예약 관측을 검증하고, 별도 승인으로 동일 Thread에서 한 번 재개해 원래 완료 조건을 확인하는 것입니다. [M6.2 합성 비교](evidence/m6/comparison.md)의 고정 15% 선제 중단 정책은 **NO-GO**입니다.

## 자세히 보기

[실사용·복구 가이드](docs/design/integrated-continuity-rehearsal.md) · [호환성](docs/design/compatibility.md) · [아키텍처](docs/design/architecture.md) · [로드맵](docs/roadmap.md) · [전체 문서](docs/README.md)
