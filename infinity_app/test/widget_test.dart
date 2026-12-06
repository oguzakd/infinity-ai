import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'package:infinity_ai/core/auth/auth_state.dart';
import 'package:infinity_ai/features/approvals/approvals_screen.dart';
import 'package:infinity_ai/main.dart';

void main() {
  testWidgets('unauthenticated users see the Turkish login screen',
      (tester) async {
    await tester.pumpWidget(const ProviderScope(child: InfinityApp()));
    expect(find.text('Infinity AI'), findsOneWidget);
    expect(find.text('E-posta'), findsOneWidget);
    expect(find.text('Parola'), findsOneWidget);
    expect(find.text('Giriş yap'), findsOneWidget);
    expect(find.text('Merhaba, size nasıl yardımcı olabilirim?'), findsNothing);
  });

  test('role labels are localized', () {
    const user = AuthUser(
        id: '1',
        email: 'rep@infinity.demo',
        fullName: 'Demo',
        role: 'SALES_REPRESENTATIVE',
        organizationId: 'org');
    expect(user.roleLabel, 'Satış Temsilcisi');
  });

  testWidgets('approval card shows preview and approval controls',
      (tester) async {
    await tester.pumpWidget(const ProviderScope(
        child: MaterialApp(
            home: Scaffold(
      body: ApprovalCard(
        action: {
          'id': 'action-1',
          'preview': {
            'customer_name': 'Kuzey Yıldızı 001 AŞ',
            'customer_id': 'CUS-001',
            'activity_type': 'visit',
            'subject': 'Ziyaret planı',
            'integration_mode': 'SIMULATED CRM — DATABASE BACKED',
            'notice': 'Onay verilene kadar CRM kaydı oluşturulmaz.',
          },
        },
        onApprove: _noop,
        onReject: _noop,
      ),
    ))));
    expect(find.text('Kuzey Yıldızı 001 AŞ'), findsOneWidget);
    expect(find.text('Onayla ve kaydet'), findsOneWidget);
    expect(find.text('Reddet'), findsOneWidget);
    expect(find.text('Onay verilene kadar CRM kaydı oluşturulmaz.'),
        findsOneWidget);
  });
}

void _noop() {}
