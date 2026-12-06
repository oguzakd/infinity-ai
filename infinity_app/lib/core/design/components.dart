import 'package:flutter/material.dart';

import 'design_tokens.dart';

class InfinityLogo extends StatelessWidget {
  const InfinityLogo({super.key, this.size = 32, this.showWordmark = false});
  final double size;
  final bool showWordmark;

  @override
  Widget build(BuildContext context) =>
      Row(mainAxisSize: MainAxisSize.min, children: [
        CustomPaint(size: Size(size, size), painter: _InfinityMarkPainter()),
        if (showWordmark) ...[
          const SizedBox(width: 10),
          const Text('INFINITY AI',
              style: TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w700,
                  letterSpacing: 1.1)),
        ],
      ]);
}

class _InfinityMarkPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final path = Path();
    final rect = Rect.fromLTWH(size.width * .08, size.height * .22,
        size.width * .84, size.height * .56);
    path.moveTo(rect.left, rect.center.dy);
    path.cubicTo(rect.left, rect.top, rect.left + rect.width * .24, rect.top,
        rect.center.dx, rect.center.dy);
    path.cubicTo(rect.right - rect.width * .24, rect.bottom, rect.right,
        rect.bottom, rect.right, rect.center.dy);
    path.cubicTo(rect.right, rect.top, rect.right - rect.width * .24, rect.top,
        rect.center.dx, rect.center.dy);
    path.cubicTo(rect.left + rect.width * .24, rect.bottom, rect.left,
        rect.bottom, rect.left, rect.center.dy);
    final paint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = size.width * .1
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round
      ..shader = const LinearGradient(
              colors: [InfinityColors.secondary, InfinityColors.primary])
          .createShader(Offset.zero & size);
    canvas.drawPath(path, paint);
  }

  @override
  bool shouldRepaint(covariant _InfinityMarkPainter oldDelegate) => false;
}

class SectionHeader extends StatelessWidget {
  const SectionHeader(
      {super.key, required this.title, this.subtitle, this.trailing});
  final String title;
  final String? subtitle;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) =>
      Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Expanded(
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(title, style: Theme.of(context).textTheme.headlineMedium),
          if (subtitle != null) ...[
            const SizedBox(height: 6),
            Text(subtitle!,
                style: Theme.of(context)
                    .textTheme
                    .bodyMedium
                    ?.copyWith(color: InfinityColors.muted))
          ]
        ])),
        if (trailing != null) trailing!
      ]);
}

class StatePill extends StatelessWidget {
  const StatePill(
      {super.key,
      required this.label,
      required this.color,
      this.icon = Icons.circle});
  final String label;
  final Color color;
  final IconData icon;

  @override
  Widget build(BuildContext context) => Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
          color: color.withValues(alpha: .12),
          borderRadius: BorderRadius.circular(99),
          border: Border.all(color: color.withValues(alpha: .25))),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(icon, size: 13, color: color),
        const SizedBox(width: 6),
        Text(label,
            style: TextStyle(
                color: color, fontSize: 11, fontWeight: FontWeight.w600))
      ]));
}

class EmptyState extends StatelessWidget {
  const EmptyState(
      {super.key,
      required this.title,
      this.detail,
      this.icon = Icons.auto_awesome_outlined,
      this.action});
  final String title;
  final String? detail;
  final IconData icon;
  final Widget? action;

  @override
  Widget build(BuildContext context) => Center(
      child: Padding(
          padding: const EdgeInsets.all(InfinitySpace.xl),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Icon(icon, size: 38, color: InfinityColors.muted),
            const SizedBox(height: 14),
            Text(title,
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.titleMedium),
            if (detail != null) ...[
              const SizedBox(height: 6),
              Text(detail!,
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.bodySmall)
            ],
            if (action != null) ...[const SizedBox(height: 18), action!],
          ])));
}

class LoadingState extends StatelessWidget {
  const LoadingState({super.key, this.label = 'Yükleniyor…'});
  final String label;

  @override
  Widget build(BuildContext context) => Center(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
        const SizedBox(
            width: 24,
            height: 24,
            child: CircularProgressIndicator(strokeWidth: 2.5)),
        const SizedBox(height: 12),
        Text(label, style: Theme.of(context).textTheme.bodySmall)
      ]));
}

class KpiCard extends StatelessWidget {
  const KpiCard(
      {super.key,
      required this.title,
      required this.value,
      required this.icon,
      this.detail,
      this.color = InfinityColors.primary});
  final String title;
  final String value;
  final String? detail;
  final IconData icon;
  final Color color;

  @override
  Widget build(BuildContext context) => Card(
      child: Padding(
          padding: const EdgeInsets.all(18),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Container(
                  width: 38,
                  height: 38,
                  decoration: BoxDecoration(
                      color: color.withValues(alpha: .12),
                      borderRadius: BorderRadius.circular(12)),
                  child: Icon(icon, color: color, size: 19)),
              const Spacer(),
              Text(title, style: Theme.of(context).textTheme.bodySmall)
            ]),
            const SizedBox(height: 20),
            Text(value,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: Theme.of(context)
                    .textTheme
                    .headlineMedium
                    ?.copyWith(fontSize: 26)),
            if (detail != null) ...[
              const SizedBox(height: 7),
              Text(detail!, style: Theme.of(context).textTheme.bodySmall)
            ]
          ])));
}
