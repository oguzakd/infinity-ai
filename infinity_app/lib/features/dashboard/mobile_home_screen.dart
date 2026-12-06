import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/auth/auth_state.dart';
import '../../core/design/components.dart';
import '../../core/design/design_tokens.dart';
import '../../core/network/api_client.dart';
import '../voice/avatar_controller.dart';
import '../voice/voice_state.dart';

class MobileHomeScreen extends ConsumerWidget {
  const MobileHomeScreen({super.key});
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final user = ref.watch(authSessionProvider)?.user;
    final summary = ref.watch(_mobileSummaryProvider);
    final firstName = user?.fullName.split(' ').first ?? 'Merhaba';
    return Scaffold(
        appBar: AppBar(
            title: const InfinityLogo(size: 30, showWordmark: true),
            actions: [
              IconButton(
                  tooltip: 'Profil',
                  onPressed: () => context.go('/profile'),
                  icon: const Icon(Icons.person_outline))
            ]),
        body: ListView(
            padding: const EdgeInsets.fromLTRB(22, 12, 22, 28),
            children: [
              Text('Merhaba, $firstName',
                  style: Theme.of(context).textTheme.headlineLarge),
              const SizedBox(height: 6),
              Text('Bugün işlerinizi birlikte kolaylaştıralım.',
                  style: Theme.of(context)
                      .textTheme
                      .bodyMedium
                      ?.copyWith(color: InfinityColors.muted)),
              const SizedBox(height: 20),
              Card(
                  child: Padding(
                      padding: const EdgeInsets.fromLTRB(20, 18, 20, 20),
                      child: Column(children: [
                        const InfinityAvatar(
                            state: VoiceState.idle, size: 196, showLabel: true),
                        const SizedBox(height: 12),
                        SizedBox(
                            width: double.infinity,
                            child: FilledButton.icon(
                                onPressed: () => context.go('/assistant'),
                                icon: const Icon(Icons.mic_none_rounded),
                                label: const Text('Sesli asistanı aç'))),
                        TextButton.icon(
                            onPressed: () => context.go('/assistant'),
                            icon: const Icon(Icons.keyboard_outlined, size: 18),
                            label: const Text('Mesaj yazarak başlayın')),
                      ]))),
              const SizedBox(height: 18),
              Text('Bugünün görünümü',
                  style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: 10),
              summary.when(
                  data: (data) => Column(children: [
                        _MobileMetric(
                            icon: Icons.pending_actions,
                            label: 'Bekleyen onay',
                            value:
                                '${(data['pending_approvals'] as Map?)?['count'] ?? 0}',
                            route: '/approvals'),
                        _MobileMetric(
                            icon: Icons.task_alt,
                            label: 'Geciken görev',
                            value: _metric(data, 'overdue_tasks', 'tasks'),
                            route: '/reminders'),
                        _MobileMetric(
                            icon: Icons.mark_email_unread_outlined,
                            label: 'Yanıtsız e-posta',
                            value:
                                _metric(data, 'unanswered_emails', 'threads'),
                            route: '/mail'),
                      ]),
                  error: (_, __) => const Text('Özet şu anda yüklenemedi.'),
                  loading: () => const LinearProgressIndicator(minHeight: 2)),
              const SizedBox(height: 16),
              const Wrap(spacing: 8, runSpacing: 8, children: [
                _QuickAction(
                    label: 'Müşteriler',
                    icon: Icons.business_outlined,
                    route: '/crm'),
                _QuickAction(
                    label: 'Hatırlatmalar',
                    icon: Icons.alarm_outlined,
                    route: '/reminders'),
                _QuickAction(
                    label: 'Onaylar',
                    icon: Icons.check_circle_outline,
                    route: '/approvals'),
                _QuickAction(
                    label: 'Raporlar',
                    icon: Icons.assessment_outlined,
                    route: '/reports'),
              ]),
            ]));
  }

  String _metric(Map<String, dynamic> root, String key, String listKey) {
    final card = root[key];
    if (card is! Map || card['available'] != true || card['data'] is! Map) {
      return '—';
    }
    final data = card['data'] as Map;
    return '${data[listKey] ?? data['count'] ?? 0}';
  }
}

final _mobileSummaryProvider = FutureProvider<Map<String, dynamic>>(
    (ref) => ref.watch(apiClientProvider).dashboardSummary());

class _MobileMetric extends StatelessWidget {
  const _MobileMetric(
      {required this.icon,
      required this.label,
      required this.value,
      required this.route});
  final IconData icon;
  final String label;
  final String value;
  final String route;
  @override
  Widget build(BuildContext context) => Card(
      child: ListTile(
          onTap: () => context.go(route),
          leading: Icon(icon, color: InfinityColors.primary),
          title: Text(label),
          trailing: Row(mainAxisSize: MainAxisSize.min, children: [
            Text(value, style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(width: 8),
            const Icon(Icons.chevron_right)
          ])));
}

class _QuickAction extends StatelessWidget {
  const _QuickAction(
      {required this.label, required this.icon, required this.route});
  final String label;
  final IconData icon;
  final String route;
  @override
  Widget build(BuildContext context) => ActionChip(
      avatar: Icon(icon, size: 17),
      label: Text(label),
      onPressed: () => context.go(route));
}
