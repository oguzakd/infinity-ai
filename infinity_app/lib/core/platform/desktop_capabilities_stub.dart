typedef DesktopAction = void Function();

class DesktopCapabilities {
  static final instance = DesktopCapabilities._();
  DesktopCapabilities._();

  bool get supported => false;

  Future<void> initialize(
      {required DesktopAction onHome,
      required DesktopAction onAssistant,
      required DesktopAction onNotifications,
      required DesktopAction onMute}) async {}

  Future<void> setCompanionMode(bool enabled) async {}
  Future<void> showWindow() async {}
  Future<void> dispose() async {}
}
