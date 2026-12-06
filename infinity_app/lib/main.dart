import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'core/auth/auth_state.dart';
import 'core/design/design_tokens.dart';
import 'core/platform/app_shell.dart';
import 'core/settings/local_preferences.dart';
import 'features/agents/agent_directory_screen.dart';
import 'features/approvals/approvals_screen.dart';
import 'features/auth/login_screen.dart';
import 'features/chat/chat_screen.dart';
import 'features/crm/customers_screen.dart';
import 'features/dashboard/dashboard_screen.dart';
import 'features/dashboard/mobile_home_screen.dart';
import 'features/demo/demo_control_screen.dart';
import 'features/erp/erp_screen.dart';
import 'features/fleet/fleet_screen.dart';
import 'features/health/health_screen.dart';
import 'features/knowledge/knowledge_screen.dart';
import 'features/mail/mail_screen.dart';
import 'features/notifications/notifications_screen.dart';
import 'features/profile/profile_screen.dart';
import 'features/reminders/reminders_screen.dart';
import 'features/reports/reports_screen.dart';
import 'features/voice/voice_state.dart';

Widget _protected(BuildContext context, Widget child) => Consumer(
      builder: (context, ref, _) =>
          ref.watch(authSessionProvider) == null ? const LoginScreen() : child,
    );

final _router = GoRouter(routes: [
  ShellRoute(
      builder: (context, state, child) =>
          AdaptiveApplicationShell(child: child),
      routes: [
        GoRoute(
            path: '/',
            builder: (context, state) => Consumer(builder: (context, ref, _) {
                  if (ref.watch(authSessionProvider) == null) {
                    return const LoginScreen();
                  }
                  final desktop = !kIsWeb &&
                      const {
                        TargetPlatform.macOS,
                        TargetPlatform.windows,
                        TargetPlatform.linux
                      }.contains(defaultTargetPlatform);
                  final width = MediaQuery.sizeOf(context).width;
                  return desktop ||
                          (kIsWeb && width >= InfinityBreakpoints.medium)
                      ? const DashboardScreen()
                      : const MobileHomeScreen();
                })),
        GoRoute(
            path: '/overview',
            builder: (context, state) =>
                _protected(context, const DashboardScreen())),
        GoRoute(
            path: '/assistant',
            builder: (context, state) => _protected(
                context,
                ChatScreen(
                    initialMessage:
                        state.extra is String ? state.extra as String : null))),
        GoRoute(
            path: '/crm',
            builder: (context, state) =>
                _protected(context, const CustomersScreen())),
        GoRoute(
            path: '/crm/:customerId',
            builder: (context, state) => _protected(
                context,
                CustomerDetailScreen(
                    customerId: state.pathParameters['customerId'] ?? ''))),
        GoRoute(
            path: '/approvals',
            builder: (context, state) =>
                _protected(context, const ApprovalsScreen())),
        GoRoute(
            path: '/health',
            builder: (context, state) =>
                _protected(context, const HealthScreen())),
        GoRoute(
            path: '/agents',
            builder: (context, state) =>
                _protected(context, const AgentDirectoryScreen())),
        GoRoute(
            path: '/notifications',
            builder: (context, state) =>
                _protected(context, const NotificationsScreen())),
        GoRoute(
            path: '/reminders',
            builder: (context, state) =>
                _protected(context, const RemindersScreen())),
        GoRoute(
            path: '/reports',
            builder: (context, state) =>
                _protected(context, const ReportsScreen())),
        GoRoute(
            path: '/knowledge',
            builder: (context, state) =>
                _protected(context, const KnowledgeScreen())),
        GoRoute(
            path: '/erp',
            builder: (context, state) =>
                _protected(context, const ErpScreen())),
        GoRoute(
            path: '/mail',
            builder: (context, state) =>
                _protected(context, const MailScreen())),
        GoRoute(
            path: '/fleet',
            builder: (context, state) =>
                _protected(context, const FleetScreen())),
        GoRoute(
            path: '/demo',
            builder: (context, state) =>
                _protected(context, const DemoControlScreen())),
        GoRoute(
            path: '/profile',
            builder: (context, state) =>
                _protected(context, const ProfileScreen())),
      ]),
]);

void main() => runApp(const ProviderScope(child: InfinityApp()));

class InfinityApp extends ConsumerStatefulWidget {
  const InfinityApp({super.key});

  @override
  ConsumerState<InfinityApp> createState() => _InfinityAppState();
}

class _InfinityAppState extends ConsumerState<InfinityApp> {
  @override
  void initState() {
    super.initState();
    unawaited(_restoreVoicePreferences());
  }

  Future<void> _restoreVoicePreferences() async {
    try {
      final preferences = await ref.read(localPreferencesProvider).readVoice();
      if (!mounted) return;
      ref.read(voiceNotificationsEnabledProvider.notifier).state =
          preferences.announcements;
      ref.read(voicePlaybackEnabledProvider.notifier).state =
          preferences.playback;
      ref.read(voiceMutedProvider.notifier).state = preferences.muted;
    } catch (_) {
      // Keep safe defaults if the platform preference store is unavailable.
    }
  }

  @override
  Widget build(BuildContext context) => MaterialApp.router(
      title: 'Infinity AI',
      debugShowCheckedModeBanner: false,
      routerConfig: _router,
      theme: buildInfinityTheme());
}
