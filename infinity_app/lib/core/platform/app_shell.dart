import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:audioplayers/audioplayers.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../auth/auth_state.dart';
import '../design/components.dart';
import '../design/design_tokens.dart';
import '../../features/voice/avatar_controller.dart';
import '../../features/voice/voice_state.dart';
import '../../features/notifications/notifications_screen.dart';
import '../network/api_client.dart';
import '../settings/local_preferences.dart';
import 'desktop_capabilities.dart';

final companionModeProvider = StateProvider<bool>((ref) => false);

class AdaptiveApplicationShell extends ConsumerStatefulWidget {
  const AdaptiveApplicationShell({super.key, required this.child});
  final Widget child;

  @override
  ConsumerState<AdaptiveApplicationShell> createState() =>
      _AdaptiveApplicationShellState();
}

class _AdaptiveApplicationShellState
    extends ConsumerState<AdaptiveApplicationShell> {
  bool _nativeInitialized = false;

  bool get _desktopPlatform =>
      !kIsWeb &&
      const {
        TargetPlatform.macOS,
        TargetPlatform.windows,
        TargetPlatform.linux,
      }.contains(defaultTargetPlatform);

  Future<void> _initializeDesktop() async {
    if (!_desktopPlatform || _nativeInitialized) return;
    _nativeInitialized = true;
    await DesktopCapabilities.instance.initialize(
      onHome: () => _go('/overview'),
      onAssistant: () {
        ref.read(companionModeProvider.notifier).state = true;
        _go('/assistant');
      },
      onNotifications: () => _go('/notifications'),
      onMute: _toggleMute,
    );
  }

  void _go(String route) {
    if (mounted) context.go(route);
  }

  void _toggleMute() {
    final muted = !ref.read(voiceMutedProvider);
    ref.read(voiceMutedProvider.notifier).state = muted;
    unawaited(ref.read(localPreferencesProvider).setMuted(muted));
  }

  @override
  Widget build(BuildContext context) {
    final session = ref.watch(authSessionProvider);
    final location = GoRouterState.of(context).uri.path;
    if (session != null && _desktopPlatform && !_nativeInitialized) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _initializeDesktop());
    }
    if (session == null) return widget.child;
    return _NotificationCoordinator(
        child: LayoutBuilder(builder: (context, constraints) {
      final isMobilePlatform = !kIsWeb &&
          const {
            TargetPlatform.android,
            TargetPlatform.iOS,
          }.contains(defaultTargetPlatform);
      final isMobileWidth = constraints.maxWidth < InfinityBreakpoints.compact;
      if (isMobilePlatform || (kIsWeb && isMobileWidth)) {
        return MobileAssistantShell(location: location, child: widget.child);
      }
      if (kIsWeb && constraints.maxWidth >= InfinityBreakpoints.medium) {
        return ExecutiveWebShell(location: location, child: widget.child);
      }
      return DesktopApplicationShell(
          location: location, active: _desktopPlatform, child: widget.child);
    }));
  }
}

class _NotificationCoordinator extends ConsumerStatefulWidget {
  const _NotificationCoordinator({required this.child});
  final Widget child;
  @override
  ConsumerState<_NotificationCoordinator> createState() =>
      _NotificationCoordinatorState();
}

