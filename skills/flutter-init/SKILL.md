---
name: flutter-init
description: "Scaffolds a Flutter project for a chosen domain (Todo, Habit, Note, Expense, or custom) with Clean Architecture, Riverpod 3.0, Freezed, Drift, and a selectable stack preset, then drives flutter analyze to zero errors. Use when the user wants a new Flutter app, a Riverpod 3.0 starter, or a Clean Architecture mobile project generated and verified."
version: "1.0.0"
license: MIT
---

# Flutter Init

도메인 기반 Flutter 프로젝트를 Clean Architecture로 자동 생성하고 `flutter analyze` 에러 0건까지 검증한다. 대화형으로 입력을 받은 뒤 생성·검증·안내 순서로 진행한다.

## When to Use

- 새 Flutter 프로젝트를 시작할 때 (Todo / Habit / Note / Expense / Custom).
- Riverpod 3.0 + Freezed + Drift 조합의 Clean Architecture 보일러플레이트가 필요할 때.
- 스택 프리셋(Essential / Minimal / Full Stack / Custom)을 골라 패키지를 정하고 싶을 때.
- 생성한 프로젝트가 정적 분석을 통과하는지까지 확인해야 할 때.

## Workflow

**대화형 스킬** — 아래 순서대로 진행한다.

1. **Step 1: 사용자 입력 수집** — 다음을 질문한다.

   **1) 도메인 선택 (A-E)**
   | 도메인 | 필드 | 핵심 기능 |
   |--------|------|-----------|
   | A) Todo | title, description, isCompleted, createdAt, completedAt | CRUD, 필터(전체/진행중/완료), 토글 |
   | B) Habit | name, description, frequency, streak, lastCompletedAt, goal, isActive | CRUD, 연속기록, 달성률 |
   | C) Note | title, content, tags, isPinned, createdAt, updatedAt | CRUD, 태그필터, 고정, 검색 |
   | D) Expense | amount, category, description, date, paymentMethod | CRUD, 카테고리 집계, 월별 통계 |
   | E) Custom | 사용자 정의 (엔티티명, 필드명:타입) | 기본 CRUD |

   - 지원 타입(Custom): String, int, double, bool, DateTime (createdAt/updatedAt 자동추가)

   **2) 프로젝트 정보**
   - 폴더명 (기본: `[도메인]_app`)
   - 패키지명 (기본: 폴더명과 동일, pubspec.yaml name 및 import에 사용)
   - 조직명 (기본: `com.example`)

   **3) 스택 프리셋 (A-D)**
   | 프리셋 | GoRouter | SharedPref | FPDart | Google Fonts | FluentUI Icons | Responsive | Auth |
   |--------|----------|------------|--------|-------------|----------------|------------|------|
   | A) Essential (권장) | O | O | O | O | O | X | X |
   | B) Minimal | X | O | X | X | O | X | X |
   | C) Full Stack | O | O | O | O | O | O | O |
   | D) Custom | 개별 선택 | | | | | | |

2. **Step 2: 프로젝트 생성**
   1. `flutter create --platforms android,ios --android-language kotlin --org [조직명] [폴더명]`
   2. pubspec.yaml 업데이트 후 `flutter pub get`
   3. Clean Architecture 폴더 구조 생성 (core, data, domain, presentation)
   4. 도메인별 보일러플레이트: Entity(Freezed), Drift DB, Repository, Providers(Riverpod 3.0), Screens(List/Detail/Form)
   5. Android 설정: `build.gradle.kts`에 core library desugaring 추가
   6. `dart run build_runner build --delete-conflicting-outputs`

3. **Step 3: 검증 (CRITICAL — 필수)**: `flutter analyze`를 실행하고 모든 error를 수정할 때까지 반복한다. 주요 점검:
   - **Freezed 3.0**: `sealed class` 사용 (NOT `class ... with _$`)
   - **Riverpod 3.0**: `Notifier`/`NotifierProvider` 사용 (NOT StateNotifier)
   - **import**: 모든 경로를 `package:` 형식으로
   - **CardTheme** → `CardThemeData` (deprecated)
   - FluentUI 아이콘명 존재 확인, null safety, switch expression
   - 목표: `flutter analyze` 결과 error 0건 (info만 허용)

4. **Step 4: 완료 안내**
   - 프로젝트 정보 요약 (폴더명, 패키지명, 도메인, 스택, 생성 파일 수)
   - 실행: `cd [폴더명] && flutter run`
   - 도메인별 다음 단계 제안

## Output / Deliverables

- `[폴더명]/` Flutter 프로젝트: android/ios 플랫폼, kotlin, 지정 조직명.
- Clean Architecture 구조: `core/`, `data/`, `domain/`, `presentation/`.
- 도메인별 파일: Freezed Entity, Drift DB, Repository, Riverpod 3.0 Providers, List/Detail/Form 스크린.
- 선택한 프리셋의 패키지가 반영된 `pubspec.yaml`과 build_runner 생성물.
- `flutter analyze` error 0건 결과 요약과 실행 명령.
- Core Principles: Repository 패턴으로 data/domain 분리, Riverpod 3.x DI, Freezed 불변 모델, Easy Localization i18n, FluentUI Icons, 영어/한국어 다국어.
- 상세 가이드: [references/setup-guide.md](references/setup-guide.md) — 도메인별 CRUD, 선택 옵션 등.

## Constraints & Error Handling

- 검증 단계를 생략하고 완료를 선언하지 않는다. analyze error가 남아 있으면 완료가 아니다.
- 버전 API 차이로 생긴 error는 해당 버전 문법으로 고친다(Freezed 3.0 sealed class, Riverpod 3.0 Notifier). 구버전 문법으로 되돌리지 않는다.
- `build_runner` 충돌은 `--delete-conflicting-outputs`로 해결한다.
- Custom 도메인에서 지원하지 않는 타입이 오면 지원 타입 목록을 보여주고 다시 받는다.
- 생성 후 사용자가 기존 파일을 덮어쓸 수 있는 위치를 지정하면, 먼저 알리고 확인을 받는다.
