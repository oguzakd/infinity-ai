import 'dart:async';
import 'dart:typed_data';
import 'package:flutter/services.dart';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:audioplayers/audioplayers.dart';
import 'package:record/record.dart';
import 'package:flutter_markdown_plus/flutter_markdown_plus.dart';

import '../../core/auth/auth_state.dart';
import '../../core/network/api_client.dart';
import '../../core/settings/local_preferences.dart';
import '../notifications/notifications_screen.dart';
import '../voice/avatar_controller.dart';
import '../voice/voice_state.dart';

class ChatEntry {
  const ChatEntry(this.text,
      {required this.fromAssistant,
      this.provider,
      this.executionId,
      this.toolCount = 0,
      this.selectedAgents = const [],
      this.integrationMode});
  final String text;
  final bool fromAssistant;
  final String? provider;
  final String? executionId;
  final int toolCount;
  final List<String> selectedAgents;
  final String? integrationMode;
}

final chatMessagesProvider = StateProvider<List<ChatEntry>>((ref) => const []);
final chatBusyProvider = StateProvider<bool>((ref) => false);
final chatErrorProvider = StateProvider<String?>((ref) => null);

class ChatScreen extends ConsumerStatefulWidget {
  const ChatScreen({super.key, this.initialMessage});
  final String? initialMessage;
  @override
  ConsumerState<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends ConsumerState<ChatScreen> {
  final _controller = TextEditingController();
  final _scrollController = ScrollController();
  List<Map<String, dynamic>> _conversations = const [];
  String? _conversationId;
  bool _historyLoading = false;
  late final AudioRecorder _recorder;
  final AudioPlayer _audioPlayer = AudioPlayer();
  StreamSubscription<Uint8List>? _recordSubscription;
  StreamSubscription<void>? _playbackSubscription;
  Timer? _recordTimer;
  DateTime? _recordStartedAt;
  final List<Uint8List> _pcmChunks = [];
  int _pcmBytes = 0;
  int _recordSeconds = 0;
  bool _finishingRecording = false;
  List<Map<String, dynamic>> _pendingActions = const [];
  bool _previewWasShown = false;

  @override
  void initState() {
    super.initState();
    if (widget.initialMessage != null) {
      _controller.text = widget.initialMessage!;
    }
    _recorder = AudioRecorder();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _loadHistory(selectLatest: true);
      _reloadPendingActions();
    });
  }

  @override
  void dispose() {
    _controller.dispose();
    _scrollController.dispose();
    _recordTimer?.cancel();
    unawaited(_recordSubscription?.cancel());
    unawaited(_playbackSubscription?.cancel());
    unawaited(_recorder.dispose());
    unawaited(_audioPlayer.dispose());
    super.dispose();
  }

  Future<void> _loadHistory({bool selectLatest = false}) async {
    setState(() => _historyLoading = true);
    try {
      final rows = await ref.read(apiClientProvider).listConversations();
      if (!mounted) return;
      setState(() => _conversations = rows);
      if (selectLatest && rows.isNotEmpty) {
        await _openConversation(rows.first['id'] as String);
      }
    } catch (_) {
      // Keep the new conversation screen usable if history isn't available yet.
    } finally {
      if (mounted) setState(() => _historyLoading = false);
    }
  }

  Future<void> _openConversation(String id, {bool closeDrawer = false}) async {
    try {
      final conversation =
          await ref.read(apiClientProvider).getConversation(id);
      final rows = (conversation['messages'] as List<dynamic>? ?? const [])
          .whereType<Map>()
          .map((row) => Map<String, dynamic>.from(row))
          .toList();
      if (!mounted) return;
      setState(() => _conversationId = id);
      ref.read(chatMessagesProvider.notifier).state = rows
          .where((row) => row['role'] == 'user' || row['role'] == 'assistant')
          .map((row) => ChatEntry(row['content'] as String? ?? '',
              fromAssistant: row['role'] == 'assistant',
              provider: row['provider'] is String
                  ? '${row['provider']} · ${row['model'] ?? ''}'
                  : null))
          .toList();
      if (mounted && closeDrawer) Navigator.pop(context);
    } catch (_) {
      if (mounted) {
        ref.read(chatErrorProvider.notifier).state = 'Konuşma açılamadı.';
      }
    }
  }

  Future<void> _renameConversation(Map<String, dynamic> row) async {
    final controller =
        TextEditingController(text: row['title'] as String? ?? '');
    final title = await showDialog<String>(
        context: context,
        builder: (context) => AlertDialog(
              title: const Text('Konuşmayı yeniden adlandır'),
              content: TextField(
                  controller: controller,
                  autofocus: true,
                  maxLength: 180,
                  decoration: const InputDecoration(labelText: 'Başlık')),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(context),
                    child: const Text('Vazgeç')),
                FilledButton(
                    onPressed: () =>
                        Navigator.pop(context, controller.text.trim()),
                    child: const Text('Kaydet'))
              ],
            ));
    controller.dispose();
    if (title == null || title.isEmpty) return;
    try {
      await ref
          .read(apiClientProvider)
          .renameConversation(row['id'] as String, title);
      await _loadHistory();
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Konuşma adı güncellenemedi.')));
      }
    }
  }

  Future<void> _archiveConversation(Map<String, dynamic> row) async {
    final accepted = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
              title: const Text('Konuşma arşivlensin mi?'),
              content: const Text(
                  'Arşivlenen konuşma geçmiş listesinden kalkar. Mesajlar silinmez.'),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(context, false),
                    child: const Text('Vazgeç')),
                FilledButton(
                    onPressed: () => Navigator.pop(context, true),
                    child: const Text('Arşivle'))
              ],
            ));
    if (accepted != true) return;
    try {
      await ref
          .read(apiClientProvider)
          .archiveConversation(row['id'] as String);
      if (_conversationId == row['id']) _newConversation();
      await _loadHistory();
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Konuşma arşivlenemedi.')));
      }
    }
  }

  void _newConversation() {
    setState(() => _conversationId = null);
    ref.read(chatMessagesProvider.notifier).state = const [];
    ref.read(chatErrorProvider.notifier).state = null;
    Navigator.pop(context);
  }

  Future<void> _send() async {
    final text = _controller.text.trim();
    if (text.isEmpty || ref.read(chatBusyProvider)) return;
    _controller.clear();
    _lastPrompt = text;
    ref.read(chatErrorProvider.notifier).state = null;
    ref.read(chatMessagesProvider.notifier).state = [
      ...ref.read(chatMessagesProvider),
      ChatEntry(text, fromAssistant: false),
    ];
    ref.read(chatBusyProvider.notifier).state = true;
    ref.read(voiceStateProvider.notifier).state = VoiceState.thinking;
    try {
      final reply = await ref
          .read(apiClientProvider)
          .sendMessage(text, conversationId: _conversationId);
      _conversationId = reply.conversationId;
      ref.read(chatMessagesProvider.notifier).state = [
        ...ref.read(chatMessagesProvider),
        ChatEntry(reply.message,
            fromAssistant: true,
            provider: '${reply.provider} · ${reply.model}',
            executionId: reply.executionId,
            toolCount: reply.toolCount,
            selectedAgents: reply.selectedAgents,
            integrationMode: reply.integrationMode),
      ];
      await _reloadPendingActions();
      await _loadHistory();
      if (_pendingActions.isNotEmpty) {
        ref.read(voiceStateProvider.notifier).state =
            VoiceState.awaitingApproval;
      } else if (ref.read(voicePlaybackEnabledProvider) &&
          !ref.read(voiceMutedProvider)) {
        unawaited(_speak(reply.message));
      } else {
        ref.read(voiceStateProvider.notifier).state = VoiceState.idle;
      }
    } catch (_) {
      ref.read(chatErrorProvider.notifier).state =
          'Yanıt alınamadı. Backend bağlantısını ve oturumunuzu kontrol edin.';
      ref.read(voiceStateProvider.notifier).state = VoiceState.error;
    } finally {
      ref.read(chatBusyProvider.notifier).state = false;
      if (_scrollController.hasClients) {
        await _scrollController.animateTo(
            _scrollController.position.maxScrollExtent + 100,
            duration: const Duration(milliseconds: 250),
            curve: Curves.easeOut);
      }
    }
  }

  String? _lastPrompt;

  Future<void> _retryLastPrompt() async {
    final prompt = _lastPrompt;
    if (prompt == null || ref.read(chatBusyProvider)) return;
    _controller.text = prompt;
    await _send();
  }

  Future<void> _reloadPendingActions() async {
    try {
      final rows = await ref.read(apiClientProvider).listPendingActions();
      if (!mounted) return;
      setState(() => _pendingActions = rows);
      if (rows.isNotEmpty) {
        _previewWasShown = false;
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted && _pendingActions.isNotEmpty) {
            setState(() => _previewWasShown = true);
          }
        });
      }
    } catch (_) {
      if (mounted) setState(() => _pendingActions = const []);
    }
  }

  Future<void> _startRecording() async {
    try {
      if (!await _recorder.hasPermission()) {
        throw StateError('Mikrofon izni verilmedi.');
      }
      _pcmChunks.clear();
      _pcmBytes = 0;
      _recordSeconds = 0;
      _recordStartedAt = DateTime.now();
      ref.read(voiceStateProvider.notifier).state = VoiceState.listening;
      final stream = await _recorder.startStream(const RecordConfig(
        encoder: AudioEncoder.pcm16bits,
        sampleRate: 16000,
        numChannels: 1,
        autoGain: true,
        echoCancel: true,
        noiseSuppress: true,
      ));
      _recordSubscription = stream.listen((chunk) {
        _pcmChunks.add(chunk);
        _pcmBytes += chunk.length;
        if (_pcmBytes >= 9600000) unawaited(_finishRecording());
      }, onError: (_) {
        if (mounted) {
          ref.read(voiceStateProvider.notifier).state = VoiceState.error;
        }
      });
      _recordTimer?.cancel();
      _recordTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
        if (!mounted) return;
        setState(() => _recordSeconds =
            DateTime.now().difference(_recordStartedAt!).inSeconds);
        if (_recordSeconds >= 300) unawaited(_finishRecording());
      });
      if (mounted) setState(() {});
    } catch (error) {
      ref.read(voiceStateProvider.notifier).state = VoiceState.error;
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text(
                error is StateError ? error.message : 'Mikrofon açılamadı.')));
      }
    }
  }

  Future<void> _cancelRecording() async {
    _recordTimer?.cancel();
    try {
      await _recorder.cancel();
    } catch (_) {}
    await _recordSubscription?.cancel();
    _recordSubscription = null;
    _pcmChunks.clear();
    _pcmBytes = 0;
    ref.read(voiceStateProvider.notifier).state = VoiceState.idle;
    if (mounted) setState(() => _recordSeconds = 0);
  }

  Future<void> _finishRecording() async {
    if (_finishingRecording) return;
    _finishingRecording = true;
    _recordTimer?.cancel();
    try {
      await _recorder.stop();
      await _recordSubscription?.cancel();
      _recordSubscription = null;
      if (_pcmBytes < 1600) throw StateError('Konuşma çok kısa veya boş.');
      final builder = BytesBuilder(copy: false);
      for (final chunk in _pcmChunks) {
        builder.add(chunk);
      }
      final wav = Uint8List.fromList(wrapPcm16AsWav(builder.takeBytes()));
      ref.read(voiceStateProvider.notifier).state = VoiceState.transcribing;
      final transcript = await ref.read(apiClientProvider).transcribeAudio(wav);
      if (!mounted) return;
      _controller.value = TextEditingValue(
          text: transcript,
          selection: TextSelection.collapsed(offset: transcript.length));
      final normalized = transcript
          .trim()
          .toLowerCase()
          .replaceAll(RegExp(r'[.!?]+$'), '')
          .trim();
      const explicitApprovals = {
        'bu işlemi onaylıyorum',
        'şu işlemi onaylıyorum',
        'evet bu işlemi onaylıyorum'
      };
      if (_previewWasShown &&
          _pendingActions.length == 1 &&
          explicitApprovals.contains(normalized)) {
        await _approveByVoice(_pendingActions.single);
      } else if (_pendingActions.isNotEmpty) {
        ref.read(voiceStateProvider.notifier).state =
            VoiceState.awaitingApproval;
      } else {
        ref.read(voiceStateProvider.notifier).state = VoiceState.idle;
      }
    } catch (error) {
      if (mounted) {
        ref.read(voiceStateProvider.notifier).state = VoiceState.error;
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text(error is StateError
                ? error.message
                : 'Ses yazıya çevrilemedi. Metni elle yazabilirsiniz.')));
      }
    } finally {
      _finishingRecording = false;
      _pcmChunks.clear();
      _pcmBytes = 0;
      if (mounted) setState(() {});
    }
  }

  Future<void> _approveByVoice(Map<String, dynamic> action) async {
    try {
      final id = action['id'] as String?;
      if (id == null) return;
      await ref.read(apiClientProvider).approveAction(id);
      await _reloadPendingActions();
      ref.read(voiceStateProvider.notifier).state = VoiceState.idle;
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text('Açıkça onaylanan işlem tamamlandı.')));
      }
    } catch (_) {
      ref.read(voiceStateProvider.notifier).state = VoiceState.error;
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text('İşlem onaylanamadı. Onay merkezini kontrol edin.')));
      }
    }
  }

  Future<void> _approveByTap(Map<String, dynamic> action) async {
    try {
      final id = action['id'] as String?;
      if (id == null) return;
      await ref.read(apiClientProvider).approveAction(id);
      await _reloadPendingActions();
      ref.read(voiceStateProvider.notifier).state = _pendingActions.isEmpty
          ? VoiceState.idle
          : VoiceState.awaitingApproval;
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('İşlem onaylanamadı.')));
      }
    }
  }

  Future<void> _rejectPending(Map<String, dynamic> action) async {
    try {
      final id = action['id'] as String?;
      if (id == null) return;
      await ref.read(apiClientProvider).rejectAction(id);
      await _reloadPendingActions();
      ref.read(voiceStateProvider.notifier).state = _pendingActions.isEmpty
          ? VoiceState.idle
          : VoiceState.awaitingApproval;
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('İşlem reddedilemedi.')));
      }
    }
  }

  Future<void> _speak(String text) async {
    if (ref.read(voiceMutedProvider) || text.trim().isEmpty) return;
    try {
      ref.read(voiceStateProvider.notifier).state = VoiceState.speaking;
      final audio = await ref.read(apiClientProvider).synthesizeSpeech(text);
      await _audioPlayer.stop();
      await _playbackSubscription?.cancel();
      _playbackSubscription = _audioPlayer.onPlayerComplete.listen((_) {
        if (mounted) {
          ref.read(voiceStateProvider.notifier).state = VoiceState.idle;
        }
      });
      await _audioPlayer.play(BytesSource(audio, mimeType: 'audio/wav'));
    } catch (_) {
      if (mounted) {
        ref.read(voiceStateProvider.notifier).state = VoiceState.error;
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text('Sesli yanıt kullanılamadı; metin yanıtı hazır.')));
      }
    }
  }

  Future<void> _stopSpeech() async {
    await _audioPlayer.stop();
    ref.read(voiceStateProvider.notifier).state = VoiceState.idle;
  }

  Future<void> _signOut() async {
    await ref.read(authControllerProvider).logout();
    ref.read(chatMessagesProvider.notifier).state = const [];
    if (mounted) context.go('/');
  }

  @override
  Widget build(BuildContext context) {
    final messages = ref.watch(chatMessagesProvider);
    final busy = ref.watch(chatBusyProvider);
    final error = ref.watch(chatErrorProvider);
    final user = ref.watch(authSessionProvider)?.user;
    final unread = ref.watch(notificationUnreadCountProvider).valueOrNull ?? 0;
    return Scaffold(
      appBar: AppBar(title: const Text('Infinity AI'), actions: [
        IconButton(
            tooltip: 'Bildirimler',
            onPressed: () => context.push('/notifications'),
            icon: Badge(
                label:
                    unread > 0 ? Text(unread > 99 ? '99+' : '$unread') : null,
                isLabelVisible: unread > 0,
                child: const Icon(Icons.notifications_outlined))),
        if (user != null)
          Padding(
              padding: const EdgeInsets.symmetric(horizontal: 14),
              child: Center(
                  child: Text(user.roleLabel,
                      style: const TextStyle(
                          fontSize: 12, color: Color(0xFFB7B9D6))))),
        IconButton(
            tooltip: 'Sistem durumu',
            onPressed: () => context.push('/health'),
            icon: const Icon(Icons.monitor_heart_outlined)),
      ]),
      drawer: Drawer(
          child: SafeArea(
              child: ListView(padding: EdgeInsets.zero, children: [
        UserAccountsDrawerHeader(
          decoration: const BoxDecoration(color: Color(0xFF202545)),
          currentAccountPicture:
              const CircleAvatar(child: Icon(Icons.person_outline)),
          accountName: Text(user?.fullName ?? 'Kullanıcı'),
          accountEmail: Text('${user?.email ?? ''} · ${user?.roleLabel ?? ''}'),
        ),
        ListTile(
            leading: const Icon(Icons.add_comment_outlined),
            title: const Text('Yeni konuşma'),
            onTap: _newConversation),
        ListTile(
            leading: const Icon(Icons.business_outlined),
            title: const Text('Müşteriler'),
            onTap: () {
              Navigator.pop(context);
              context.push('/crm');
            }),
        ListTile(
            leading: const Icon(Icons.pending_actions),
            title: const Text('Onay merkezi'),
            onTap: () {
              Navigator.pop(context);
              context.push('/approvals');
            }),
        ListTile(
            leading: const Icon(Icons.hub_outlined),
            title: const Text('Agent kataloğu'),
            onTap: () {
              Navigator.pop(context);
              context.push('/agents');
            }),
        ListTile(
            leading: const Icon(Icons.notifications_outlined),
            title: const Text('Bildirimler'),
            onTap: () {
              Navigator.pop(context);
              context.push('/notifications');
            }),
        ListTile(
            leading: const Icon(Icons.alarm_outlined),
            title: const Text('Hatırlatmalar'),
            onTap: () {
              Navigator.pop(context);
              context.push('/reminders');
            }),
        ListTile(
            leading: const Icon(Icons.assessment_outlined),
            title: const Text('Raporlar'),
            onTap: () {
              Navigator.pop(context);
              context.push('/reports');
            }),
        ListTile(
            leading: const Icon(Icons.menu_book_outlined),
            title: const Text('Şirket Bilgisi'),
            onTap: () {
              Navigator.pop(context);
              context.push('/knowledge');
            }),
        const Divider(),
        ListTile(
            leading: const Icon(Icons.forum_outlined),
            title: const Text('Konuşma geçmişi'),
            trailing: _historyLoading
                ? const SizedBox(
                    width: 16,
                    height: 16,
                    child: CircularProgressIndicator(strokeWidth: 2))
                : null),
        if (_conversations.isEmpty && !_historyLoading)
          const Padding(
              padding: EdgeInsets.fromLTRB(72, 0, 16, 12),
              child: Text('Henüz kayıtlı konuşma yok.',
                  style: TextStyle(color: Color(0xFF9DA2C4)))),
        for (final conversation in _conversations.take(20))
          ListTile(
              dense: true,
              leading: const Icon(Icons.chat_bubble_outline, size: 18),
              title: Text(conversation['title'] as String? ?? 'Konuşma',
                  maxLines: 1, overflow: TextOverflow.ellipsis),
              selected: conversation['id'] == _conversationId,
              trailing: PopupMenuButton<String>(
                  tooltip: 'Konuşma seçenekleri',
                  onSelected: (choice) async {
                    if (choice == 'rename') {
                      await _renameConversation(conversation);
                    }
                    if (choice == 'archive') {
                      await _archiveConversation(conversation);
                    }
                  },
                  itemBuilder: (_) => const [
                        PopupMenuItem(
                            value: 'rename', child: Text('Yeniden adlandır')),
                        PopupMenuItem(value: 'archive', child: Text('Arşivle')),
                      ]),
              onTap: () => _openConversation(conversation['id'] as String,
                  closeDrawer: true)),
        const Divider(),
        ListTile(
            leading: const Icon(Icons.logout),
            title: const Text('Güvenli çıkış'),
            onTap: _signOut),
      ]))),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 860),
          child: Column(children: [
            Expanded(
              child: messages.isEmpty
                  ? _WelcomeAssistant(onPrompt: (value) {
                      _controller.text = value;
                      _controller.selection =
                          TextSelection.collapsed(offset: value.length);
                      setState(() {});
                    })
                  : ListView.builder(
                      controller: _scrollController,
                      padding: const EdgeInsets.all(20),
                      itemCount: messages.length,
                      itemBuilder: (context, index) =>
                          _MessageBubble(entry: messages[index])),
            ),
            if (busy) const LinearProgressIndicator(minHeight: 2),
            if (error != null)
              Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Flexible(
                            child: Text(error,
                                style: const TextStyle(
                                    color: Colors.orangeAccent))),
                        TextButton.icon(
                            onPressed: _retryLastPrompt,
                            icon: const Icon(Icons.refresh),
                            label: const Text('Yeniden dene')),
                      ])),
            Padding(
                padding: const EdgeInsets.fromLTRB(18, 8, 18, 0),
                child: Row(children: [
                  AvatarController(state: ref.watch(voiceStateProvider)),
                  if (ref.watch(voiceStateProvider) ==
                      VoiceState.listening) ...[
                    const SizedBox(width: 10),
                    Text('00:${_recordSeconds.toString().padLeft(2, '0')}'),
                  ],
                  const Spacer(),
                  const Text('Yanıtı seslendir',
                      style: TextStyle(fontSize: 12)),
                  Switch(
                      value: ref.watch(voicePlaybackEnabledProvider),
                      onChanged: (value) {
                        ref.read(voicePlaybackEnabledProvider.notifier).state =
                            value;
                        ref.read(voiceMutedProvider.notifier).state = !value;
                        ref.read(localPreferencesProvider).setPlayback(value);
                        if (!value) unawaited(_stopSpeech());
                      }),
                  if (ref.watch(voiceStateProvider) == VoiceState.speaking)
                    IconButton(
                        tooltip: 'Konuşmayı durdur',
                        onPressed: _stopSpeech,
                        icon: const Icon(Icons.stop_circle_outlined)),
                ])),
            if (_pendingActions.isNotEmpty)
              ..._pendingActions.map((action) => Card(
                  margin: const EdgeInsets.fromLTRB(16, 8, 16, 0),
                  child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('İşlem onayı gerekiyor',
                                style: TextStyle(fontWeight: FontWeight.bold)),
                            const SizedBox(height: 6),
                            Text(action['preview']?.toString() ??
                                'İşlem ayrıntısı'),
                            const SizedBox(height: 8),
                            Row(children: [
                              FilledButton.icon(
                                  onPressed: () => _approveByTap(action),
                                  icon: const Icon(Icons.check),
                                  label: const Text('Onayla')),
                              const SizedBox(width: 8),
                              OutlinedButton.icon(
                                  onPressed: () => _rejectPending(action),
                                  icon: const Icon(Icons.close),
                                  label: const Text('Reddet')),
                            ]),
                            const Text(
                                'Sesli onay yalnızca bu tek işlem açıkça gösterildikten sonra kabul edilir.',
                                style: TextStyle(
                                    fontSize: 11, color: Color(0xFFAAAED0))),
                          ])))),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 20),
              child: Row(children: [
                Expanded(
                  child: TextField(
                      controller: _controller,
                      minLines: 1,
                      maxLines: 5,
                      textInputAction: TextInputAction.send,
                      onSubmitted: (_) => _send(),
                      decoration: const InputDecoration(
                          hintText: 'Mesajınızı yazın…',
                          prefixIcon: Icon(Icons.auto_awesome))),
                ),
                const SizedBox(width: 10),
                GestureDetector(
                  onLongPressStart:
                      busy ? null : (_) => unawaited(_startRecording()),
                  onLongPressEnd: (_) {
                    if (ref.read(voiceStateProvider) == VoiceState.listening) {
                      unawaited(_finishRecording());
                    }
                  },
                  child: IconButton.filledTonal(
                    tooltip:
                        ref.watch(voiceStateProvider) == VoiceState.listening
                            ? 'Kaydı tamamla'
                            : 'Basılı tutarak konuşun veya kaydı başlatın',
                    onPressed: busy
                        ? null
                        : () {
                            if (ref.read(voiceStateProvider) ==
                                VoiceState.listening) {
                              unawaited(_finishRecording());
                            } else {
                              unawaited(_startRecording());
                            }
                          },
                    icon: Icon(
                        ref.watch(voiceStateProvider) == VoiceState.listening
                            ? Icons.stop
                            : Icons.mic_none),
                  ),
                ),
                if (ref.watch(voiceStateProvider) == VoiceState.listening)
                  IconButton(
                      tooltip: 'Kaydı iptal et',
                      onPressed: _cancelRecording,
                      icon: const Icon(Icons.cancel_outlined)),
                const SizedBox(width: 6),
                IconButton.filled(
                    tooltip: 'Gönder',
                    onPressed: busy ? null : _send,
                    icon: const Icon(Icons.arrow_upward)),
              ]),
            ),
          ]),
        ),
      ),
    );
  }
}