class _NotificationCoordinatorState
    extends ConsumerState<_NotificationCoordinator> {
  WebSocketChannel? _channel;
  StreamSubscription<dynamic>? _subscription;
  Timer? _reconnect;
  Timer? _poll;
  Timer? _alertTimer;
  final Set<String> _seen = <String>{};
  final AudioPlayer _announcementPlayer = AudioPlayer();
  int _retry = 0;
  bool _connecting = false;
  bool _announcing = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _connect());
    _poll =
        Timer.periodic(const Duration(seconds: 60), (_) => _refreshCounts());
  }

  Future<void> _refreshCounts() async {
    try {
      await ref.read(apiClientProvider).listNotifications();
      ref.invalidate(notificationUnreadCountProvider);
    } catch (_) {}
  }

  Future<void> _connect() async {
    if (_connecting || !mounted || ref.read(authSessionProvider) == null) {
      return;
    }
    _connecting = true;
    try {
      await _subscription?.cancel();
      await _channel?.sink.close();
      final uri = await ref.read(apiClientProvider).createEventsWebSocketUri();
      final channel = WebSocketChannel.connect(uri);
      _channel = channel;
      await channel.ready.timeout(const Duration(seconds: 8));
      _retry = 0;
      await _refreshCounts();
      _subscription = channel.stream.listen(_onEvent,
          onError: (_) => _scheduleReconnect(),
          onDone: _scheduleReconnect,
          cancelOnError: true);
    } catch (_) {
      _scheduleReconnect();
    } finally {
      _connecting = false;
    }
  }

  void _scheduleReconnect() {
    if (!mounted ||
        ref.read(authSessionProvider) == null ||
        _reconnect?.isActive == true) {
      return;
    }
    final delay = [2, 5, 15, 30][_retry.clamp(0, 3).toInt()];
    _retry++;
    _reconnect = Timer(Duration(seconds: delay), _connect);
  }

  void _onEvent(dynamic raw) {
    try {
      final value = jsonDecode(raw as String);
      if (value is! Map ||
          value['type'] != 'new_notification' ||
          value['notification'] is! Map) {
        return;
      }
      final notification =
          Map<String, dynamic>.from(value['notification'] as Map);
      final id = notification['id'] as String?;
      if (id == null || !_seen.add(id)) return;
      if (_seen.length > 100) _seen.remove(_seen.first);
      ref.invalidate(notificationUnreadCountProvider);
      final current = ref.read(voiceStateProvider);
      if (current == VoiceState.idle || current == VoiceState.error) {
        ref.read(voiceStateProvider.notifier).state = VoiceState.alert;
        _alertTimer?.cancel();
        _alertTimer = Timer(const Duration(seconds: 5), () {
          if (mounted && ref.read(voiceStateProvider) == VoiceState.alert) {
            ref.read(voiceStateProvider.notifier).state = VoiceState.idle;
          }
        });
      }
      if (!mounted) return;
      final severity = '${notification['severity'] ?? 'info'}'.toLowerCase();
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        duration: const Duration(seconds: 7),
        content: Row(children: [
          Icon(
              severity == 'critical'
                  ? Icons.priority_high
                  : Icons.notifications_active_outlined,
              color: severity == 'critical'
                  ? InfinityColors.error
                  : InfinityColors.secondary),
          const SizedBox(width: 10),
          Expanded(
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                Text(notification['title'] as String? ?? 'Yeni bildirim',
                    style: const TextStyle(fontWeight: FontWeight.w600)),
                Text(notification['body'] as String? ?? '',
                    maxLines: 2, overflow: TextOverflow.ellipsis),
                Text(
                    '${notification['source_agent'] ?? 'Infinity AI'} · ${notification['integration_mode'] ?? 'LOCAL'}',
                    style: const TextStyle(
                        fontSize: 10, color: InfinityColors.muted)),
              ])),
        ]),
        action: SnackBarAction(
            label: 'Aç', onPressed: () => context.go('/notifications')),
      ));
      _announceGeneric();
    } catch (_) {}
  }

  Future<void> _announceGeneric() async {
    if (_announcing ||
        !ref.read(voiceNotificationsEnabledProvider) ||
        ref.read(voiceMutedProvider)) {
      return;
    }
    _announcing = true;
    try {
      final bytes = await ref
          .read(apiClientProvider)
          .synthesizeSpeech('Yeni bir Infinity AI bildiriminiz var.');
      await _announcementPlayer.play(BytesSource(bytes, mimeType: 'audio/wav'));
    } catch (_) {
      // Notification delivery remains visible when TTS is unavailable.
    } finally {
      _announcing = false;
    }
  }

  @override
  void dispose() {
    _poll?.cancel();
    _reconnect?.cancel();
    _alertTimer?.cancel();
    unawaited(_subscription?.cancel());
    unawaited(_channel?.sink.close());
    unawaited(_announcementPlayer.dispose());
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => widget.child;
}

class _NavEntry {
  const _NavEntry(this.label, this.route, this.icon, {this.roles})
      : section = null;
  final String label;
  final String route;
  final IconData icon;
  final Set<String>? roles;
  final String? section;
}

