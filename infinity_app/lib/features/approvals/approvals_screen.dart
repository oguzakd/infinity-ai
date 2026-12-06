import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/network/api_client.dart';
import '../../core/design/components.dart';
import '../../core/design/design_tokens.dart';

class ApprovalCard extends StatelessWidget {
  const ApprovalCard(
      {super.key,
      required this.action,
      required this.onApprove,
      required this.onReject,
      this.busy = false});
  final Map<String, dynamic> action;
  final VoidCallback onApprove;
  final VoidCallback onReject;
  final bool busy;

  @override
  Widget build(BuildContext context) {
    final preview =
        Map<String, dynamic>.from(action['preview'] as Map? ?? const {});
    final customerName = preview['customer_name'] as String? ??
        preview['customer_id'] as String? ??
        preview['recipient'] as String? ??
        preview['recipient_label'] as String? ??
        preview['title'] as String? ??
        'İşlem';
    final subject = preview['subject'] as String? ??
        preview['title'] as String? ??
        preview['body'] as String? ??
        'İşlem ayrıntısı';
    final type = preview['activity_type'] as String? ?? 'etkinlik';
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            const Icon(Icons.pending_actions, color: Color(0xFF9B87FF)),
            const SizedBox(width: 10),
            Expanded(
                child: Text(customerName,
                    style: Theme.of(context).textTheme.titleMedium)),
            StatePill(
                label: _stateLabel(action),
                color: _stateColor(action),
                icon: Icons.pending_actions),
          ]),
          const SizedBox(height: 10),
          Text('${action['tool_identifier'] ?? type} · $subject',
              maxLines: 5, overflow: TextOverflow.ellipsis),
          if (preview['description'] is String &&
              (preview['description'] as String).isNotEmpty) ...[
            const SizedBox(height: 6),
            Text(preview['description'] as String,
                style: const TextStyle(color: Color(0xFFB8BCD8))),
          ],
          const SizedBox(height: 12),
          Text(
              preview['integration_mode'] as String? ??
                  'SIMULATED · database backed',
              style: const TextStyle(fontSize: 10, color: Color(0xFF62D8C4))),
          if (preview['attachment'] is Map) ...[
            const SizedBox(height: 8),
            Text(
                'Rapor eki: ${(preview['attachment'] as Map)['filename'] ?? 'Rapor'}',
                style: const TextStyle(
                    fontSize: 12, color: InfinityColors.secondary)),
          ],
          if (action['expires_at'] is String) ...[
            const SizedBox(height: 6),
            Text('Son onay: ${action['expires_at']}',
                style: Theme.of(context).textTheme.bodySmall),
          ],
          const SizedBox(height: 8),
          Text(
              preview['notice'] as String? ??
                  'Onay verilene kadar CRM kaydı oluşturulmaz.',
              style: const TextStyle(fontSize: 12, color: Color(0xFFAAAED0))),
          const SizedBox(height: 14),
          if ((action['approval_status'] ?? 'pending') == 'pending')
            Wrap(spacing: 10, children: [
              FilledButton.icon(
                  onPressed: busy ? null : onApprove,
                  icon: busy
                      ? const SizedBox(
                          width: 16,
                          height: 16,
                          child: CircularProgressIndicator(strokeWidth: 2))
                      : const Icon(Icons.check),
                  label: const Text('Onayla ve kaydet')),
              OutlinedButton.icon(
                  onPressed: busy ? null : onReject,
                  icon: const Icon(Icons.close),
                  label: const Text('Reddet')),
            ])
          else
            Text(
                'Yürütme durumu: ${action['execution_status'] ?? action['approval_status'] ?? 'bilinmiyor'}',
                style: Theme.of(context).textTheme.bodySmall),
        ]),
      ),
    );
  }

  String _stateLabel(Map<String, dynamic> value) =>
      switch (value['approval_status']) {
        'pending' => 'Onay bekliyor',
        'approved' => 'Onaylandı',
        'executed' => 'Tamamlandı',
        'rejected' => 'Reddedildi',
        'expired' => 'Süresi doldu',
        _ => 'Durum bilinmiyor'
      };
  Color _stateColor(Map<String, dynamic> value) =>
      switch (value['approval_status']) {
        'pending' => InfinityColors.warning,
        'executed' => InfinityColors.success,
        'rejected' || 'expired' => InfinityColors.error,
        _ => InfinityColors.secondary
      };
}

class ApprovalsScreen extends ConsumerStatefulWidget {
  const ApprovalsScreen({super.key});
  @override
  ConsumerState<ApprovalsScreen> createState() => _ApprovalsScreenState();
}

class _ApprovalsScreenState extends ConsumerState<ApprovalsScreen> {
  List<Map<String, dynamic>> _actions = const [];
  bool _loading = true;
  String? _error;
  String? _busyId;
  bool _showHistory = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final actions = await ref
          .read(apiClientProvider)
          .listPendingActions(includeCompleted: true);
      if (mounted) {
        setState(() {
          _actions = actions;
          _loading = false;
          _error = null;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = 'Onay istekleri yüklenemedi.';
        });
      }
    }
  }

  Future<void> _act(String id, bool approve) async {
    setState(() => _busyId = id);
    try {
      final api = ref.read(apiClientProvider);
      Map<String, dynamic> result;
      if (approve) {
        result = await api.approveAction(id);
      } else {
        result = await api.rejectAction(id);
      }
      if (mounted) {
        setState(() => _busyId = null);
        await _load();
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(SnackBar(
              content: Text(result['message'] as String? ??
                  (approve ? 'İşlem tamamlandı.' : 'İşlem reddedildi.'))));
        }
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _busyId = null;
          _error =
              'İşlem tamamlanamadı. Yetkiyi ve işlem süresini kontrol edin.';
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Onay Merkezi'), actions: [
          IconButton(
              tooltip: 'Yenile',
              onPressed: _load,
              icon: const Icon(Icons.refresh))
        ]),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : _error != null && _actions.isEmpty
                ? Center(child: Text(_error!))
                : Column(children: [
                    Padding(
                        padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
                        child: SegmentedButton<bool>(
                            segments: const [
                              ButtonSegment(
                                  value: false, label: Text('Bekleyenler')),
                              ButtonSegment(value: true, label: Text('Geçmiş'))
                            ],
                            selected: {
                              _showHistory
                            },
                            onSelectionChanged: (value) =>
                                setState(() => _showHistory = value.first))),
                    Expanded(
                        child: _filtered.isEmpty
                            ? EmptyState(
                                title: _showHistory
                                    ? 'Tamamlanmış işlem yok'
                                    : 'Bekleyen onay yok',
                                detail:
                                    'Durumlar backend onay kayıtlarından yüklenir.')
                            : Center(
                                child: ConstrainedBox(
                                    constraints:
                                        const BoxConstraints(maxWidth: 900),
                                    child: ListView(
                                        padding: const EdgeInsets.all(16),
                                        children: [
                                          if (_error != null)
                                            Padding(
                                                padding: const EdgeInsets.only(
                                                    bottom: 12),
                                                child: Text(_error!)),
                                          for (final action in _filtered)
                                            ApprovalCard(
                                              key: ValueKey(action['id']),
                                              action: action,
                                              busy: _busyId == action['id'],
                                              onApprove: () => _act(
                                                  action['id'] as String, true),
                                              onReject: () => _act(
                                                  action['id'] as String,
                                                  false),
                                            ),
                                        ])))),
                  ]),
      );

  List<Map<String, dynamic>> get _filtered => _actions
      .where((action) => _showHistory
          ? action['approval_status'] != 'pending'
          : action['approval_status'] == 'pending')
      .toList();
}