class _MessageBubble extends StatelessWidget {
  const _MessageBubble({required this.entry});
  final ChatEntry entry;
  @override
  Widget build(BuildContext context) => Align(
        alignment:
            entry.fromAssistant ? Alignment.centerLeft : Alignment.centerRight,
        child: Container(
          constraints: const BoxConstraints(maxWidth: 640),
          margin: const EdgeInsets.symmetric(vertical: 7),
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          decoration: BoxDecoration(
            color: entry.fromAssistant
                ? const Color(0xFF202545)
                : const Color(0xFF45368A),
            borderRadius: BorderRadius.circular(18),
          ),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            if (entry.fromAssistant)
              MarkdownBody(
                  data: entry.text,
                  selectable: true,
                  styleSheet: MarkdownStyleSheet.fromTheme(Theme.of(context))
                      .copyWith(
                          p: Theme.of(context)
                              .textTheme
                              .bodyMedium
                              ?.copyWith(height: 1.45))),
            if (!entry.fromAssistant) SelectableText(entry.text),
            if (entry.executionId != null ||
                entry.toolCount > 0 ||
                entry.selectedAgents.isNotEmpty)
              Padding(
                  padding: const EdgeInsets.only(top: 7),
                  child: Wrap(spacing: 6, runSpacing: 4, children: [
                    if (entry.selectedAgents.isNotEmpty)
                      Chip(
                          avatar: const Icon(Icons.hub_outlined, size: 14),
                          label: Text(entry.selectedAgents.join(', ')),
                          visualDensity: VisualDensity.compact),
                    if (entry.toolCount > 0)
                      Chip(
                          avatar: const Icon(Icons.build_outlined, size: 14),
                          label: Text('${entry.toolCount} araç'),
                          visualDensity: VisualDensity.compact),
                    if (entry.integrationMode != null)
                      Chip(
                          label: Text(entry.integrationMode!),
                          visualDensity: VisualDensity.compact),
                  ])),
            if (entry.provider != null) ...[
              const SizedBox(height: 7),
              Text(entry.provider!,
                  style:
                      const TextStyle(fontSize: 10, color: Color(0xFFAAAED0))),
            ],
          ]),
        ),
      );
}

