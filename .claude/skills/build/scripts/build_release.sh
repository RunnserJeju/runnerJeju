#!/usr/bin/env bash
#
# 앱 릴리즈 빌드를 한 번에: Android AAB(플레이콘솔 업로드용) + iOS 아카이브(Xcode Organizer).
# 끝나면 Finder에 AAB를 띄우고, 아카이브를 Xcode로 열어 Organizer에서 바로 확인/배포한다.
#
#   bash .claude/skills/build/scripts/build_release.sh            # 둘 다
#   bash .claude/skills/build/scripts/build_release.sh android    # AAB만
#   bash .claude/skills/build/scripts/build_release.sh ios        # 아카이브만
#   bash .claude/skills/build/scripts/build_release.sh --no-open  # 빌드만, 창 안 띄움
#   bash .claude/skills/build/scripts/build_release.sh --debug-key  # key.properties 없어도 AAB 빌드(업로드 불가)
#
# - AAB: 플레이콘솔은 릴리즈 키 서명만 받는다. android/key.properties가 없으면 debug 키로
#   서명돼 업로드가 거부되므로 기본은 중단한다. 파이프라인 확인용이면 --debug-key.
# - iOS: 아카이브만 만든다(ipa는 안 만든다 — 배포는 Organizer의 Distribute로 한다).
#   `flutter build ipa`는 export까지 시도하므로 쓰지 않고, Flutter 설정만 맞춘 뒤
#   (`flutter build ios --config-only`: Generated.xcconfig, 플러그인 패키지 최소 iOS 버전)
#   `xcodebuild archive`로 build/ios/archive/Runner.xcarchive를 만든다.
# - 아카이브를 `open`하면 Xcode가 Organizer에 등록해 보여준다.

set -uo pipefail

ROOT="$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
APP="$ROOT/frontend/app"
TARGET="all"
OPEN=1
DEBUG_KEY=0
for arg in "$@"; do
  case "$arg" in
    android|ios|all) TARGET="$arg" ;;
    --no-open) OPEN=0 ;;
    --debug-key) DEBUG_KEY=1 ;;
    *) echo "모르는 인자: $arg" >&2; exit 2 ;;
  esac
done

cd "$APP"
VERSION="$(grep -E '^version:' pubspec.yaml | awk '{print $2}')"
echo "== 버전 $VERSION"

AAB="$APP/build/app/outputs/bundle/release/app-release.aab"
ARCHIVE="$APP/build/ios/archive/Runner.xcarchive"
FAIL=0

if [ "$TARGET" != "ios" ]; then
  echo "== Android AAB"
  if [ ! -f "$APP/android/key.properties" ] && [ "$DEBUG_KEY" = 0 ]; then
    echo "!! android/key.properties가 없어 debug 키로 서명됩니다 — 플레이콘솔에 올릴 수 없어요." >&2
    echo "   릴리즈 키스토어를 둔 뒤 다시 하거나, 확인용이면 --debug-key로 강제하세요." >&2
    FAIL=1
  else
    rm -f "$AAB"
    if flutter build appbundle --release; then
      [ -f "$APP/android/key.properties" ] || echo "   (debug 키 서명 — 업로드 불가, 확인용)"
    else
      echo "!! AAB 빌드 실패" >&2; FAIL=1
    fi
  fi
fi

if [ "$TARGET" != "android" ]; then
  echo "== iOS 아카이브"
  rm -rf "$ARCHIVE"
  if ! flutter build ios --release --config-only; then
    echo "!! iOS 설정(flutter build ios --config-only) 실패" >&2; FAIL=1
  elif ! xcodebuild -workspace ios/Runner.xcworkspace -scheme Runner -configuration Release \
      -destination 'generic/platform=iOS' -archivePath "$ARCHIVE" \
      -allowProvisioningUpdates -quiet archive; then
    echo "!! iOS 아카이브 빌드 실패" >&2; FAIL=1
  elif [ ! -d "$ARCHIVE" ]; then
    echo "!! iOS 아카이브가 만들어지지 않음" >&2; FAIL=1
  fi
fi

echo "== 결과"
[ -f "$AAB" ] && echo "   AAB: $AAB ($(du -h "$AAB" | cut -f1))"
[ -d "$ARCHIVE" ] && echo "   아카이브: $ARCHIVE ($(du -sh "$ARCHIVE" | cut -f1))"

if [ "$OPEN" = 1 ]; then
  [ "$TARGET" != "ios" ] && [ -f "$AAB" ] && open -R "$AAB"
  [ "$TARGET" != "android" ] && [ -d "$ARCHIVE" ] && open "$ARCHIVE"
fi

exit $FAIL
