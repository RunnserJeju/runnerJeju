import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../../models/geo_point.dart';
import '../../models/run_record.dart';
import '../../models/running_course.dart';
import '../../models/user_log.dart';
import '../../services/location_service.dart';
import '../../services/run_live_widget.dart';
import '../../services/run_tracker.dart';
import '../../services/service_locator.dart';
import '../../services/user_log_service.dart';
import '../../test/simulation_launcher.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../utils/transient_messenger.dart';
import '../../widgets/metric_tile.dart';
import '../../widgets/run_map_view.dart';
import 'run_result_screen.dart';

/// 러닝 화면: 지도에 실시간 경로를 그리고 거리/시간/페이스를 보여준다.
///
/// [course]를 주면 코스를 따라 달리는 러닝이 되고, 코스 경로가 함께 그려진다.
///
/// [continuation]을 주면 그 기록에 이어 달린다. 지표는 원래 기록을 더한 누적값이고,
/// 원래 경로는 지도에 흐리게 깔린다. 저장은 이번 구간만 올려 서버가 합친다.
class RunScreen extends StatefulWidget {
  const RunScreen({
    super.key,
    this.course,
    this.initialCenter,
    this.continuation,
  });

  final RunningCourse? course;

  /// 이어 달릴 원래 기록(경로 포함).
  final RunRecord? continuation;

  /// 지도를 처음 놓을 자리. 러닝을 시작한 화면이 방금 잡은 현위치를 넘겨 준다.
  /// 있으면 지도가 곧바로 그 자리에서 열리고, 없으면 여기서 직접 조회할 때까지
  /// 지도 자리에 로딩이 보인다([_resolveInitialCenter]).
  final GeoPoint? initialCenter;

  @override
  State<RunScreen> createState() => _RunScreenState();
}

class _RunScreenState extends State<RunScreen> {
  RunTracker get _tracker => Services.instance.runTracker;
  RunLiveWidget get _liveWidget => Services.instance.runLiveWidget;

  final TransientMessenger _messenger = TransientMessenger();

  /// 안내를 이미 띄운 끊김 사유. 같은 사유로 두 번 알리지 않으려고 들고 있는다.
  LocationInterruption? _notifiedInterruption;

  GeoPoint? _initialCenter;

  /// 카메라가 현위치를 따라가는지. 러닝을 시작하면 켜지고, 사용자가 지도를
  /// 밀면 꺼진다. 꺼진 동안 "내 위치로" 버튼이 뜨고, 누르면 다시 켜진다.
  bool _isFollowing = true;

  /// 이어달리기를 시작하기 전에 보여줄 원래 기록의 코스 진행도. 시작하면 tracker가 잇는다.
  late final double? _baseProgress = switch ((
    widget.course,
    widget.continuation,
  )) {
    (final course?, final base?) => RunTracker.progressFor(
      course,
      base.path,
      base.distanceMeters,
    ),
    _ => null,
  };

  /// 시작 전에는 원래 기록 값, 시작한 뒤에는 누적값(tracker가 원래 기록을 더한다).
  bool get _showsBaseOnly =>
      widget.continuation != null && _tracker.status == RunStatus.idle;

  double get _displayDistance => _showsBaseOnly
      ? widget.continuation!.distanceMeters
      : _tracker.totalDistanceMeters;

  Duration get _displayElapsed =>
      _showsBaseOnly ? widget.continuation!.duration : _tracker.totalElapsed;

  @override
  void initState() {
    super.initState();
    // 떠 있는 동안 러닝 탭의 지도를 내린다 — 지도 엔진이 둘 뜨지 않게.
    Services.instance.runFlow.enter();
    _tracker.addListener(_onTrackerChanged);
    Services.instance.heading.start();
    _initialCenter = widget.initialCenter;
    if (_initialCenter == null) _resolveInitialCenter();
  }

  @override
  void dispose() {
    _tracker.removeListener(_onTrackerChanged);
    Services.instance.heading.stop();
    Services.instance.currentLocation.removeListener(_onFirstLocation);
    // 화면을 벗어나면 잠금화면 위젯도 걷어낸다 — 유령 위젯이 남지 않게.
    // (정상 종료는 _finish에서 이미 걷지만, 여기서 한 번 더 안전망을 둔다.)
    unawaited(_liveWidget.stop());
    Services.instance.runFlow.leave();
    super.dispose();
  }