class _WelcomeAssistant extends StatelessWidget {
  const _WelcomeAssistant({required this.onPrompt});
  final ValueChanged<String> onPrompt;

  @override
  Widget build(BuildContext context) => Center(
      child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            const InfinityAvatar(state: VoiceState.idle, size: 180),
            const SizedBox(height: 14),
            Text('Merhaba, size nasıl yardımcı olabilirim?',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.headlineSmall),
            const SizedBox(height: 8),
            Text(
                'Yazın veya mikrofonu kullanın. İşlem yapmadan önce onayınızı isterim.',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.bodyMedium),
            const SizedBox(height: 18),
            Wrap(
                spacing: 8,
                runSpacing: 8,
                alignment: WrapAlignment.center,
                children: [
                  _PromptChip(
                      label: 'Bugün önceliklerim neler?', onTap: onPrompt),
                  _PromptChip(
                      label: 'Geciken siparişleri özetle', onTap: onPrompt),
                  _PromptChip(
                      label: 'Yanıtsız mailleri göster', onTap: onPrompt),
                ]),
          ])));
}

class _PromptChip extends StatelessWidget {
  const _PromptChip({required this.label, required this.onTap});
  final String label;
  final ValueChanged<String> onTap;
  @override
  Widget build(BuildContext context) =>
      ActionChip(label: Text(label), onPressed: () => onTap(label));
}
