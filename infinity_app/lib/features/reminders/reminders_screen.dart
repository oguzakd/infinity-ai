import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/network/api_client.dart';

class RemindersScreen extends ConsumerStatefulWidget {
  const RemindersScreen({super.key});
  @override
  ConsumerState<RemindersScreen> createState() => _RemindersScreenState();
}

class _RemindersScreenState extends ConsumerState<RemindersScreen> {
  late Future<List<Map<String, dynamic>>> _items;

  @override
  void initState() {
    super.initState();
    _items = ref.read(apiClientProvider).listReminders();
  }

  void _refresh() =>
      setState(() => _items = ref.read(apiClientProvider).listReminders());

  Future<void> _prepare() async {
    final title = TextEditingController();
    DateTime dueAt = DateTime.now().add(const Duration(hours: 1));
    final result = await showDialog<bool>(
        context: context,
        builder: (dialogContext) => StatefulBuilder(
              builder: (context, update) => AlertDialog(
                title: const Text('Hatırlatma hazırla'),
                content: Column(mainAxisSize: MainAxisSize.min, children: [
                  TextField(
                      controller: title,
                      autofocus: true,
                      maxLength: 180,
                      decoration: const InputDecoration(labelText: 'Başlık')),
                  const SizedBox(height: 8),
                  OutlinedButton.icon(
                    icon: const Icon(Icons.schedule),
                    label: Text(
                        '${MaterialLocalizations.of(context).formatMediumDate(dueAt)} · ${TimeOfDay.fromDateTime(dueAt).format(context)}'),
                    onPressed: () async {
                      final date = await showDatePicker(
                          context: context,
                          initialDate: dueAt,
                          firstDate: DateTime.now(),
                          lastDate:
                              DateTime.now().add(const Duration(days: 3650)));
                      if (date == null || !context.mounted) return;
                      final time = await showTimePicker(
                          context: context,
                          initialTime: TimeOfDay.fromDateTime(dueAt));
                      if (time != null) {
                        update(() => dueAt = DateTime(date.year, date.month,
                            date.day, time.hour, time.minute));
                      }
                    },
                  ),
                ]),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(dialogContext, false),
                      child: const Text('Vazgeç')),
                  FilledButton(
                      onPressed: () => Navigator.pop(dialogContext, true),
                      child: const Text('Onaya gönder')),
                ],
              ),
            ));
    if (result != true || title.text.trim().length < 2 || !mounted) return;
    try {
      await ref
          .read(apiClientProvider)
          .prepareReminder(title.text.trim(), dueAt);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
        content:
            Text('Hatırlatma hazırlandı. Onay merkezinde inceleyebilirsiniz.'),
      ));
      _refresh();
      context.push('/approvals');
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text(
              'Hatırlatma hazırlanamadı. Bilgileri ve yetkinizi kontrol edin.'),
        ));
      }
    }
  }

  Future<void> _complete(String id) async {
    try {
      await ref.read(apiClientProvider).completeReminder(id);
      _refresh();
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Hatırlatma tamamlanamadı.'),
        ));
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Hatırlatmalar'), actions: [
          IconButton(
              tooltip: 'Yeni hatırlatma',
              onPressed: _prepare,
              icon: const Icon(Icons.add_alarm)),
        ]),
        body: Center(
            child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 820),
          child: FutureBuilder<List<Map<String, dynamic>>>(
            future: _items,
            builder: (context, snapshot) {
              if (snapshot.connectionState == ConnectionState.waiting) {
                return const Center(child: CircularProgressIndicator());
              }
              if (snapshot.hasError) {
                return Center(
                    child: TextButton.icon(
                        onPressed: _refresh,
                        icon: const Icon(Icons.refresh),
                        label: const Text('Liste yüklenemedi. Yeniden dene')));
              }
              final rows = snapshot.data ?? const [];
              if (rows.isEmpty) {
                return Center(
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                  const Text('Henüz açık hatırlatma yok.'),
                  const SizedBox(height: 12),
                  FilledButton.icon(
                      onPressed: _prepare,
                      icon: const Icon(Icons.add),
                      label: const Text('Hatırlatma oluştur')),
                ]));
              }
              return ListView(children: [
                for (final row in rows)
                  Card(
                      margin: const EdgeInsets.fromLTRB(16, 8, 16, 0),
                      child: ListTile(
                        leading: Icon(row['status'] == 'notified'
                            ? Icons.notifications_active_outlined
                            : Icons.alarm_outlined),
                        title: Text(row['title'] as String? ?? 'Hatırlatma'),
                        subtitle: Text(
                            '${row['due_at'] ?? ''} · ${row['status'] ?? ''}'),
                        trailing: IconButton(
                            tooltip: 'Tamamlandı olarak işaretle',
                            onPressed: () => _complete(row['id'] as String),
                            icon: const Icon(Icons.check_circle_outline)),
                      )),
              ]);
            },
          ),
        )),
        floatingActionButton: FloatingActionButton.extended(
            onPressed: _prepare,
            icon: const Icon(Icons.add_alarm),
            label: const Text('Yeni hatırlatma')),
      );
}
