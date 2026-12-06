import 'dart:async';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:path_provider/path_provider.dart';
import 'package:tray_manager/tray_manager.dart';
import 'package:window_manager/window_manager.dart';

typedef DesktopAction = void Function();

class DesktopCapabilities with WindowListener, TrayListener {
  DesktopCapabilities._();
  static final instance = DesktopCapabilities._();

  bool _supported = false;
  bool _trayReady = false;
  DesktopAction? _onHome;
  DesktopAction? _onAssistant;
  DesktopAction? _onNotifications;
  DesktopAction? _onMute;
  String? _iconPath;

  bool get supported => _supported;

  Future<void> initialize(
      {required DesktopAction onHome,
      required DesktopAction onAssistant,
      required DesktopAction onNotifications,
      required DesktopAction onMute}) async {
    if (!(Platform.isMacOS || Platform.isWindows || Platform.isLinux)) return;
    _onHome = onHome;
    _onAssistant = onAssistant;
    _onNotifications = onNotifications;
    _onMute = onMute;
    try {
      await windowManager.ensureInitialized();
      await windowManager.waitUntilReadyToShow(
          const WindowOptions(
              size: Size(1320, 860),
              minimumSize: Size(760, 560),
              center: true,
              title: 'Infinity AI',
              skipTaskbar: false), () async {
        await windowManager.show();
      });
      windowManager.addListener(this);
      _supported = true;
      try {
        await _initializeTray();
      } catch (_) {
        // Keep window controls available if the host cannot show a tray icon.
        _trayReady = false;
      }
    } catch (_) {
      // The Flutter window remains usable when a desktop environment lacks a capability.
      _supported = false;
    }
  }

  Future<void> _initializeTray() async {
    final bytes = Platform.isWindows
        ? await rootBundle.load('assets/infinity_tray.ico')
        : await rootBundle.load('assets/infinity_tray.png');
    final dir = await getTemporaryDirectory();
    final filename =
        Platform.isWindows ? 'infinity-tray.ico' : 'infinity-tray.png';
    final file = File('${dir.path}${Platform.pathSeparator}$filename');
    await file.writeAsBytes(bytes.buffer.asUint8List(), flush: true);
    _iconPath = file.path;
    await trayManager.setIcon(_iconPath!);
    await trayManager.setToolTip('Infinity AI');
    await trayManager.setContextMenu(Menu(items: [
      MenuItem(key: 'home', label: "Infinity AI'ı Aç"),
      MenuItem(key: 'assistant', label: 'Asistan Modu'),
      MenuItem(key: 'mute', label: 'Sesi Kapat'),
      MenuItem(key: 'notifications', label: 'Bildirimler'),
      MenuItem.separator(),
      MenuItem(key: 'quit', label: 'Çıkış'),
    ]));
    trayManager.addListener(this);
    _trayReady = true;
    await windowManager.setPreventClose(true);
  }

  Future<void> setCompanionMode(bool enabled) async {
    if (!_supported) return;
    await windowManager.setAlwaysOnTop(enabled);
    await windowManager.setSkipTaskbar(enabled);
    if (enabled) {
      await windowManager.setSize(const Size(360, 520));
      await windowManager.setMinimumSize(const Size(320, 420));
      await windowManager.show();
      await windowManager.focus();
    } else {
      await windowManager.setSize(const Size(1320, 860));
      await windowManager.setMinimumSize(const Size(760, 560));
      await windowManager.setSkipTaskbar(false);
      await windowManager.show();
      await windowManager.focus();
    }
  }

  Future<void> showWindow() async {
    if (!_supported) return;
    await windowManager.show();
    await windowManager.focus();
  }

  @override
  void onWindowClose() async {
    if (_trayReady) {
      await windowManager.hide();
    } else {
      await windowManager.setPreventClose(false);
      await windowManager.close();
    }
  }

  @override
  void onTrayIconMouseDown() => trayManager.popUpContextMenu();

  @override
  void onTrayMenuItemClick(MenuItem menuItem) {
    switch (menuItem.key) {
      case 'home':
        _onHome?.call();
        break;
      case 'assistant':
        _onAssistant?.call();
        break;
      case 'notifications':
        _onNotifications?.call();
        break;
      case 'mute':
        _onMute?.call();
        break;
      case 'quit':
        unawaited(_quit());
        break;
    }
  }

  Future<void> _quit() async {
    await windowManager.setPreventClose(false);
    await dispose();
    await windowManager.destroy();
  }

  Future<void> dispose() async {
    windowManager.removeListener(this);
    trayManager.removeListener(this);
    if (_trayReady) await trayManager.destroy();
    if (_iconPath != null) {
      await File(_iconPath!).delete().catchError((_) => File(_iconPath!));
    }
  }
}
