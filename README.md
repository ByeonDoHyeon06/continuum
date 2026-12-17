<div align="center">

<img src="assets/readme/continuum-mark.svg" width="68" height="68" alt="" />

# Continuum

**AI 에이전트 실행 신뢰성 계층 · 현재 Codex 지원**

개발 작업의 요청, 권한, 완료 조건을 보존합니다. Codex가 격리된 Git 작업 공간에서 일하면<br />
Continuum은 실행 상태를 기록하고 승인된 변경 범위와 독립 검사로 완료를 확인합니다.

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

Python 3.11 이상과 Git이 필요합니다. 개발 체크아웃에서는 아래 명령을 사용하거나, 가상 환경에서 `python -m pip install .`로 설치한 뒤 `continuum` 명령을 실행하세요. 현재 인증 실행은 **Ubuntu 24.04 · Codex CLI 0.172.0**으로 제한됩니다. 기존 ChatGPT 인증과 명시적인 작업 승인이 필요합니다. 예약 관측을 선택한 경우 사용자 systemd가 필요합니다.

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
  --change continuum/runtime/experimental_runtime.py \
  --require-text 'continuum/runtime/experimental_runtime.py=Inspect the saved task state before continuing.' \
  --test test_experimental_runtime.py --min-tests 14 \
  --model gpt-6.2-sol --effort default
```

미리보기에서 소스 커밋, 쓰기 범위, 모델·추론 설정, 실행 예산과 테스트를 확인하세요. 실제로 실행하려면 같은 명령에서 `--preview`를 빼고 `run`을 입력해 승인합니다. 비대화형 환경에서는 미리보기에서 받은 전체 승인 다이제스트를 `--approve`로 전달합니다. 실행은 미리보기의 Git 커밋을 기준으로 시작하며, 변경은 별도 작업 공간에 남습니다.

독립 완료 검증은 커밋된 `tests/`에서 선택합니다. 그 밖의 검증 지원 파일은 `--verification-support FILE`로 지정하세요. 실행 중 두 범위가 읽기 전용으로 유지됩니다. 새로 작성하는 개발용 테스트는 보호 범위 밖에서 작업 결과로 다룰 수 있습니다. 기본 실행은 Thread 하나, 모델 Turn 하나, 승인된 파일 범위와 지정 테스트 명령 하나로 제한됩니다. 모델의 셸 실행, 네트워크 접근, 권한 상승, 자동 커밋·푸시는 허용되지 않습니다. 두 번째 전경 Turn은 승인된 예산 안에서 독립 검사가 미충족 조건을 확인했을 때만 실행됩니다. 반복 옵션은 [프로젝트 TOML](docs/design/integrated-continuity-rehearsal.md#reuse-project-defaults)을 만들고 `--profile continuum.toml`로 불러올 수 있습니다. 설정의 파일 범위와 예산은 미리보기에서 확인합니다.

### 3. 작업 관리

| 명령 | 용도 |
| --- | --- |
| `python3 -m continuum status` | 관리 중인 작업 목록 확인 |
| `python3 -m continuum status --task TASK_ID` | 상태, 남은 실행 한도, 다음 관측 시각 확인 |
| `python3 -m continuum status --task TASK_ID --recovery` | 복구에 필요한 체크포인트, 작업 공간, 정확한 Thread 확인 |
| `python3 -m continuum cancel --task TASK_ID --confirm` | 작업 승인 취소 및 예약이 있으면 정리 |

기본 로컬 상태 경로와 작업 ID는 자동으로 정해집니다. `--db`를 사용했다면 상태 확인에도 같은 경로를 지정하세요. 복구 출력에는 비공개 요청과 세션 식별자가 포함될 수 있습니다.

인증된 예약 관측을 사용하려면 `--experimental-continuity`, `--activate-continuity-observation`, 전체 작업 유효기간과 필요한 읽기 권한을 별도로 지정합니다. 제한이 발생하면 작업 상태와 예약 시각을 확인하세요. `canary-approval`은 정확한 복구 후보에 대한 동의를 기록합니다. 현재 Worker의 실제 모델 실행은 비활성 상태입니다. [실사용 및 복구 절차](docs/design/integrated-continuity-rehearsal.md)

## 동작 방식

```mermaid
flowchart TD
    A["작업 미리보기 · 사용자 승인"] --> B["격리 작업 공간에서 Codex 실행"]
    B -->|변경사항과 독립 테스트 검증| C["완료"]
    B -->|사용량 제한으로 종료 확인| D["SQLite 체크포인트"]
    D -->|별도로 승인된 읽기만 실행| E["예약 쿼터 관측"]
    D --> F["수동 복구 상태 확인"]
    E -.->|별도 승인·오프라인 검증| G["동일 Thread Canary"]
