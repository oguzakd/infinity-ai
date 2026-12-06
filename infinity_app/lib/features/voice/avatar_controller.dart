import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../core/design/design_tokens.dart';
import 'voice_state.dart';

class InfinityAvatar extends StatefulWidget {
  const InfinityAvatar(
      {super.key,
      required this.state,
      this.size = 160,
      this.showLabel = false,
      this.onTap});
  final VoiceState state;
  final double size;
  final bool showLabel;
  final VoidCallback? onTap;

  @override
  State<InfinityAvatar> createState() => _InfinityAvatarState();
}

class _InfinityAvatarState extends State<InfinityAvatar>
    with SingleTickerProviderStateMixin {
  late final AnimationController _motion;

  @override
  void initState() {
    super.initState();
    _motion = AnimationController(
        vsync: this, duration: const Duration(milliseconds: 3000))
      ..repeat();
  }

  @override
  void dispose() {
    _motion.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.of(context).disableAnimations;
    final motion = reduceMotion ? 0.42 : _motion.value;
    final stateColor = switch (widget.state) {
      VoiceState.listening => InfinityColors.secondary,
      VoiceState.transcribing || VoiceState.thinking => InfinityColors.primary,
      VoiceState.speaking => InfinityColors.success,
      VoiceState.awaitingApproval => InfinityColors.warning,
      VoiceState.alert || VoiceState.error => InfinityColors.error,
      VoiceState.idle => InfinityColors.primary,
    };
    return Semantics(
        label: 'Infinity AI, ${voiceStateLabel(widget.state)}',
        button: widget.onTap != null,
        child: GestureDetector(
            onTap: widget.onTap,
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              SizedBox(
                  width: widget.size,
                  height: widget.size,
                  child: AnimatedBuilder(
                      animation: _motion,
                      builder: (context, _) {
                        final isActive = widget.state != VoiceState.idle;
                        final pulse = isActive
                            ? .04 * math.sin(motion * math.pi * 2)
                            : .012 * math.sin(motion * math.pi * 2);
                        return CustomPaint(
                          painter: _FemaleAvatarPainter(
                              state: widget.state,
                              color: stateColor,
                              progress: motion),
                          child: Transform.scale(
                              scale: 1 + pulse, child: const SizedBox.expand()),
                        );
                      })),
              if (widget.showLabel) ...[
                const SizedBox(height: 10),
                Text(voiceStateLabel(widget.state),
                    style: TextStyle(
                        color: stateColor, fontWeight: FontWeight.w600)),
              ],
            ])));
  }
}

class AvatarController extends StatelessWidget {
  const AvatarController({super.key, required this.state});
  final VoiceState state;

  @override
  Widget build(BuildContext context) =>
      Row(mainAxisSize: MainAxisSize.min, children: [
        InfinityAvatar(state: state, size: 36),
        const SizedBox(width: 8),
        Text(voiceStateLabel(state),
            style: Theme.of(context).textTheme.bodySmall),
      ]);
}

class _FemaleAvatarPainter extends CustomPainter {
  const _FemaleAvatarPainter(
      {required this.state, required this.color, required this.progress});
  final VoiceState state;
  final Color color;
  final double progress;

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final radius = size.shortestSide * .47;
    final active = state != VoiceState.idle;
    final glow = Paint()
      ..shader = RadialGradient(colors: [
        color.withValues(alpha: active ? .26 : .13),
        InfinityColors.primary.withValues(alpha: .035),
        Colors.transparent,
      ]).createShader(Rect.fromCircle(center: center, radius: radius * 1.15));
    canvas.drawCircle(center, radius * 1.15, glow);

    final ring = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = size.shortestSide * .012
      ..color = color.withValues(alpha: .48);
    canvas.drawCircle(center, radius * .93, ring);
    if (active) {
      final arc = Paint()
        ..style = PaintingStyle.stroke
        ..strokeCap = StrokeCap.round
        ..strokeWidth = size.shortestSide * .034
        ..color = color;
      canvas.drawArc(Rect.fromCircle(center: center, radius: radius * .94),
          progress * math.pi * 2 - .7, math.pi * .78, false, arc);
    }

