<div align="center">

<img src="assets/readme/continuum-mark.svg" width="72" height="72" alt="" />

# Continuum

**한도가 돌아오면, 하던 일부터.**

Continuum은 긴 에이전트 작업을 한도에 닿기 전에 저장하고, 사용량이 회복되면 같은 세션에서 이어갑니다. 원할 때는 검증 가능한 상태를 다른 에이전트에 넘길 수 있습니다.

[한국어](README.md) · [English](README.en.md)<br />
[사용 흐름](#사용-흐름) · [같은 세션 재개](#같은-세션-재개) · [다른 도구로 인계](#다른-도구로-인계) · [문서](#문서)

</div>

<p align="center">
  <picture>
    <source media="(max-width: 640px)" srcset="assets/readme/task-trace-mobile.svg" />
    <img src="assets/readme/task-trace.svg" width="100%" alt="활성 세션과 재개된 세션이 체크포인트를 중심으로 이어지는 모습" />
  </picture>
</p>

## 사용 흐름

> 진행 중인 리팩터링을 마무리해. 테스트까지 통과해야 완료야. 한도에 가까워지면 안전한 지점에서 멈췄다가 이어서 진행해.

Continuum은 요청과 완료 기준을 고정해 둡니다. 이후에는 **실행 → 체크포인트 저장 → 대기 → 재개 → 검증** 순서로 같은 작업을 관리합니다. 작업을 취소하거나 진행에 새 승인이 필요하면 멈춥니다.

## 같은 세션 재개

![체크포인트를 저장한 Codex 세션 S-014가 한도 회복 후 같은 ID로 재개됩니다.](assets/readme/session-replay.svg)

Codex 작업이 한도에 가까워지면 안전한 지점에서 멈추고 진행 상태를 저장합니다. 한도가 회복되면 작업이 아직 유효한지 확인한 뒤 정확히 같은 세션을 엽니다. 자동 재개가 안 되는 환경에서는 체크포인트를 보고 수동으로 이어갈 수 있습니다.

## 다른 도구로 인계

![Codex → 완료 기준과 작업 상태를 담은 체크포인트 → 새 Claude Code 세션.](assets/readme/task-transfer.svg)

Codex에서 하던 일을 Claude Code로 넘기면, Claude는 새 세션에서 목표, 변경 사항, 테스트 결과, 다음 할 일을 받습니다. 실제 작업 상태를 확인하고 남은 부분부터 진행합니다. **대상 도구는 사용자가 선택하고, 실행 권한은 새로 부여합니다.** 한도에 걸렸다고 계정이나 모델이 자동으로 바뀌지는 않습니다.

## 문서

[호환성](docs/design/compatibility.md) · [작업 인계](docs/design/task-portability.md) · [아키텍처](docs/design/architecture.md) · [평가 기준](docs/design/evaluation.md) · [전체 문서](docs/README.md)

<sub>로드맵 완료를 가정한 출시용 문안입니다. 그림은 제품 흐름을 설명하는 예시이며 실행 화면이나 측정 결과가 아닙니다. 현재 구현 및 검증 범위는 [로드맵](docs/roadmap.md)과 [호환성 정책](docs/design/compatibility.md)을 참고하세요.</sub>