```

- **Codex App Server**가 파일 편집, 모델 Turn, 세션 이력 및 정확한 Thread 복구를 담당합니다.
- **Continuum Runtime**은 요청·권한·작업 공간을 고정하고, 도구 영수증·Git 변경·지정한 검증으로 완료 여부를 확인합니다.
- **SQLite와 사용자 systemd**는 각각 체크포인트·예약·실행권을 저장하고 읽기 예약을 전달합니다. 계정 수준 Advisory는 섀도 상태로 저장되며, 모델 실행권은 별도로 검증합니다. [아키텍처](docs/design/architecture.md#current-codex-preview)

## 검증 현황

| 근거 | 확인한 범위 |
| --- | --- |
| 실환경 개발 | 네이티브 파일 편집과 독립 완료 검증을 실제 작업에서 확인했습니다. 복수 Turn Pilot에서는 동일 Thread의 두 번째 Turn을 확인했고, 해당 과제는 완료 검증에 실패했습니다. [첫 통합 실사용](evidence/live/native-workspace/first-integrated.md) · [Pilot 결과](evidence/live/native-workspace/first-pilot.md) |
| 실환경 제어 | 주입된 신호를 사용한 중단과 동일 Thread 복구, 체크포인트 저장 후 Controller 종료 및 반복 복구, 첫 편집 전 활성 취소를 확인했습니다. [재시작 실험](evidence/live/controller-restart/follow-up.md) · [활성 취소](evidence/live/native-workspace/active-cancellation-after-trust-fix.md) |
| 실환경 읽기 | 합성 Wake에서 실제 계정 Advisory 1회, 동일 계정 확인, SQLite 재열기와 중복 차단을 확인했습니다. [예약 Advisory 실험](evidence/live/scheduled-quota/advisory-retry.md) |
| 오프라인 통합 | 프로토콜 fixture로 자연 제한 경로를 재현하고, 별도 Worker가 정확한 체크포인트·60초 이내 관측·일회성 실행권을 검증한 뒤 동일 Thread의 독립 완료 검사까지 처리하는 흐름을 검증했습니다. [Worker 증거](evidence/live/native-workspace/canary-worker-offline.md) |

**현재 개발 단계**에서는 설치 가능한 Codex-first MVP를 만들고 있습니다. 이후 통합 검증에서 실제 작업의 자연 제한, 체크포인트, 초기화 관측, 별도 승인된 동일 Thread Canary와 원래 완료 조건을 확인합니다. 실제 Canary와 무인 자동 기동은 비활성입니다. 고정 15% 선제 중단 정책의 합성 비교 결과는 **NO-GO**입니다. [로드맵](docs/roadmap.md) · [M6.2 결과](evidence/m6/comparison.md)

## 자세히 보기

[실사용·복구 가이드](docs/design/integrated-continuity-rehearsal.md) · [호환성](docs/design/compatibility.md) · [현재 상태 평가](docs/research/project-reassessment.md) · [전체 문서](docs/README.md)
