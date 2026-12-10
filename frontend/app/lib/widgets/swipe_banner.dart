import 'dart:async';

import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

/// 모서리가 둥근 배너 여러 장을 옆으로 넘기는 캐러셀. 커뮤니티 상단에서 쓴다.
///
/// 한 장이면 넘김 표시 없이 그대로 보인다. 여러 장이면 5초마다 자동으로 넘어가고,
/// 자동 슬라이드 타이머는 [dispose]에서 취소한다. 장마다 무엇을 그릴지·누르면 무엇을 할지는
/// [children]이 맡는다.
class SwipeBanner extends StatefulWidget {
  const SwipeBanner({
    super.key,
    required this.children,
    required this.aspectRatio,
  });

  final List<Widget> children;
  final double aspectRatio;

  @override
  State<SwipeBanner> createState() => _SwipeBannerState();
}

class _SwipeBannerState extends State<SwipeBanner> {
  final _controller = PageController();
  Timer? _timer;
  int _page = 0;

  @override
  void initState() {
    super.initState();
    _startAutoSlide();
  }

  void _startAutoSlide() {
    if (widget.children.length <= 1) return;
    _timer = Timer.periodic(const Duration(seconds: 5), (_) {
      if (!mounted || !_controller.hasClients) return;
      _controller.animateToPage(
        (_page + 1) % widget.children.length,
        duration: const Duration(milliseconds: 450),
        curve: Curves.easeOutCubic,
      );
    });
  }

  @override
  void didUpdateWidget(covariant SwipeBanner old) {
    super.didUpdateWidget(old);
    if (old.children.length == widget.children.length) return;
    _timer?.cancel();
    _timer = null;
    if (_page >= widget.children.length) {
      _page = 0;
      if (_controller.hasClients) _controller.jumpToPage(0);
    }
    _startAutoSlide();
  }

  @override
  void dispose() {
    _timer?.cancel();
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final children = widget.children;
    return AspectRatio(
      aspectRatio: widget.aspectRatio,
      child: ClipRRect(
        borderRadius: AppRadius.xl,
        child: Stack(
          fit: StackFit.expand,
          children: [
            PageView(
              controller: _controller,
              onPageChanged: (page) => setState(() => _page = page),
              children: children,
            ),
            if (children.length > 1)
              Positioned(
                right: 16,
                bottom: 12,
                child: Row(
                  children: [
                    for (var i = 0; i < children.length; i++)
                      AnimatedContainer(
                        duration: const Duration(milliseconds: 200),
                        margin: const EdgeInsets.only(left: 5),
                        width: i == _page ? 18 : 6,
                        height: 6,
                        decoration: BoxDecoration(
                          color: i == _page
                              ? Colors.white
                              : Colors.white.withValues(alpha: 0.4),
                          borderRadius: AppRadius.pill,
                        ),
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
