import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';

import '../../features/running_week/running_week.dart';
import '../../features/running_week/running_week_banner.dart';
import '../../features/running_week/running_week_screen.dart';
import '../../models/community_event.dart';
import '../../models/user_log.dart';
import '../../services/service_locator.dart';
import '../../services/user_log_service.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../widgets/confirm_popup.dart';
import '../../widgets/linked_text.dart';
import '../../widgets/section_title.dart';
import 'event_detail_screen.dart';

/// 커뮤니티 탭. 상단 고정 영역(지금은 러닝위크 배너) 아래 이벤트 섹션.
///
/// 상단 고정 영역은 [_pinned] 목록 하나다. 기능을 내릴 때는 그 항목만 뺀다.
class CommunityScreen extends StatefulWidget {
  const CommunityScreen({super.key, required this.onOpenCourse});

  /// 러닝위크 빙고의 코스 칸을 누르면 그 코스 안내(러닝 탭)로 보낸다.
  final ValueChanged<String> onOpenCourse;

  @override
  State<CommunityScreen> createState() => CommunityScreenState();
}

class CommunityScreenState extends State<CommunityScreen> {
  RunningWeek? _runningWeek;

  /// null이면 불러오는 중.
  List<CommunityEvent>? _events;
  Object? _eventsError;

  @override
  void initState() {
    super.initState();
    _loadRunningWeek();
    _loadEvents();
  }

  Future<void> _refresh() =>
      Future.wait([_loadRunningWeek(), _loadEvents(refresh: true)]);

  Future<void> _loadEvents({bool refresh = false}) async {
    try {
      final events = await Services.instance.event.loadEvents(refresh: refresh);
      if (mounted) {
        setState(() {
          _events = events;
          _eventsError = null;
        });
      }
    } catch (e) {
      if (mounted) setState(() => _eventsError = e);
    }
  }

  /// [position]은 목록에서 몇 번째였는지(0부터) — 순서가 조회에 미치는 영향을 보려고 남긴다.
  void _openEvent(CommunityEvent event, int position) {
    if (event.ended) {
      showConfirmPopup(context, title: '종료된 이벤트입니다.', confirmLabel: '확인');
      return;
    }
    // 운영툴 이벤트 조회수가 이 로그를 센다(admin/events).
    writeLog(
      LogName.eventDetailOpen,
      detail: {LogKeys.eventId: event.id, LogKeys.position: position},
    );
    Navigator.of(context).push(
      MaterialPageRoute(
        settings: const RouteSettings(name: 'event_detail'),
        builder: (_) => EventDetailScreen(event: event),
      ),
    );
  }

  /// 공개 중인 러닝위크. 실패하거나 없으면 배너를 숨긴다 — 커뮤니티 전체를 막을 일은 아니다.
  Future<void> _loadRunningWeek() async {
    RunningWeek? week;
    try {
      week = await Services.instance.runningWeek.loadCurrent();
    } catch (_) {
      week = null;
    }
    if (mounted) setState(() => _runningWeek = week);
  }

  /// 러닝 탭의 '빙고판으로 돌아가기'가 부른다. 배너를 누른 것과 같은 경로로 연다.
  Future<void> openRunningWeek() async {
    var week = _runningWeek;
    if (week == null) {
      await _loadRunningWeek();
      week = _runningWeek;
    }
    if (week != null && mounted) await _openRunningWeek(week);
  }

  Future<void> _openRunningWeek(RunningWeek week) async {
    await Navigator.of(context).push(
      MaterialPageRoute(
        settings: const RouteSettings(name: 'running_week'),
        builder: (_) =>
            RunningWeekScreen(week: week, onOpenCourse: widget.onOpenCourse),
      ),
    );
    // 참가 신청·스탬프로 상태가 바뀌었을 수 있다.
    if (mounted) _loadRunningWeek();
  }

