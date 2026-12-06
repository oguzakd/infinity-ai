import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:infinity_ai/features/voice/avatar_controller.dart';
import 'package:infinity_ai/features/voice/voice_state.dart';

void main() {
  testWidgets('assistant avatar exposes localized states and scales',
      (tester) async {
    final semantics = tester.ensureSemantics();
    for (final state in VoiceState.values) {
      await tester.pumpWidget(MaterialApp(
        home: Scaffold(
          body: Center(
            child: InfinityAvatar(state: state, size: 96, showLabel: true),
          ),
        ),
      ));
      await tester.pump(const Duration(milliseconds: 30));
      expect(
        find.byWidgetPredicate((widget) =>
            widget is Semantics &&
            widget.properties.label ==
                'Infinity AI, ${voiceStateLabel(state)}'),
        findsOneWidget,
      );
      expect(find.text(voiceStateLabel(state)), findsOneWidget);
      expect(
        find.descendant(
          of: find.byType(InfinityAvatar),
          matching: find.byWidgetPredicate(
              (widget) => widget is SizedBox && widget.width == 96),
        ),
        findsOneWidget,
      );
    }
    semantics.dispose();
  });

  testWidgets('assistant avatar renders with reduced motion', (tester) async {
    await tester.pumpWidget(const MaterialApp(
      home: MediaQuery(
        data: MediaQueryData(disableAnimations: true),
        child: Scaffold(
          body: InfinityAvatar(state: VoiceState.listening, size: 120),
        ),
      ),
    ));
    await tester.pump(const Duration(milliseconds: 100));
    expect(tester.takeException(), isNull);
    expect(
      find.descendant(
          of: find.byType(InfinityAvatar), matching: find.byType(CustomPaint)),
      findsOneWidget,
    );
  });
}