  /// tracker의 현재 값으로 위젯에 보낼 한 컷을 만든다.
  RunWidgetData _snapshot() => RunWidgetData(
    distanceMeters: _tracker.totalDistanceMeters,
    elapsed: _tracker.totalElapsed,
    // 잠금화면은 칸이 하나라 화면의 주 지표(최근 1km)를 따른다.
    paceSecondsPerKm:
        _tracker.recentPaceSecondsPerKm ?? _tracker.paceSecondsPerKm,
    paused: _tracker.status == RunStatus.paused,
  );

  void _onTrackerChanged() {
    if (!mounted) return;

    // 같은 끊김으로 매 갱신마다 안내가 뜨지 않게, 사유가 바뀔 때만 알린다.
    // (화면에 남는 표시는 _ControlPanel이 따로 그린다 — 안내는 사라지지만
    // 왜 멈췄는지는 계속 보여야 한다.)
    final interruption = _tracker.interruption;
    if (interruption != _notifiedInterruption) {
      _notifiedInterruption = interruption;
      if (interruption != null) _messenger.show(context, interruption.message);
    }

    // 잠금화면 위젯도 같은 값으로 갱신한다(throttle은 위젯 계층이 담당).
    if (_tracker.isActive) unawaited(_liveWidget.update(_snapshot()));

    setState(() {});
  }

  /// 지도를 놓을 자리를 전역 현위치에서 가져온다. 넘겨받은
  /// [RunScreen.initialCenter]가 없을 때만 — 즉 지도 화면에서도 위치를 못
  /// 잡았던 경우에만 — 돈다.
  ///
  /// 코스 러닝도 예외가 아니다. 코스 한가운데를 보여주고 시작하면 정작 사용자가
  /// 서 있는 곳이 화면 밖일 수 있다.
  ///
  /// 아직 한 점도 없으면 첫 점을 기다린다. 러닝이 시작되면 러닝 스트림이 받은
  /// 점도 전역 현위치로 흘러오므로([RunTracker]), 여기서 따로 조회하지 않는다.
  void _resolveInitialCenter() {
    final currentLocation = Services.instance.currentLocation;
    final latest = currentLocation.latest;
    if (latest != null) {
      _initialCenter = latest;
      return;
    }

    currentLocation.addListener(_onFirstLocation);
    // 권한이 없으면 여기서도 못 잡는다. 코스 러닝은 코스 중심으로, 자유
    // 러닝은 로딩인 채로 남고, 권한 안내는 시작 버튼이 띄운다.
    unawaited(currentLocation.ensureStarted());
  }

  void _onFirstLocation() {
    final currentLocation = Services.instance.currentLocation;
    final latest = currentLocation.latest;
    if (latest == null) return;

    currentLocation.removeListener(_onFirstLocation);
    if (mounted) setState(() => _initialCenter = latest);
  }

  /// [source]를 주면 실제 GPS 대신 그 위치원으로 달린다(디버그 빌드의 시뮬레이션).
  Future<void> _start({LocationService? source}) async {
    await _askNotificationPermission();
    if (!mounted) return;
    final availability = await _tracker.start(
      course: widget.course,
      source: source,
      continuation: widget.continuation,
    );
    if (availability.isReady) {
      if (mounted) setState(() => _isFollowing = true);
      // 잠금화면 위젯을 띄운다(Android 상시 알림 / iOS Live Activity).
      unawaited(_liveWidget.start(_snapshot()));
      final courseId = widget.course?.id;
      writeLog(LogName.runStart, detail: {LogKeys.courseId: ?courseId});
      Services.instance.userLog.markRunStarted();
    }
    if (availability.isReady || !mounted) return;

    _showPermissionSheet(availability);
  }

  static const _dialogButtonText = TextStyle(
    fontSize: 14,
    fontWeight: FontWeight.w700,
  );
  static const _dialogButtonPadding = EdgeInsets.symmetric(horizontal: 8);