    final faceScale = size.shortestSide;
    final unit = faceScale / 180;
    canvas.save();
    canvas.translate(center.dx - faceScale / 2, center.dy - faceScale / 2);
    canvas.scale(unit);
    final hair = Paint()..color = const Color(0xFF24223B);
    final hairAccent = Paint()..color = const Color(0xFF484064);
    final skin = Paint()
      ..shader = const LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: [Color(0xFFF2C8B2), Color(0xFFD99E91)])
          .createShader(const Rect.fromLTWH(48, 38, 84, 108));
    final neck = Paint()..color = const Color(0xFFE0AB99);
    final suit = Paint()
      ..shader = const LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: [Color(0xFF8E73F2), Color(0xFF4D61AA)])
          .createShader(const Rect.fromLTWH(20, 112, 140, 70));
    final light = Paint()..color = const Color(0xFFFEF9F6);
    final line = Paint()
      ..color = const Color(0xFF49333D)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.4
      ..strokeCap = StrokeCap.round;

    // Shoulders and collar
    final shoulders = Path()
      ..moveTo(25, 166)
      ..cubicTo(28, 137, 51, 123, 70, 119)
      ..lineTo(90, 138)
      ..lineTo(111, 119)
      ..cubicTo(136, 125, 155, 141, 158, 166)
      ..quadraticBezierTo(90, 184, 25, 166)
      ..close();
    canvas.drawPath(shoulders, suit);
    final blouse = Path()
      ..moveTo(69, 121)
      ..lineTo(90, 145)
      ..lineTo(111, 121)
      ..lineTo(103, 169)
      ..lineTo(77, 169)
      ..close();
    canvas.drawPath(blouse, light);
    canvas.drawRect(const Rect.fromLTWH(78, 104, 24, 28), neck);

    // Back hair, face, then the front fringe gives the portrait a clear female silhouette.
    final backHair = Path()
      ..moveTo(49, 73)
      ..cubicTo(43, 38, 57, 19, 88, 18)
      ..cubicTo(120, 15, 138, 37, 132, 83)
      ..lineTo(126, 123)
      ..cubicTo(120, 139, 108, 145, 103, 140)
      ..lineTo(62, 128)
      ..cubicTo(58, 112, 50, 92, 49, 73)
      ..close();
    canvas.drawPath(backHair, hair);
    canvas.drawOval(const Rect.fromLTWH(47, 68, 10, 19), skin);
    canvas.drawOval(const Rect.fromLTWH(125, 68, 10, 19), skin);
    canvas.drawRRect(
        RRect.fromRectAndRadius(
            const Rect.fromLTWH(53, 38, 76, 83), const Radius.circular(38)),
        skin);
    final fringe = Path()
      ..moveTo(50, 70)
      ..cubicTo(46, 31, 65, 18, 93, 19)
      ..cubicTo(116, 20, 132, 37, 130, 65)
      ..cubicTo(118, 55, 112, 44, 111, 36)
      ..cubicTo(98, 50, 77, 56, 50, 53)
      ..close();
    canvas.drawPath(fringe, hair);
    final lock = Path()
      ..moveTo(54, 62)
      ..cubicTo(46, 91, 55, 112, 61, 126)
      ..cubicTo(50, 116, 43, 95, 45, 74)
      ..close();
    canvas.drawPath(lock, hairAccent);

    // Soft eyebrows, eyes, nose and a friendly closed smile.
    canvas.drawLine(const Offset(67, 74), const Offset(79, 72), line);
    canvas.drawLine(const Offset(102, 72), const Offset(114, 74), line);
    final eyePaint = Paint()..color = const Color(0xFF312B3B);
    final blink = state == VoiceState.idle && progress > .47 && progress < .52;
    canvas.drawOval(
        Rect.fromCenter(
            center: const Offset(74, 81), width: 7, height: blink ? 1.3 : 5.2),
        eyePaint);
    canvas.drawOval(
        Rect.fromCenter(
            center: const Offset(107, 81), width: 7, height: blink ? 1.3 : 5.2),
        eyePaint);
    final nose = Paint()
      ..color = const Color(0xFFBB7E76)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.8
      ..strokeCap = StrokeCap.round;
    canvas.drawLine(const Offset(90, 81), const Offset(88, 91), nose);
    canvas.drawLine(const Offset(88, 91), const Offset(93, 93), nose);
    final smile = Paint()
      ..color = const Color(0xFF9C5961)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.1
      ..strokeCap = StrokeCap.round;
    canvas.drawArc(const Rect.fromLTWH(81, 94, 19, 11), .15, 2.8, false, smile);

    // Original local infinity emblem on the jacket.
    final mark = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.4
      ..strokeCap = StrokeCap.round
      ..color = const Color(0xFFDDFBFF);
    final infinity = Path()
      ..moveTo(83, 151)
      ..cubicTo(83, 145, 89, 145, 92, 151)
      ..cubicTo(96, 157, 102, 157, 102, 151)
      ..cubicTo(102, 145, 96, 145, 92, 151)
      ..cubicTo(89, 157, 83, 157, 83, 151);
    canvas.drawPath(infinity, mark);
    canvas.restore();

    if (state == VoiceState.listening || state == VoiceState.speaking) {
      final levels = state == VoiceState.listening ? 3 : 7;
      for (var i = 0; i < levels; i++) {
        final angle = -math.pi / 2 + (i - (levels - 1) / 2) * .18;
        final amplitude =
            .025 + .045 * (.5 + .5 * math.sin(progress * math.pi * 4 + i));
        final inner = radius * .82;
        final outer = radius *
            (.82 + amplitude * (state == VoiceState.speaking ? 1.3 : 1));
        final p1 =
            center + Offset(math.cos(angle) * inner, math.sin(angle) * inner);
        final p2 =
            center + Offset(math.cos(angle) * outer, math.sin(angle) * outer);
        canvas.drawLine(
            p1,
            p2,
            Paint()
              ..color = color.withValues(alpha: .7)
              ..strokeWidth = size.shortestSide * .016
              ..strokeCap = StrokeCap.round);
      }
    }
  }

  @override
  bool shouldRepaint(covariant _FemaleAvatarPainter oldDelegate) =>
      oldDelegate.state != state ||
      oldDelegate.color != color ||
      oldDelegate.progress != progress;
}