const _entries = <_NavEntry>[
  _NavEntry('Genel Bakış', '/overview', Icons.space_dashboard_outlined),
  _NavEntry('Infinity AI', '/assistant', Icons.auto_awesome_outlined),
  _NavEntry('Ajan Merkezi', '/agents', Icons.hub_outlined),
  _NavEntry('Müşteriler / CRM', '/crm', Icons.business_outlined),
  _NavEntry('ERP ve Satışlar', '/erp', Icons.inventory_2_outlined),
  _NavEntry('Mailler', '/mail', Icons.mark_email_unread_outlined),
  _NavEntry('Araç ve Konum', '/fleet', Icons.local_shipping_outlined,
      roles: {'EXECUTIVE', 'EXECUTIVE_ASSISTANT', 'SALES_DIRECTOR'}),
  _NavEntry('Raporlar', '/reports', Icons.assessment_outlined),
  _NavEntry('Hatırlatmalar', '/reminders', Icons.alarm_outlined),
  _NavEntry('Bildirimler', '/notifications', Icons.notifications_outlined),
  _NavEntry('Onay Merkezi', '/approvals', Icons.pending_actions_outlined),
  _NavEntry('Şirket Hafızası', '/knowledge', Icons.menu_book_outlined),
  _NavEntry('Demo Kontrolü', '/demo', Icons.tune_outlined,
      roles: {'EXECUTIVE'}),
  _NavEntry('Ayarlar', '/profile', Icons.settings_outlined),
];

List<_NavEntry> _visibleEntries(String role) => _entries
    .where((entry) => entry.roles == null || entry.roles!.contains(role))
    .toList();

class ExecutiveWebShell extends ConsumerWidget {
  const ExecutiveWebShell(
      {super.key, required this.child, required this.location});
  final Widget child;
  final String location;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final user = ref.watch(authSessionProvider)!.user;
    return Scaffold(
        body: Row(children: [
      _Sidebar(
          userName: user.fullName,
          role: user.roleLabel,
          selectedRoute: location,
          wide: true,
          entries: _visibleEntries(user.role)),
      Expanded(
          child: Column(children: [
        _ShellHeader(
            userName: user.fullName, role: user.roleLabel, location: location),
        Expanded(
            child: Padding(
                padding: const EdgeInsets.fromLTRB(24, 14, 24, 24),
                child: child)),
      ])),
      if (MediaQuery.sizeOf(context).width >= 1500)
        SizedBox(
            width: 84,
            child: _AssistantQuickRail(onTap: () => context.go('/assistant'))),
    ]));
  }
}

class DesktopApplicationShell extends ConsumerWidget {
  const DesktopApplicationShell(
      {super.key,
      required this.child,
      required this.location,
      required this.active});
  final Widget child;
  final String location;
  final bool active;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final user = ref.watch(authSessionProvider)!.user;
    final companion = ref.watch(companionModeProvider);
    if (companion) {
      return DesktopCompanionShell(
          onMute: () {
            final muted = !ref.read(voiceMutedProvider);
            ref.read(voiceMutedProvider.notifier).state = muted;
            unawaited(ref.read(localPreferencesProvider).setMuted(muted));
          },
          onExpand: () async {
            ref.read(companionModeProvider.notifier).state = false;
            context.go('/overview');
            await DesktopCapabilities.instance.setCompanionMode(false);
          },
          onNotifications: () => context.go('/notifications'),
          child: child);
    }
    return Scaffold(
        body: Row(children: [
      _Sidebar(
          userName: user.fullName,
          role: user.roleLabel,
          selectedRoute: location,
          wide: false,
          entries: _visibleEntries(user.role),
          onCompanion: active
              ? () async {
                  ref.read(companionModeProvider.notifier).state = true;
                  context.go('/assistant');
                  await DesktopCapabilities.instance.setCompanionMode(true);
                }
              : null),
      Expanded(
          child: Column(children: [
        _ShellHeader(
            userName: user.fullName, role: user.roleLabel, location: location),
        Expanded(
            child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 12, 20, 20),
                child: child)),
      ])),
    ]));
  }
}

class MobileAssistantShell extends ConsumerWidget {
  const MobileAssistantShell(
      {super.key, required this.child, required this.location});
  final Widget child;
  final String location;

  int get _index => switch (location) {
        '/reminders' => 1,
        '/crm' || '/erp' => 2,
        '/notifications' || '/approvals' => 3,
        '/profile' => 4,
        _ => 0,
      };

