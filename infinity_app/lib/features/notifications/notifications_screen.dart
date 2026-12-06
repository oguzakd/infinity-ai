import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../../core/network/api_client.dart';

final notificationUnreadCountProvider = FutureProvider<int>((ref) async {
  final result =
      await ref.watch(apiClientProvider).listNotifications(unreadOnly: true);
  return result['unread_count'] as int? ?? 0;
});

class NotificationsScreen extends ConsumerStatefulWidget {
  const NotificationsScreen({super.key});
  @override
  ConsumerState<NotificationsScreen> createState() =>
      _NotificationsScreenState();
}

class _NotificationsScreenState extends ConsumerState<NotificationsScreen> {
  List<Map<String, dynamic>> _rows = const [];
  bool _loading = true;
  bool _connected = false;
  String? _error;
  WebSocketChannel? _channel;
  StreamSubscription<dynamic>? _subscription;
  Timer? _reconnectTimer;
  int _retryCount = 0;
  bool _stopped = false;

  @override
  void initState() {
    super.initState();
    unawaited(_load());
    unawaited(_connect());
  }

  @override
  void dispose() {
    _stopped = true;
    _reconnectTimer?.cancel();
    unawaited(_subscription?.cancel());
    unawaited(_channel?.sink.close());
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final response = await ref.read(apiClientProvider).listNotifications();
      if (!mounted) return;
      setState(() {
        _rows = (response['notifications'] as List<dynamic>? ?? const [])
            .whereType<Map>()
            .map((row) => Map<String, dynamic>.from(row))
            .toList();
        _loading = false;
        _error = null;
      });
      ref.invalidate(notificationUnreadCountProvider);
    } catch (_) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = 'Bildirimler alınamadı. Bağlantıyı kontrol edin.';
        });
      }
    }
  }

  Future<void> _connect() async {
    if (_stopped) return;
    try {
      final uri = await ref.read(apiClientProvider).createEventsWebSocketUri();
      if (_stopped) return;
      final channel = WebSocketChannel.connect(uri);
      _channel = channel;
      await channel.ready;
      if (!mounted) return;
      setState(() {
        _connected = true;
        _retryCount = 0;
      });
      _subscription = channel.stream.listen((event) {
        try {
          final decoded = jsonDecode(event as String) as Map<String, dynamic>;
          if (decoded['type'] == 'new_notification') {
            unawaited(_load());
          }
        } catch (_) {
          // Ignore malformed event payloads; persisted state is fetched on reconnect.
        }
      }, onError: (_) => _scheduleReconnect(), onDone: _scheduleReconnect);
    } catch (_) {
      _scheduleReconnect();
    }
  }

  void _scheduleReconnect() {
    if (_stopped) return;
    if (mounted) setState(() => _connected = false);
    _reconnectTimer?.cancel();
    _retryCount++;
    final seconds = _retryCount < 5 ? (1 << (_retryCount - 1)) : 30;
    _reconnectTimer = Timer(Duration(seconds: seconds), () {
      unawaited(_load());
      unawaited(_connect());
    });
  }

  Future<void> _markRead(Map<String, dynamic> item) async {
    final id = item['id'] as String?;
    if (id == null) return;
    try {
      await ref.read(apiClientProvider).markNotificationRead(id);
      await _load();
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Bildirim güncellenemedi.')));
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Bildirimler'), actions: [
          Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: Center(
                  child: Row(children: [
                Icon(_connected ? Icons.wifi : Icons.wifi_off,
                    size: 16,
                    color: _connected
                        ? Colors.lightGreenAccent
                        : Colors.orangeAccent),
                const SizedBox(width: 6),
                Text(_connected ? 'Canlı' : 'Yeniden bağlanıyor',
                    style: const TextStyle(fontSize: 12))
              ]))),
          IconButton(
              tooltip: 'Yenile',
              onPressed: _load,
              icon: const Icon(Icons.refresh)),
        ]),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : _error != null
                ? Center(
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                    Text(_error!),
                    TextButton(
                        onPressed: _load, child: const Text('Tekrar dene'))
                  ]))
                : _rows.isEmpty
                    ? const Center(child: Text('Henüz bildiriminiz yok.'))
                    : RefreshIndicator(
                        onRefresh: _load,
                        child: ListView.builder(
                          padding: const EdgeInsets.all(12),
                          itemCount: _rows.length,
                          itemBuilder: (context, index) {
                            final row = _rows[index];
                            final read = row['is_read'] == true;
                            return Card(
                                child: ListTile(
                              leading: Icon(
                                  read
                                      ? Icons.notifications_none
                                      : Icons.notifications_active_outlined,
                                  color: read ? null : const Color(0xFFBDAEFF)),
                              title: Text(row['title'] as String? ?? 'Bildirim',
                                  style: TextStyle(
                                      fontWeight: read
                                          ? FontWeight.normal
                                          : FontWeight.w600)),
                              subtitle: Text(
                                  '${row['body'] ?? ''}\n${row['source_agent'] ?? ''} · ${row['integration_mode'] ?? 'SIMULATED'}'),
                              isThreeLine: true,
                              trailing: read
                                  ? null
                                  : IconButton(
                                      tooltip: 'Okundu işaretle',
                                      onPressed: () => _markRead(row),
                                      icon: const Icon(Icons.done)),
                            ));
                          },
                        )),
      );
}
