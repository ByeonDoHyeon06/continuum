<div align="center">

<img src="assets/readme/continuum-mark.svg" width="64" height="64" alt="" />

# Continuum

사용량 한도에 닿기 전에 에이전트의 작업 상태를 저장합니다.<br />한도가 회복되면 같은 세션에서 이어가고, 필요하면 다른 에이전트에 맡길 수 있습니다.

[한국어](README.md) · [English](README.en.md)<br />
[사용 흐름](#사용-흐름) · [같은 세션 재개](#같은-세션-재개) · [다른 도구로 인계](#다른-도구로-인계) · [문서](#문서)

</div>

<p align="center">
  <picture>
    <source media="(max-width: 640px)" srcset="assets/readme/task-trace-mobile.svg" />
    <img src="assets/readme/task-trace.svg" width="100%" alt="작업 실행, 체크포인트 저장, 같은 작업 재개를 하나의 흐름으로 표현한 그림." />
  </picture>
</p>

## 사용 흐름

> 이 리팩터링 마무리해줘. 테스트까지 통과해야 완료야. 한도가 가까우면 안전한 지점에서 멈췄다가 이어서 해줘.

1. **실행.** 처음 맡긴 작업과 완료 기준을 기록합니다.
2. **체크포인트.** 한도가 가까워지면 진행 중인 단계를 안전하게 마무리하고, 변경 사항과 테스트 결과, 다음 할 일을 남깁니다.
3. **재개.** 한도가 회복되면 중단한 곳부터 이어서 작업하고, 처음 정한 기준으로 완료 여부를 확인합니다.

## 같은 세션 재개

다시 처음부터 설명할 필요가 없습니다. 자동 재개가 가능한 환경에서는 Continuum이 작업 상태와 사용량을 다시 확인한 뒤, 처음 일을 맡겼던 세션을 엽니다.

![Codex 세션 S-014가 체크포인트를 저장하고 한도 회복을 기다린 뒤 같은 세션에서 재개되는 예시.](assets/readme/session-replay.svg)

자동 재개를 지원하지 않는 환경이라면 체크포인트를 보고 직접 이어갈 수 있습니다. 작업을 취소했거나 새 승인이 필요하면 자동으로 계속하지 않습니다.

## 다른 도구로 인계

Codex에서 Claude Code로 작업을 넘길 때는 **같은 목표로 새 세션**을 엽니다. 새 에이전트는 변경 사항과 테스트 결과를 확인한 뒤 남은 일부터 시작합니다.

![Codex가 목표, 변경 사항, 테스트 결과, 다음 할 일을 담은 체크포인트를 새 Claude Code 세션에 넘기는 예시.](assets/readme/task-transfer.svg)

인계할 도구와 권한은 사용자가 정합니다. 한도에 닿았다는 이유로 모델이나 계정이 자동으로 바뀌지 않습니다.

## 문서

- [로드맵](docs/roadmap.md) · [호환성](docs/design/compatibility.md): 개발 현황과 환경별 검증 범위
- [아키텍처](docs/design/architecture.md) · [작업 인계](docs/design/task-portability.md): 세션과 체크포인트가 이어지는 방식
- [평가 기준](docs/design/evaluation.md) · [문서 목차](docs/README.md): 검증 계획과 상세 문서

<sub>[로드맵](docs/roadmap.md) 완료 후의 사용 경험을 보여주는 출시 미리보기입니다. 도해와 세션 로그는 설명용 예시이며 실제 실행 기록은 아닙니다.</sub>