  @override
  Widget build(BuildContext context, WidgetRef ref) => Scaffold(
      body: child,
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (index) => context.go(switch (index) {
          0 => '/assistant',
          1 => '/reminders',
          2 => '/crm',
          3 => '/notifications',
          _ => '/profile'
        }),
        destinations: const [
          NavigationDestination(
              icon: Icon(Icons.auto_awesome_outlined), label: 'Asistan'),
          NavigationDestination(
              icon: Icon(Icons.task_alt_outlined), label: 'Görevler'),
          NavigationDestination(
              icon: Icon(Icons.business_outlined), label: 'Müşteriler'),
          NavigationDestination(
              icon: Icon(Icons.notifications_outlined), label: 'Bildirimler'),
          NavigationDestination(
              icon: Icon(Icons.person_outline), label: 'Profil'),
        ],
      ));
}

class DesktopCompanionShell extends ConsumerWidget {
  const DesktopCompanionShell(
      {super.key,
      required this.child,
      required this.onExpand,
      required this.onNotifications,
      required this.onMute});
  final Widget child;
  final VoidCallback onExpand;
  final VoidCallback onNotifications;
  final VoidCallback onMute;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(voiceStateProvider);
    final unread = ref.watch(notificationUnreadCountProvider).valueOrNull ?? 0;
    return Scaffold(
        body: SafeArea(
            child: Column(children: [
      Container(
          height: 60,
          padding: const EdgeInsets.symmetric(horizontal: 12),
          decoration: const BoxDecoration(
              color: InfinityColors.surface,
              border:
                  Border(bottom: BorderSide(color: InfinityColors.outline))),
          child: Row(children: [
            const InfinityLogo(size: 34),
            const SizedBox(width: 10),
            const Expanded(
                child: Text('Infinity AI',
                    style: TextStyle(fontWeight: FontWeight.w600))),
            IconButton(
                tooltip: 'Bildirimler',
                onPressed: onNotifications,
                icon: Badge(
                    isLabelVisible: unread > 0,
                    label: unread > 0 ? Text('$unread') : null,
                    child: const Icon(Icons.notifications_outlined))),
            IconButton(
                tooltip: 'Tam pencere',
                onPressed: onExpand,
                icon: const Icon(Icons.open_in_full)),
          ])),
      Container(
          height: 68,
          padding: const EdgeInsets.symmetric(horizontal: 14),
          child: Row(children: [
            InfinityAvatar(state: state, size: 50),
            const SizedBox(width: 10),
            Expanded(
                child: Text(voiceStateLabel(state),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: Theme.of(context).textTheme.bodySmall)),
            IconButton(
                tooltip:
                    ref.watch(voiceMutedProvider) ? 'Sesi aç' : 'Sesi kapat',
                onPressed: onMute,
                icon: Icon(ref.watch(voiceMutedProvider)
                    ? Icons.volume_off
                    : Icons.volume_up)),
          ])),
      Expanded(child: ClipRect(child: child)),
    ])));
  }
}

class _Sidebar extends StatelessWidget {
  const _Sidebar(
      {required this.userName,
      required this.role,
      required this.selectedRoute,
      required this.wide,
      required this.entries,
      this.onCompanion});
  final String userName;
  final String role;
  final String selectedRoute;
  final bool wide;
  final List<_NavEntry> entries;
  final VoidCallback? onCompanion;

  @override
  Widget build(BuildContext context) => Container(
      width: wide ? 238 : 78,
      decoration: const BoxDecoration(
          color: InfinityColors.surface,
          border: Border(right: BorderSide(color: InfinityColors.outline))),
      child: Column(children: [
        Padding(
            padding: EdgeInsets.all(wide ? 20 : 16),
            child: InfinityLogo(size: 36, showWordmark: wide)),
        if (wide)
          Padding(
              padding: const EdgeInsets.fromLTRB(18, 6, 18, 18),
              child: Align(
                  alignment: Alignment.centerLeft,
                  child: Text('YÖNETİM ÇALIŞMA ALANI',
                      style: Theme.of(context).textTheme.labelSmall?.copyWith(
                          color: InfinityColors.muted, letterSpacing: .8)))),
        Expanded(
            child: ListView(
                padding: EdgeInsets.symmetric(horizontal: wide ? 10 : 8),
                children: [
              for (final entry in entries)
                Tooltip(
                    message: entry.label,
                    child: _NavButton(
                        entry: entry,
                        selected: _selected(entry.route),
                        wide: wide))
            ])),
        if (onCompanion != null)
          Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: IconButton(
                  tooltip: 'Asistan modu',
                  onPressed: onCompanion,
                  icon: const Icon(Icons.picture_in_picture_alt_outlined))),
        if (wide)
          Padding(
              padding: const EdgeInsets.all(14),
              child: Row(children: [
                CircleAvatar(
                    radius: 16,
                    backgroundColor: InfinityColors.elevated,
                    child: Text(userName.isNotEmpty
                        ? userName.substring(0, 1).toUpperCase()
                        : '∞')),
                const SizedBox(width: 10),
                Expanded(
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                      Text(userName,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                              fontSize: 12, fontWeight: FontWeight.w600)),
                      Text(role, style: Theme.of(context).textTheme.bodySmall)
                    ])),
              ])),
      ]));

  bool _selected(String route) =>
      selectedRoute == route ||
      (route != '/overview' && selectedRoute.startsWith('$route/'));
}