  /// Android에서 알림이 꺼져 있으면 잠금화면 러닝 표시가 안 보인다. 시작 전에 이유를
  /// 알리고 한 번만 더 묻는다 — 답과 상관없이 러닝은 시작한다.
  Future<void> _askNotificationPermission() async {
    final push = Services.instance.push;
    if (!await push.takeRunPermissionAsk() || !mounted) return;
    final allow = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('알림 권한'),
        content: const Text('잠금화면에 러닝 상태를 보여드리기 위해 알림 권한이 필요해요.'),
        actions: [
          // 코스 화면의 확인 창(running_screen)과 같은 모양: 왼쪽 거절, 오른쪽 확인.
          Row(
            children: [
              Expanded(
                child: OutlinedButton(
                  onPressed: () => Navigator.of(dialogContext).pop(false),
                  style: OutlinedButton.styleFrom(
                    textStyle: _dialogButtonText,
                    padding: _dialogButtonPadding,
                  ),
                  child: const Text('나중에', maxLines: 1),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: FilledButton(
                  onPressed: () => Navigator.of(dialogContext).pop(true),
                  style: FilledButton.styleFrom(
                    textStyle: _dialogButtonText,
                    padding: _dialogButtonPadding,
                  ),
                  child: const Text('허용', maxLines: 1),
                ),
              ),
            ],
          ),
        ],
      ),
    );
    if (allow == true) await push.requestPermissionAgain();
  }

  void _showPermissionSheet(LocationAvailability availability) {
    showModalBottomSheet<void>(
      context: context,
      builder: (sheetContext) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Icon(Icons.location_off_rounded, size: 32),
              const SizedBox(height: 12),
              Text(
                availability.message,
                style: Theme.of(sheetContext).textTheme.titleMedium,
              ),
              const SizedBox(height: 6),
              const Text('러닝 경로를 기록하려면 위치 권한이 필요해요.'),
              const SizedBox(height: 20),
              FilledButton(
                onPressed: () {
                  Navigator.of(sheetContext).pop();
                  if (availability == LocationAvailability.serviceDisabled) {
                    Services.instance.location.openLocationSettings();
                  } else {
                    Services.instance.location.openAppSettings();
                  }
                },
                child: const Text('설정 열기'),
              ),
            ],
          ),
        ),
      ),
    );
  }

  /// 일시정지·재개 버튼. 버튼을 누른 것만 남긴다 — 위치가 끊겨 저절로 멈춘 것은
  /// tracker 안에서 일어나 여기를 지나지 않는다.
  void _pause() {
    if (_tracker.status != RunStatus.running) return;
    _tracker.pause();
    writeLog(LogName.runPause, detail: _runLogDetail());
  }

  void _resume() {
    if (_tracker.status != RunStatus.paused) return;
    _tracker.resume();
    writeLog(LogName.runResume, detail: _runLogDetail());
  }

  /// 이번 러닝(이어달리기면 이번 구간)이 어디까지 왔는지. run_finish와 같은 값이다.
  Map<String, dynamic> _runLogDetail() => {
    LogKeys.courseId: ?widget.course?.id,
    LogKeys.distanceM: _tracker.distanceMeters.round(),
    LogKeys.elapsedSec: _tracker.elapsed.inSeconds,
  };

  /// 러닝을 끝내고 결과 화면으로 넘어간다.
  ///
  /// 되묻지 않는다. 종료 버튼은 일시정지 상태에서만 나오므로 여기까지 오려면
  /// 이미 한 번 멈추기로 마음먹고 버튼을 두 번 누른 뒤다. 거기서 한 번 더
  /// 물으면 확인 절차가 아니라 달리고 온 사람 앞을 막는 문이 된다.
  /// 종료 버튼이 한 프레임에 두 번 눌리면 같은 기록이 두 번 올라간다. 한 번만.
  bool _finishing = false;

  Future<void> _finish() async {
    if (_finishing) return;
    _finishing = true;
    _tracker.finish();
    // 러닝이 끝났으니 잠금화면 위젯을 걷는다.
    unawaited(_liveWidget.stop());
    writeLog(LogName.runFinish, detail: _runLogDetail());
    Services.instance.userLog.markRunEnded();
    final record = _tracker.buildRecord();
    if (record == null) {
      _finishing = false;
      return;
    }

    // 시작하자마자 끝낸 러닝은 기록이 아니다. 저장도 검증도 없이 그냥 닫는다.
    // 이어달리기도 같다 — 원래 기록은 건드리지 않은 채 남는다.
    if (record.isTooShort) {
      unawaited(Services.instance.runJournal.discard());
      _tracker.reset();
      if (!mounted) return;
      Navigator.of(context).pop();
      return;
    }

    // 화면이 뜨기 전에 업로드를 시작한다. 결과 화면은 진행 상황을 구독만 한다.
    unawaited(Services.instance.runSubmission.submit(record));
    // 결과 화면으로 넘어가며 지도가 내려가는 순간이 가장 위험하다(#102). 그 전에
    // 종료 줄이 디스크에 있어야 죽어도 '종료된 러닝'으로 복구된다.
    await Services.instance.runJournal.flush();
    if (!mounted) return;

    // 이어달리기면 올리는 것은 이번 구간이지만, 결과 화면은 합친 기록을 보여준다.
    final base = widget.continuation;
    final shown = base == null ? record : RunRecord.continued(base, record);
    await Navigator.of(context).pushReplacement(
      MaterialPageRoute(
        settings: const RouteSettings(name: 'run_result'),
        builder: (_) => RunResultScreen(record: shown),
      ),
    );
  }

  void _onUserMovedCamera() {
    if (!_isFollowing || !mounted) return;
    setState(() => _isFollowing = false);
  }

  void _followAgain() {
    if (_isFollowing) return;
    setState(() => _isFollowing = true);
  }

  /// 러닝 중에는 뒤로가기로 화면을 벗어나지 못하게 막는다.
  ///
  /// 뒤로가기는 연달아 눌리기 쉬워서, 안내를 그냥 띄우면 같은 문장이 누른
  /// 횟수만큼 줄을 선다([TransientMessenger] 참고).
  void _handlePop(bool didPop) {
    if (didPop) return;

    _messenger.show(context, '러닝 중이에요. 종료하려면 정지 버튼을 눌러주세요.');
  }

  @override
  Widget build(BuildContext context) {
    final tracker = _tracker;
    final isActive = tracker.isActive;

    return PopScope(
      canPop: !isActive,
      onPopInvokedWithResult: (didPop, _) => _handlePop(didPop),
      child: Scaffold(
        backgroundColor: AppColors.ink,
        body: Stack(
          children: [
            Positioned.fill(
              child: RunMapView(
                coursePath: widget.course?.path ?? const [],
                parkings: widget.course?.parkings ?? const [],
                restrooms: widget.course?.restrooms ?? const [],
                partners: widget.course?.partners ?? const [],
                runPath: tracker.path,
                basePath: widget.continuation?.path ?? const [],
                currentPosition: tracker.currentPosition,
                initialCenter: _initialCenter,
                isRunning: tracker.status == RunStatus.running,
                followCurrentPosition: _isFollowing,
                onUserMovedCamera: _onUserMovedCamera,
                // 넘겨받은 좌표도 없고 직접 조회도 아직이면 지도를 띄울 자리를
                // 모른다. 그동안 지도 자리에 로딩이 보인다.
                isAwaitingLocation: _initialCenter == null,
                showCourseDirection: isActive,
                heading: Services.instance.heading.heading,
              ),
            ),
            if (isActive && !_isFollowing)
              Center(child: _FollowButton(onPressed: _followAgain)),
            SafeArea(
              child: Column(
                children: [
                  _TopBar(
                    course: widget.course,
                    progress: tracker.courseProgress ?? _baseProgress,
                    onClose: isActive
                        ? null
                        : () => Navigator.of(context).pop(),
                  ),
                  const Spacer(),
                  _ControlPanel(
                    tracker: tracker,
                    distanceMeters: _displayDistance,
                    elapsed: _displayElapsed,
                    isContinuation: widget.continuation != null,
                    coursePath: widget.course?.path ?? const [],
                    onStart: _start,
                    onStartSimulation: (source) => _start(source: source),
                    onPause: _pause,
                    onResume: _resume,
                    onFinish: _finish,
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// 카메라가 현위치를 놓쳤을 때 화면 한가운데 뜨는 "내 위치로". 누르면 사라진다.
class _FollowButton extends StatelessWidget {
  const _FollowButton({required this.onPressed});

  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.black.withValues(alpha: 0.6),
      borderRadius: BorderRadius.circular(999),
      child: InkWell(
        onTap: onPressed,
        borderRadius: BorderRadius.circular(999),
        child: const Padding(
          padding: EdgeInsets.symmetric(horizontal: 18, vertical: 12),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.my_location_rounded, color: Colors.white, size: 20),
              SizedBox(width: 8),
              Text(
                '내 위치로',
                style: TextStyle(
                  color: Colors.white,
                  fontWeight: FontWeight.w700,
                  fontSize: 15,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _TopBar extends StatelessWidget {
  const _TopBar({required this.course, required this.progress, this.onClose});

  final RunningCourse? course;
  final double? progress;
  final VoidCallback? onClose;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(16),
        ),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    course?.name ?? '자유 러닝',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontWeight: FontWeight.w800,
                      fontSize: 15,
                    ),
                  ),
                  if (progress != null) ...[
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        Expanded(
                          child: ClipRRect(
                            borderRadius: BorderRadius.circular(999),
                            child: LinearProgressIndicator(
                              value: progress,
                              minHeight: 6,
                              backgroundColor: AppColors.surfaceMuted,
                              valueColor: const AlwaysStoppedAnimation(
                                AppColors.ink,
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(width: 8),
                        // 커버리지 숫자. 바만으로는 얼마나 달렸는지 읽기 어렵다.
                        Text(
                          '코스 ${(progress! * 100).round()}%',
                          style: const TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ],
                    ),
                  ],
                ],
              ),
            ),
            if (onClose != null)
              IconButton(
                onPressed: onClose,
                icon: const Icon(Icons.close_rounded),
              ),
          ],
        ),
      ),
    );
  }
}

/// 하단 지표 + 시작/일시정지/종료 컨트롤.
class _ControlPanel extends StatelessWidget {
  const _ControlPanel({
    required this.tracker,
    required this.distanceMeters,
    required this.elapsed,
    required this.isContinuation,
    required this.coursePath,
    required this.onStart,
    required this.onStartSimulation,
    required this.onPause,
    required this.onResume,
    required this.onFinish,
  });

  final RunTracker tracker;

  /// 보여줄 거리·시간. 이어달리기면 원래 기록을 더한 누적값이다.
  final double distanceMeters;
  final Duration elapsed;
  final bool isContinuation;

  final List<GeoPoint> coursePath;
  final VoidCallback onStart;
  final void Function(LocationService source) onStartSimulation;
  final VoidCallback onPause;
  final VoidCallback onResume;
  final VoidCallback onFinish;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.all(12),
      padding: const EdgeInsets.fromLTRB(24, 24, 24, 20),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(28),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          // 위치가 끊겨 멈춘 것은 사용자가 누른 일시정지와 화면이 같아서,
          // 사유를 적어 두지 않으면 왜 멈췄는지 알 길이 없다.
          if (tracker.interruption case final interruption?) ...[
            _InterruptionNotice(interruption: interruption),
            const SizedBox(height: 16),
          ] else if (tracker.isAwaitingFix) ...[
            const _AwaitingFixNotice(),
            const SizedBox(height: 16),
          ],
          Center(
            child: MetricTile(
              label: isContinuation ? '누적 거리 (KM)' : '거리 (KM)',
              value: Formatters.distanceKm(distanceMeters),
              emphasized: true,
              alignment: CrossAxisAlignment.center,
            ),
          ),
          const SizedBox(height: 20),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceEvenly,
            children: [
              MetricTile(
                label: isContinuation ? '누적 시간' : '시간',
                value: Formatters.duration(elapsed),
                alignment: CrossAxisAlignment.center,
              ),
              // 주 지표는 최근 1km. 1km 전에는 지금까지 전체가 창이라 평균과
              // 같은 값이므로 라벨에서 "최근 1km"를 뗀다. 이어달리기면 창은 이번
              // 구간 안에서만 잡히고, 평균은 원래 기록까지 합친 값이다.
              MetricTile(
                label: tracker.distanceMeters >= 1000 ? '최근 1km 페이스' : '페이스',
                value: Formatters.pace(tracker.recentPaceSecondsPerKm),
                caption: '평균 ${Formatters.pace(tracker.paceSecondsPerKm)}',
                alignment: CrossAxisAlignment.center,
              ),
            ],
          ),
          const SizedBox(height: 24),
          _Controls(
            tracker: tracker,
            isContinuation: isContinuation,
            coursePath: coursePath,
            onStart: onStart,
            onStartSimulation: onStartSimulation,
            onPause: onPause,
            onResume: onResume,
            onFinish: onFinish,
          ),
        ],
      ),
    );
  }
}