  List<Widget> get _pinned => [
    if (_runningWeek case final week?)
      RunningWeekBanner(week: week, onTap: () => _openRunningWeek(week)),
  ];

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.transparent,
      appBar: AppBar(title: const Text('커뮤니티')),
      body: RefreshIndicator(
        onRefresh: _refresh,
        child: CustomScrollView(
          physics: const AlwaysScrollableScrollPhysics(),
          slivers: [
            for (final widget in _pinned)
              SliverPadding(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 8),
                sliver: SliverToBoxAdapter(child: widget),
              ),
            const SliverPadding(
              padding: EdgeInsets.fromLTRB(20, 8, 20, 12),
              sliver: SliverToBoxAdapter(child: SectionTitle('이벤트')),
            ),
            ..._eventSlivers(),
          ],
        ),
      ),
    );
  }

  List<Widget> _eventSlivers() {
    final events = _events;
    final String? message = _eventsError != null
        ? '이벤트를 불러오지 못했어요. 당겨서 다시 시도해 주세요.'
        : events == null
        ? null
        : events.isEmpty
        ? '아직 진행 중인 이벤트가 없어요.'
        : null;

    if (events == null && _eventsError == null) {
      return const [
        SliverPadding(
          padding: EdgeInsets.only(top: 40),
          sliver: SliverToBoxAdapter(
            child: Center(child: CircularProgressIndicator()),
          ),
        ),
      ];
    }
    if (message != null) {
      return [
        SliverPadding(
          padding: const EdgeInsets.fromLTRB(20, 24, 20, 120),
          sliver: SliverToBoxAdapter(
            child: Text(
              message,
              textAlign: TextAlign.center,
              style: const TextStyle(
                fontSize: 14,
                height: 1.5,
                color: AppColors.textSubtle,
              ),
            ),
          ),
        ),
      ];
    }
    return [
      SliverPadding(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 120),
        sliver: SliverList.separated(
          itemCount: events!.length,
          itemBuilder: (context, index) => _EventCard(
            event: events[index],
            onTap: () => _openEvent(events[index], index),
          ),
          separatorBuilder: (_, _) => const SizedBox(height: 12),
        ),
      ),
    ];
  }
}

/// 이벤트 카드: 그림(있으면) + 제목 + 본문 두 줄 + 등록일. 종료된 이벤트는 흑백으로 흐리게.
class _EventCard extends StatelessWidget {
  const _EventCard({required this.event, required this.onTap});

  final CommunityEvent event;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final imageUrl = event.imageUrl;
    // 목록에서는 링크 문법을 걷어 글자만 보인다.
    final preview = LinkedText.plainText(event.body);

    final card = Material(
      color: Colors.white,
      borderRadius: AppRadius.xl,
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (imageUrl != null && imageUrl.isNotEmpty)
              AspectRatio(
                aspectRatio: 402 / 172,
                child: CachedNetworkImage(
                  imageUrl: imageUrl,
                  fit: BoxFit.cover,
                  placeholder: (_, _) =>
                      const ColoredBox(color: AppColors.paper),
                  errorWidget: (_, _, _) =>
                      const ColoredBox(color: AppColors.paper),
                ),
              ),
            Padding(
              padding: const EdgeInsets.fromLTRB(18, 16, 18, 16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    event.title,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: AppText.sectionTitle,
                  ),
                  const SizedBox(height: 6),
                  Text(
                    preview,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 13,
                      height: 1.4,
                      color: AppColors.textSubtle,
                    ),
                  ),
                  const SizedBox(height: 10),
                  Text(
                    Formatters.date(event.createdAt),
                    style: const TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w600,
                      color: AppColors.muted,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );

    if (!event.ended) return card;
    return Opacity(
      opacity: 0.5,
      child: ColorFiltered(colorFilter: _grayscale, child: card),
    );
  }
}

/// 흑백 필터(휘도 가중치).
const _grayscale = ColorFilter.matrix([
  0.2126, 0.7152, 0.0722, 0, 0, //
  0.2126, 0.7152, 0.0722, 0, 0, //
  0.2126, 0.7152, 0.0722, 0, 0, //
  0, 0, 0, 1, 0, //
]);
