import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/design/components.dart';
import '../../core/design/design_tokens.dart';
import '../../core/network/api_client.dart';

class MailScreen extends ConsumerStatefulWidget {
  const MailScreen({super.key});
  @override
  ConsumerState<MailScreen> createState() => _MailScreenState();
}

class _MailScreenState extends ConsumerState<MailScreen> {
  late Future<List<Map<String, dynamic>>> _threads;
  @override
  void initState() {
    super.initState();
    _load();
  }

  void _load() => _threads = ref.read(apiClientProvider).listUnansweredMail();

  Future<void> _reply(Map<String, dynamic> row) async {
    final body = TextEditingController();
    String? reportId;
    bool loading = false;
    final reports = await ref.read(apiClientProvider).listReports();
    if (!mounted) return;
    await showDialog<void>(
        context: context,
        builder: (dialogContext) => StatefulBuilder(
              builder: (context, setDialog) => AlertDialog(
                title: const Text('Yanıt taslağı'),
                content: SizedBox(
                    width: 520,
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                      Text(
                          '${row['subject'] ?? 'E-posta'} · ${row['customer_name'] ?? 'Müşteri'}',
                          style: Theme.of(context).textTheme.bodySmall),
                      const SizedBox(height: 12),
                      TextField(
                          controller: body,
                          minLines: 4,
                          maxLines: 8,
                          decoration:
                              const InputDecoration(labelText: 'Yanıt metni')),
                      const SizedBox(height: 10),
                      DropdownButtonFormField<String?>(
                          initialValue: reportId,
                          decoration: const InputDecoration(
                              labelText: 'Rapor eki (isteğe bağlı)'),
                          items: [
                            const DropdownMenuItem<String?>(
                                value: null, child: Text('Ek yok')),
                            for (final report in reports)
                              DropdownMenuItem<String?>(
                                  value: report['id'] as String?,
                                  child: Text(
                                      report['title'] as String? ?? 'Rapor'))
                          ],
                          onChanged: loading
                              ? null
                              : (value) => setDialog(() => reportId = value)),
                      const SizedBox(height: 8),
                      const Text(
                          'Onay sonrası yalnızca yerel simüle outbox kaydı oluşur. Dış e-posta gönderilmez.',
                          style: TextStyle(
                              fontSize: 11, color: InfinityColors.warning)),
                    ])),
                actions: [
                  TextButton(
                      onPressed: loading ? null : () => Navigator.pop(context),
                      child: const Text('Vazgeç')),
                  FilledButton.icon(
                      onPressed: loading
                          ? null
                          : () async {
                              setDialog(() => loading = true);
                              try {
                                await ref
                                    .read(apiClientProvider)
                                    .prepareMailReply(
                                        row['thread_id'] as String,
                                        body.text.trim(),
                                        reportId: reportId);
                                if (context.mounted) Navigator.pop(context);
                                if (mounted) {
                                  ScaffoldMessenger.of(this.context)
                                      .showSnackBar(const SnackBar(
                                          content: Text(
                                              'Taslak onay merkezine eklendi.')));
                                  this.context.go('/approvals');
                                }
                              } catch (_) {
                                setDialog(() => loading = false);
                                if (context.mounted) {
                                  ScaffoldMessenger.of(context).showSnackBar(
                                      const SnackBar(
                                          content: Text(
                                              'Taslak hazırlanamadı. Erişim ve metni kontrol edin.')));
                                }
                              }
                            },
                      icon: loading
                          ? const SizedBox(
                              width: 14,
                              height: 14,
                              child: CircularProgressIndicator(strokeWidth: 2))
                          : const Icon(Icons.pending_actions),
                      label: const Text('Onay için hazırla'))
                ],
              ),
            ));
    body.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
      appBar: AppBar(title: const Text('Mailler'), actions: [
        IconButton(
            tooltip: 'Yenile',
            onPressed: () => setState(_load),
            icon: const Icon(Icons.refresh))
      ]),
      body: FutureBuilder<List<Map<String, dynamic>>>(
          future: _threads,
          builder: (context, snapshot) {
            if (snapshot.connectionState == ConnectionState.waiting) {
              return const LoadingState();
            }
            if (snapshot.hasError) {
              return const EmptyState(
                  title: 'E-posta kayıtları yüklenemedi',
                  icon: Icons.cloud_off_outlined);
            }
            final rows = snapshot.data ?? const [];
            if (rows.isEmpty) {
              return const EmptyState(
                  title: 'Yanıtsız e-posta yok',
                  detail:
                      'Bu kullanıcı kapsamındaki simüle thread kayıtları gösterilir.',
                  icon: Icons.mark_email_read_outlined);
            }
            return ListView(padding: const EdgeInsets.all(18), children: [
              const StatePill(
                  label: 'SIMULATED MAIL · YALNIZCA YEREL KAYIT',
                  color: InfinityColors.warning,
                  icon: Icons.science_outlined),
              const SizedBox(height: 12),
              for (final row in rows)
                Card(
                    child: Padding(
                        padding: const EdgeInsets.all(14),
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(children: [
                                Expanded(
                                    child: Text(
                                        row['subject'] as String? ?? 'Konu yok',
                                        style: Theme.of(context)
                                            .textTheme
                                            .titleMedium)),
                                Text(row['status'] as String? ?? 'unanswered',
                                    style: const TextStyle(
                                        color: InfinityColors.warning,
                                        fontSize: 11))
                              ]),
                              const SizedBox(height: 5),
                              Text(
                                  '${row['customer_name'] ?? 'Müşteri'} · ${row['customer_id'] ?? ''}',
                                  style: Theme.of(context).textTheme.bodySmall),
                              const SizedBox(height: 10),
                              Text(row['snippet'] as String? ?? '',
                                  maxLines: 3, overflow: TextOverflow.ellipsis),
                              const SizedBox(height: 10),
                              Align(
                                  alignment: Alignment.centerRight,
                                  child: FilledButton.tonalIcon(
                                      onPressed: () => _reply(row),
                                      icon: const Icon(Icons.reply_outlined),
                                      label: const Text('Yanıt taslağı'))),
                            ]))),
            ]);
          }));
}