class _Controls extends StatelessWidget {
  const _Controls({
    required this.tracker,
    required this.isContinuation,
    required this.coursePath,
    required this.onStart,
    required this.onStartSimulation,
    required this.onPause,
    required this.onResume,
    required this.onFinish,
  });

  final RunTracker tracker;
  final bool isContinuation;
  final List<GeoPoint> coursePath;
  final VoidCallback onStart;
  final void Function(LocationService source) onStartSimulation;
  final VoidCallback onPause;
  final VoidCallback onResume;
  final VoidCallback onFinish;

  @override
  Widget build(BuildContext context) {
    return switch (tracker.status) {
      // 시뮬레이션은 debug 빌드에서만 쓴다. 가짜 위치로 완주 스탬프를 딸 수
      // 있어서, 릴리스에는 버튼도 코드도 들어가지 않아야 한다.
      RunStatus.idle || RunStatus.finished => Row(
        children: [
          Expanded(
            child: FilledButton(
              onPressed: onStart,
              child: Text(isContinuation ? '이어 달리기 시작' : '러닝 시작'),
            ),
          ),
          if (kDebugMode) ...[
            const SizedBox(width: 12),
            SimulationStartButton(
              coursePath: coursePath,
              onStart: onStartSimulation,
            ),
          ],
        ],
      ),
      // 종료는 항상 일시정지를 거친다 — 완주했든 아니든 사용자가 일시정지를
      // 누른 뒤 종료 버튼으로 끝낸다(아래 RunStatus.paused 참고).
      RunStatus.running => Row(
        children: [
          Expanded(
            child: OutlinedButton.icon(
              onPressed: onPause,
              icon: const Icon(Icons.pause_rounded),
              label: const Text('일시정지'),
            ),
          ),
        ],
      ),
      RunStatus.paused => Row(
        children: [
          Expanded(
            child: OutlinedButton.icon(
              onPressed: onResume,
              icon: const Icon(Icons.play_arrow_rounded),
              label: const Text('이어서'),
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: FilledButton.icon(
              onPressed: onFinish,
              style: FilledButton.styleFrom(backgroundColor: AppColors.danger),
              icon: const Icon(Icons.stop_rounded),
              label: const Text('종료'),
            ),
          ),
        ],
      ),
    };
  }
}

/// 시작은 눌렀는데 아직 쓸 만한 위치가 없을 때. 이 동안 시간은 흐르지 않는다.
class _AwaitingFixNotice extends StatelessWidget {
  const _AwaitingFixNotice();

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        const SizedBox(
          width: 14,
          height: 14,
          child: CircularProgressIndicator(strokeWidth: 2),
        ),
        const SizedBox(width: 10),
        Text(
          'GPS를 잡는 중이에요. 잡히면 시간이 흐르기 시작해요.',
          style: TextStyle(
            fontSize: 13,
            fontWeight: FontWeight.w600,
            color: AppColors.ink.withValues(alpha: 0.7),
          ),
        ),
      ],
    );
  }
}

/// 위치가 끊겨 기록이 멈췄음을 컨트롤 패널 안에 남겨 두는 줄.
///
/// 스낵바만으로는 부족하다. 몇 초 뒤 사라지는데, 그동안 화면을 안 보고 있었다면
/// 남는 것은 "멈춰 있는 러닝" 하나뿐이라 사용자가 직접 일시정지를 누른 것과
/// 구분되지 않는다.
class _InterruptionNotice extends StatelessWidget {
  const _InterruptionNotice({required this.interruption});

  final LocationInterruption interruption;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        color: AppColors.danger.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(14),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Icon(
            Icons.location_off_rounded,
            size: 18,
            color: AppColors.danger,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  interruption.message,
                  style: const TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w700,
                    color: AppColors.ink,
                  ),
                ),
                const SizedBox(height: 2),
                const Text(
                  '위치를 다시 켜고 이어서를 누르면 계속 기록해요.',
                  style: TextStyle(fontSize: 12, color: AppColors.iconSubtle),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
