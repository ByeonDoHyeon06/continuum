# Continuum 프로젝트 재평가

2026-12-16 기준 [`main`의 `c687d2c`](https://github.com/ByeonDoHyeon06/continuum/commit/c687d2c44689e96a060798f4d9c423d0993fd7c3)을 검토했다. PR에 보존된 후보 패치와 병합된 구현을 구분했다. **해결**은 지적 범위의 구현과 확인이 완료된 경우, **부분 해결**은 확인된 개선과 남은 결함이 함께 있는 경우, **계획 반영**은 해결안이 문서에 있고 구현이 남은 경우, **미해결**은 핵심 검증 결과가 없는 경우를 뜻한다.

## 이전 평가 항목별 판정

| 이전 지적 | 판정 | 소스·문서·이력 근거 |
| --- | --- | --- |
| 핵심 기능보다 기반 개발이 앞섬 | 부분 해결 | PR #39의 첫 실제 통합 작업은 기존 Runtime과 SQLite를 재사용해 1 Turn으로 완료됐다. PR #41은 Phase 1을 자연 한도를 만난 실제 작업에 집중하도록 좁혔다. 핵심 연속성의 완료 증거는 아직 없다. [첫 통합 작업](../../evidence/live/native-workspace/first-integrated.md) · [PR #41](https://github.com/ByeonDoHyeon06/continuum/pull/41) |
| 자연 한도 이후 동일 Thread 자동 재개 | 미해결 | 주입된 신호에서 정확한 Thread 복구가 확인됐고, 합성 예약이 실제 읽기를 전달했다. 별도 Worker의 일회성 재개는 fixture로 검증했다. 실제 개발 작업에서 자연 한도, 초기화, 동일 Thread 재개와 원래 완료 조건까지 연결된 기록은 없다. Worker의 실환경 실행은 차단되며 읽기 서비스는 Worker를 시작하지 않는다. [Worker 소스](../../experiments/live/native_canary.py) · [오프라인 증거](../../evidence/live/native-workspace/canary-worker-offline.md) · [실환경 게이트](../design/live-validation-gates.md) |
| 제품 Runtime과 실험 코드 혼재 | 계획 반영 | 공개 CLI의 `run-native`, 상태와 복구 명령, `canary-approval`이 `experiments/live`를 호출한다. 활성 콜백과 Worker도 시험 드라이버와 같은 디렉터리에 있다. PR #41에 분리 과제가 기록됐고 경계는 그대로다. [CLI](../../continuum/__main__.py) · [실제 읽기 콜백](../../experiments/live/native_live_continuity.py) · [PR #41](https://github.com/ByeonDoHyeon06/continuum/pull/41) |
| 모듈 간 private 의존 및 내부 구현 결합 | 계획 반영 | Worker가 `native_observation._checkpoint`와 `native_live_continuity._verify_runtime`을 가져오고, 관측 Runtime이 `OfflineTaskStore._commit`, `_history` 및 private 해시를 사용한다. CLI도 작업 목록에서 SQLite 연결과 테이블 모양을 직접 사용한다. 저장소 규칙을 변경하면 Core, CLI, 실험 드라이버를 함께 확인해야 한다. [Worker](../../experiments/live/native_canary.py) · [관측 Runtime](../../experiments/live/native_observation.py) · [CLI](../../continuum/__main__.py) |
| 복잡한 CLI와 프로젝트별 설정 부재 | 부분 해결 | 기본 DB 위치와 작업 ID가 자동으로 결정된다. `run-native --preview`와 간소화된 `status`·`cancel`을 사용할 수 있다. 프로젝트별 TOML은 제안 단계다. 문서의 셸 배열로 반복 옵션을 줄일 수 있으며, 작업별 파일·검사·관측 권한은 계속 명시한다. [CLI](../../continuum/__main__.py) · [설정 재사용 가이드](../design/integrated-continuity-rehearsal.md#reuse-project-defaults) |
| LICENSE, Python 배포, 정식 Release | 계획 반영 | 소스 체크아웃에 `LICENSE`, `pyproject.toml` 및 Python 설치용 진입점이 없고, 기준점 검토 시 태그와 GitHub Release 목록도 비어 있다. 기존 `package` 경로는 오프라인 스킬 번들을 만든다. Runtime 배포, 설치·업그레이드 검증, 라이선스 선택은 제품화 과제다. [번들 구현](../../continuum/packaging.py) · [Release 목록](https://github.com/ByeonDoHyeon06/continuum/releases) · [M7 계획](../milestones/m7-release.md) |
| CI 실행 경로와 검증 사각지대 | 부분 해결 | 지적된 `experiments/live/**` PR과 `main` 푸시 경로는 PR #41에서 해결됐다. 기존 테스트와 M6.2 합성 재생도 실제 `main` 푸시에서 성공했다. `experiments/m0/**` 단독 PR은 테스트가 이 경로를 import해도 현재 검사를 발화시키지 않는다. README·문서 단독 변경에 대한 PR 검사, Codex 버전과 호스트의 지원 매트릭스, 설치·Release 점검도 없다. CI의 오프라인 검증 범위에는 실제 공급자 상호작용이 포함되지 않는다. [워크플로](../../.github/workflows/offline-verification.yml) · [M0 테스트](../../tests/test_live_quota_evidence.py) · [main CI](https://github.com/ByeonDoHyeon06/continuum/actions/runs/49761832694) |
| 문서 중복·오래된 상태·복잡한 구조 | 부분 해결 | PR #40에서 한·영 진입점과 실제 미리보기, 사용 가이드를 정리했다. 검토 기준점의 문서 인덱스는 12월 5일 상태로 시작하며, 기존 아키텍처 도식은 현재 실행 경로와 섞여 있다. 로드맵의 일부 중간 상태는 이후 성공 기록과 겹치고 기존 가상 버전 순서는 새로운 6단계와 달랐다. 이번 문서 변경에서 첫 진입점과 현재 상태, 역사적 설계를 구분했다. 세부 사용자·개발자·연구 문서 분리는 남았다. [PR #40](https://github.com/ByeonDoHyeon06/continuum/pull/40) · [문서 인덱스](../README.md) · [아키텍처](../design/architecture.md) |
| Codex 네이티브 중복과 제품 차별성 | 부분 해결 | 파일 편집, 모델 실행, 대화 이력과 정확한 Thread 재열기는 Codex에 위임한다. Continuum은 요청과 승인 범위 보존, 체크포인트·영수증 검증, 독점 실행권, 독립 완료 검사를 추가한다. Codex Goals도 목적과 완료 조건을 Thread에 유지한다. 목표 지속·복구와 예약 중 어떤 부분을 더 위임할 수 있는지는 같은 작업의 네이티브 비교를 통해 판단해야 한다. 품질·비용·신뢰성 우위는 미측정이다. [Codex App Server](https://learn.chatgpt.com/docs/app-server#threads-and-turns) · [Codex Goals](https://developers.openai.com/cookbook/examples/codex/using_goals_in_codex) · [버전 고정 비교 계획](../design/codex-integrated-validation-plan.md#version-pinned-native-comparison) |
| AI Agent Execution Reliability Layer 방향과 구현 일관성 | 부분 해결 | 요청과 실행 바인딩을 분리한 lifecycle, 체크포인트·Wake·Lease, 검증 기반 완료 처리가 방향을 뒷받침한다. 통합 경로는 현재 Codex 한 환경의 제한된 소스 체크아웃 프리뷰다. 범용 에이전트 지원과 자연 한도 이후 무인 실행에 대한 제품 주장은 검증되지 않았다. [제품 정의](../design/product.md#product-promise) · [lifecycle](../../continuum/lifecycle.py) · [현재 구조](../design/architecture.md#current-codex-preview) |

## Phase 1 결함 수정

| 기준점의 결함 | 수정 후 상태와 근거 |
| --- | --- |
| 독립 검증 파일이 쓰기 범위에 들어갈 수 있음 | **오프라인 해결.** 단일·복수 Turn에 같은 계약을 적용한다. 커밋된 `tests/` 전체, 작업자가 선언한 외부 지원 파일, 고정 명령을 승인에 묶는다. 관리 사본에서 파일 인벤토리와 모드·바이트를 검증하고 읽기 전용 범위를 구성한다. 변경, 누락 또는 계약 부재로 검증을 입증할 수 없으면 완료를 차단한다. 외부 지원 파일 식별은 미리보기 검토 책임이며 모델이 작성한 일반 테스트는 별도 작업 결과다. [검증 계약](../design/codex-native-workspace.md#independent-completion-verification) · [회귀 테스트](../../tests/test_native_workspace.py) |
| 성공한 앞선 관측이 예약 실패를 가림 | **오프라인 해결.** Phase 1 후보의 변경을 검토하고 마지막 예약 실패를 `advisory-timer-registration-failed`로 표시한다. 회귀 테스트는 먼저 힌트를 저장하고 예약 등록을 실패시킨 뒤, SQLite를 다시 열어 체크포인트 보존·다음 관측 없음·할당 소진·수동 복구 상태를 확인한다. [상태 집계](../../experiments/live/native_observation.py) · [회귀 테스트](../../tests/test_native_workspace.py) |
| `experiments/m0` 단독 변경의 PR 검사 누락 | **실행 경로 해결.** `experiments/**` 전체와 Core·테스트를 포함한다. 오프라인 패키징 검사가 실제로 읽는 `SKILL.md`, `docs/**`, `evidence/**`도 추가했다. 공급자 실환경 검증, 설치·Release 점검, 지원 환경 매트릭스는 별도 검증 범위다. [워크플로](../../.github/workflows/offline-verification.yml) · [패키징 입력](../../continuum/packaging.py) |

Codex 0.172.0을 인증 없이 네트워크 격리해 확인했다. 모델 편집 프로필에서 검증 파일과 외부 지원 파일 쓰기가 차단됐고, 별도 경로의 개발용 테스트 파일은 쓸 수 있었다. 읽기 전용 검증 프로필에서 고정 명령이 합성 후보 코드를 가져와 테스트를 통과했다. 별도 로컬 Thread 초기화에서도 기존 샌드박스 요약과 보호 프로필을 확인했다. 모델 Turn과 쿼터 조회는 각각 0회였다. Phase 1의 자연 제한과 실제 Canary 검증은 여전히 열려 있다.

## 재평가 기준점에서 새로 확인한 경계

- **예약 실패의 상태 표시.** `_finish_schedule`은 예약 등록 오류에서 Wake를 폐기하며 사유를 저장한다. `integrated_status`의 마지막 결과는 일반 감사 항목만 읽어서 앞선 힌트 관측이 마지막 결과처럼 보일 수 있다. 이 경우에도 폐기된 Wake는 모델 실행권을 만들지 않는다. 운영자가 예약 여부를 판단할 때는 다음 조회 시각과 작업 이력을 함께 확인해야 한다. [예약 처리](../../experiments/live/native_live_continuity.py) · [상태 집계](../../experiments/live/native_observation.py)
- **검증 명령의 읽기 전용 실행과 검증 코드의 독립성.** 단일 Turn에서는 선택한 테스트 파일을 작업의 쓰기 범위에 포함할 수 있고, 복수 Turn의 제외 규칙은 지정 테스트 파일 경로를 검사한다. 테스트 헬퍼까지 자동으로 고정한다는 보장은 없다. Phase 1 증거에는 편집 범위 밖의 검증 코드와 의존성, 필요할 때 별도의 고정된 검사를 사용해야 한다. [미리보기와 완료 검증](../../experiments/live/native_workspace.py) · [고정된 독립 검사 사례](../../evidence/live/native-workspace/first-integrated.md)
- **예약의 호스트·소스 종속성.** 실환경 예약은 같은 부팅에서 검증된 사용자 타이머이며, 콜백은 현재 소스 체크아웃을 작업 디렉터리로 삼는다. 예약 대기 중 체크아웃 교체나 절전·재부팅 이후의 안전한 복원은 입증되지 않았다. SQLite에 Wake가 남는 것과 운영체제가 예약을 다시 전달하는 것은 별도로 입증해야 한다. [콜백 코드](../../experiments/live/native_live_continuity.py) · [터미널 종료 증거](../../evidence/live/systemd/terminal-close.md)

## MVP 개발 전환

이 문서의 항목별 판정은 당시 기준점의 평가다. 변경된 우선순위는 구현, 통합 검증, 실사용 안정화 순서로 관리한다. 현재 개발 브랜치에는 설치 가능한 Runtime과 명령 진입점, 범위를 제한하는 TOML 프로필, 예약 읽기에서 독립 실행 Worker로 이어지는 비활성 연동이 포함된다. MVP 후보에는 SQLite·Wake·Lease·Shadow의 명시적인 Runtime 계약, 단축 관측 및 예약 승인 옵션, 완료 작업 공간 표시, 신규 wheel 설치와 이전 작업 상태 호환성 검증도 포함된다. 실제 자연 제한 이후 자동 재개와 정식 출시 조건은 별도 실환경 검증 및 승인 대상으로 남는다. [MVP 계획](../design/codex-first-mvp.md) · [현재 로드맵](../roadmap.md)

## 당시의 구조 및 우선순위

현재 구조는 Phase 1에 충분하다. SQLite는 작업 계약과 실행·읽기 권한의 원본이고 systemd는 Wake를 전달한다. Codex는 실행 및 Thread 이력을 소유한다. 소스 체크아웃에 종속된 Runtime과 시험 유틸리티의 결합은 사용자 배포의 장기 경계로는 부적합하다. 먼저 실제 재개와 네이티브 비교를 통해 유지할 책임을 확인해야 불필요한 내부 API의 고정이나 이전을 줄일 수 있다. [현재 구조](../design/architecture.md#current-codex-preview)

1. **Phase 1 · 핵심 가치 실증.** 실제 개발에서 자연 한도가 발생하면 정확한 체크포인트와 예약을 보존한다. 초기화 증거, 유효한 별도 동의, 동일 Thread에서 단 한 번의 후보 실행 및 독립 완료 검증이 모두 필요하다. 정식 무인 자동 재개 게이트는 별도로 유지한다. 검증을 차단하는 결함만 직접 수정한다.
2. **Phase 2 · 일상 사용 안정성.** 작업 중 강제 종료, 미확정 영수증, 활성 취소 이후 변경, 로그아웃·절전·재부팅 후 예약의 복원과 관측 진단을 검증한다. 지원할 호스트·Codex 버전과 작업 범위를 명시한다.
3. **Phase 3 · 네이티브 대비 가치.** 정확한 세션 재개, Goals 및 지원되는 자동 복구를 동일 작업·권한·검증 조건에서 비교한다. 운영자 개입, 중복·손실, 완료 품질, 시간 및 토큰을 측정하고 위임할 책임을 결정한다.
4. **Phase 4 · 제품화.** 보존하기로 한 Runtime 인터페이스를 정리하고 반복 설정, 온보딩, 문서 역할, CI 사각지대, 설치·업그레이드 검증 및 Release 정책을 다룬다. 라이선스는 프로젝트 소유자가 결정할 항목으로 남긴다.
5. **Phase 5–6 · 확장과 최적화.** 타 에이전트와 명시적 이관은 Codex 검증 이후로, 예측과 실행 최적화는 관찰된 병목과 비교 근거가 쌓인 이후로 둔다. 기존 M0–M7의 실환경 및 출시 기준은 유지한다. [로드맵](../roadmap.md) · [실환경 게이트](../design/live-validation-gates.md)

## 오프라인 재검증

기준점에서 네트워크가 분리된 환경으로 `python3 -m unittest discover -s tests -q`를 실행해 **502개**가 통과했다. `python3 -m experiments.m6.compare`로 고정 비교를 다시 실행했다. 1,440개 평가의 매니페스트와 개별 결과, 집계 수치가 보존된 자료와 일치했다. 고정 15% 정책은 반응형 대비 강제 중단을 줄였지만 제한 시간 기준 집계가 110,330초에서 133,820초로 **21.29%** 증가해 5% 기준을 넘었다. 완료 임박 사례에서도 손해가 확인된 기존 **NO-GO**를 유지한다. 이전 성공·실패 증거는 그대로 보존했다. [M6.2 고정 비교](../../evidence/m6/comparison.md)
