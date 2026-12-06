import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/network/api_client.dart';

class AgentDirectoryScreen extends ConsumerStatefulWidget {
  const AgentDirectoryScreen({super.key});
  @override
  ConsumerState<AgentDirectoryScreen> createState() =>
      _AgentDirectoryScreenState();
}

class _AgentDirectoryScreenState extends ConsumerState<AgentDirectoryScreen> {
  late Future<List<Map<String, dynamic>>> _agents;
  late Future<List<Map<String, dynamic>>> _executions;

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  void _refresh() {
    _agents = ref.read(apiClientProvider).listAgents();
    _executions = ref.read(apiClientProvider).listAgentExecutions();
  }

  String _capability(String value) => switch (value) {
        'ready' => 'Hazır',
        'partial' => 'Kısmi',
        _ => 'Henüz uygulanmadı',
      };

  String _mode(String value) => switch (value) {
        'SIMULATED' => 'Simüle',
        'REAL' => 'Gerçek bağlantı',
        'LOCAL' => 'Yerel',
        'DISABLED' => 'Devre dışı',
        _ => 'Yapılandırılmadı',
      };

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Agent kataloğu'), actions: [
          IconButton(
              tooltip: 'Yenile',
              onPressed: () => setState(_refresh),
              icon: const Icon(Icons.refresh)),
        ]),
        body: RefreshIndicator(
          onRefresh: () async => setState(_refresh),
          child: ListView(padding: const EdgeInsets.all(16), children: [
            const Text(
                'Agent durumları backend capability kayıtlarından okunur. Uygulanmayan bağlantılar çalışır olarak gösterilmez.',
                style: TextStyle(color: Color(0xFFB7B9D6))),
            const SizedBox(height: 12),
            FutureBuilder<List<Map<String, dynamic>>>(
              future: _agents,
              builder: (context, snapshot) {
                if (snapshot.connectionState == ConnectionState.waiting) {
                  return const Center(
                      child: Padding(
                          padding: EdgeInsets.all(24),
                          child: CircularProgressIndicator()));
                }
                if (snapshot.hasError) {
                  return const _AgentMessage(
                      'Agent listesi yüklenemedi. Oturum ve API bağlantısını kontrol edin.');
                }
                final agents = snapshot.data ?? const [];
                if (agents.isEmpty) {
                  return const _AgentMessage('Agent kaydı bulunamadı.');
                }
                return Column(children: [
                  for (final agent in agents)
                    Card(
                        child: Padding(
                            padding: const EdgeInsets.all(14),
                            child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(children: [
                                    Expanded(
                                        child: Text(
                                            agent['display_name'] as String? ??
                                                '',
                                            style: Theme.of(context)
                                                .textTheme
                                                .titleMedium)),
                                    Chip(
                                        label: Text(_capability(
                                            agent['capability_status']
                                                    as String? ??
                                                '')))
                                  ]),
                                  Text(agent['description'] as String? ?? ''),
                                  const SizedBox(height: 8),
                                  Wrap(spacing: 8, runSpacing: 4, children: [
                                    Chip(
                                        avatar: const Icon(Icons.hub_outlined,
                                            size: 16),
                                        label: Text(_mode(
                                            agent['integration_mode']
                                                    as String? ??
                                                ''))),
                                    Chip(
                                        avatar: const Icon(
                                            Icons.play_circle_outline,
                                            size: 16),
                                        label: Text(
                                            '${agent['execution_count'] ?? 0} gerçek kayıt')),
                                  ]),
                                  if ((agent['tools'] as List<dynamic>? ??
                                          const [])
                                      .isNotEmpty)
                                    Text(
                                        (agent['tools'] as List<dynamic>)
                                            .join(' · '),
                                        style: const TextStyle(
                                            fontSize: 11,
                                            color: Color(0xFFB7B9D6))),
                                ]))),
                ]);
              },
            ),
            const SizedBox(height: 16),
            Text('Son gerçek çalıştırmalar',
                style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 8),
            FutureBuilder<List<Map<String, dynamic>>>(
              future: _executions,
              builder: (context, snapshot) {
                if (snapshot.connectionState == ConnectionState.waiting) {
                  return const LinearProgressIndicator();
                }
                if (snapshot.hasError) {
                  return const _AgentMessage('Çalıştırma geçmişi alınamadı.');
                }
                final rows = snapshot.data ?? const [];
                if (rows.isEmpty) {
                  return const _AgentMessage(
                      'Bu oturumda henüz agent çalıştırması yok.');
                }
                return Column(children: [
                  for (final row in rows.take(20))
                    ListTile(
                        dense: true,
                        leading: const Icon(Icons.bolt_outlined),
                        title: Text(
                            '${row['agent_identifier']} · ${row['status']}'),
                        subtitle: Text(
                            '${row['provider'] ?? 'sağlayıcı yok'} · ${row['model'] ?? row['integration_mode']}'),
                        trailing: Text(
                            '${(row['tools'] as List<dynamic>? ?? const []).length} araç'))
                ]);
              },
            ),
          ]),
        ),
      );
}

class _AgentMessage extends StatelessWidget {
  const _AgentMessage(this.text);
  final String text;
  @override
  Widget build(BuildContext context) => Padding(
      padding: const EdgeInsets.all(18),
      child: Text(text,
          textAlign: TextAlign.center,
          style: const TextStyle(color: Color(0xFFB7B9D6))));
}