class _NavButton extends StatelessWidget {
  const _NavButton(
      {required this.entry, required this.selected, required this.wide});
  final _NavEntry entry;
  final bool selected;
  final bool wide;

  @override
  Widget build(BuildContext context) {
    final color = selected ? InfinityColors.primary : InfinityColors.muted;
    return Padding(
        padding: const EdgeInsets.symmetric(vertical: 2),
        child: Material(
            color: selected
                ? InfinityColors.primary.withValues(alpha: .13)
                : Colors.transparent,
            borderRadius: BorderRadius.circular(12),
            child: InkWell(
                onTap: () => context.go(entry.route),
                borderRadius: BorderRadius.circular(12),
                child: SizedBox(
                    height: 44,
                    child: Row(
                        mainAxisAlignment: wide
                            ? MainAxisAlignment.start
                            : MainAxisAlignment.center,
                        children: [
                          if (wide) const SizedBox(width: 13),
                          Icon(entry.icon, size: 19, color: color),
                          if (wide) ...[
                            const SizedBox(width: 12),
                            Expanded(
                                child: Text(entry.label,
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: TextStyle(
                                        color: color,
                                        fontSize: 12,
                                        fontWeight: selected
                                            ? FontWeight.w600
                                            : FontWeight.w400)))
                          ]
                        ])))));
  }
}

class _ShellHeader extends ConsumerWidget {
  const _ShellHeader(
      {required this.userName, required this.role, required this.location});
  final String userName;
  final String role;
  final String location;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final unread = ref.watch(notificationUnreadCountProvider).valueOrNull ?? 0;
    final state = ref.watch(voiceStateProvider);
    return Container(
        height: 68,
        padding: const EdgeInsets.symmetric(horizontal: 22),
        decoration: const BoxDecoration(
            border: Border(bottom: BorderSide(color: InfinityColors.outline))),
        child: Row(children: [
          Text(_pageTitle(location),
              style: Theme.of(context).textTheme.titleLarge),
          const Spacer(),
          const StatePill(
              label: 'Yerel demo',
              color: InfinityColors.secondary,
              icon: Icons.shield_outlined),
          const SizedBox(width: 12),
          Tooltip(
              message: voiceStateLabel(state),
              child: InfinityAvatar(state: state, size: 40)),
          const SizedBox(width: 12),
          IconButton(
              tooltip: 'Bildirimler',
              onPressed: () => context.go('/notifications'),
              icon: Badge(
                  isLabelVisible: unread > 0,
                  label: unread > 0 ? Text('$unread') : null,
                  child: const Icon(Icons.notifications_outlined))),
          const SizedBox(width: 8),
          Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Text(userName,
                    style: const TextStyle(
                        fontSize: 12, fontWeight: FontWeight.w600)),
                Text(role, style: Theme.of(context).textTheme.bodySmall)
              ]),
        ]));
  }
}

class _AssistantQuickRail extends StatelessWidget {
  const _AssistantQuickRail({required this.onTap});
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Center(
          child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
        InfinityAvatar(state: VoiceState.idle, size: 54, onTap: onTap),
        const SizedBox(height: 12),
        FilledButton.tonalIcon(
            onPressed: onTap,
            icon: const Icon(Icons.chat_bubble_outline),
            label: const Text('Asistan'))
      ]));
}

String _pageTitle(String path) => _entries
    .firstWhere((entry) => entry.route == path, orElse: () => _entries[0])
    .label;
