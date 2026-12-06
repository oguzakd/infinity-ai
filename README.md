# Infinity AI

Kurumsal, Türkçe, çok sağlayıcılı yapay zekâ asistanı. Geliştirme yerel bilgisayarda yapılır. Güncel VPS hedefi Ubuntu 24.04'tür; yerel kurulum adımları [Linux deployment](docs/DEPLOYMENT_LINUX.md) içinde. Önceki Windows hazırlığı [Windows deployment](docs/DEPLOYMENT_WINDOWS.md) olarak korunur. Her iki VPS için de yayın/HTTPS bu checkout'ta doğrulanmamıştır. Phase 05 adds adaptive shells, dashboard and scoped ERP/mail/fleet screens, global proactive notifications, a locally drawn assistant avatar, and a desktop companion. Integrations and sample business data remain simulated; there is no external delivery.

## Yerel kurulum

### Backend

```bash
cd /Users/oguzhan/Desktop/infinity-ai/backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
alembic upgrade head
python scripts/seed_demo.py
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Backend ayarları `backend/.env` içindedir. `JWT_SECRET_KEY` güçlü ve backend'e özel kalmalıdır; `DEMO_MODE=true` ve `APP_ENV=development` yerel demo için kullanılır. Örnek dosya: `backend/.env.example`.

Geliştirme sunucusu, `TRACKERS_ENABLED=true` iken tek süreçte 60 saniyelik demo taraması başlatır. Çok worker'lı çalışma bu bellek içi zamanlayıcı ve WebSocket biletleri için henüz desteklenmez. `OPENROUTER_FALLBACK_ENABLED=false` varsayılanı OpenRouter'a otomatik geçişi kapatır.

### Flutter Web

```bash
cd /Users/oguzhan/Desktop/infinity-ai/infinity_app
flutter pub get
flutter run -d chrome --web-port 8080 --dart-define=API_BASE_URL=http://127.0.0.1:8000
```

Ses kayıt ve oynatma için uygulama `record` ve `audioplayers` paketlerini kullanır. macOS ve iOS mikrofon izinleri tanımlıdır; tarayıcı mikrofon izni HTTPS/localhost kısıtlarına tabidir.

### Demo girişi

Seed edilmiş satış temsilcisi: `rep.001@infinity.demo`. Parola, backend `DEMO_USER_PASSWORD` ayarından okunur; ayarlanmamış yerel demo ortamında varsayılan `InfinityDemo2026!` değeridir. Bu parola ve demo kullanıcıları yalnızca yerel, kurgusal demo içindir; üretimde kullanılmamalıdır. Başka roller için seed listesi `backend/app/db/seed.py` dosyasındadır.

## Veri tabanı ve test

Migration, seed ve güvenli demo sıfırlama komutları [docs/DATABASE.md](/Users/oguzhan/Desktop/infinity-ai/docs/DATABASE.md) içinde; izin matrisi [docs/PERMISSIONS.md](/Users/oguzhan/Desktop/infinity-ai/docs/PERMISSIONS.md) içinde yer alır.

```bash
cd /Users/oguzhan/Desktop/infinity-ai/backend && .venv/bin/pytest -q
cd /Users/oguzhan/Desktop/infinity-ai/infinity_app && flutter analyze && flutter test
```

## Fazlar

- Phase 01: FastAPI, çoklu sağlayıcı soyutlaması ve Flutter sohbet temeli. Ayrıntılar `docs/PHASE-01-REPORT.md`.
- Phase 02: SQLite kalıcılığı, oturum/roller, konuşma geçmişi, demo CRM ve onaylı CRM aktivitesi. Doğrulama ve sınırlar `docs/PHASE-02-REPORT.md`.
- Phase 03: çok agent yönlendirme, ERP ve simüle mail, CRM görev/aktivite onayı ve tracker bildirimleri. `docs/PHASE-03-REPORT.md`.
- Phase 04: raporlama, knowledge retrieval, voice, reminder ve demo filo/sevkiyat/MDM/WhatsApp araçları. Ayrıntı, örnek dosyalar ve gerçek doğrulama sonuçları `docs/PHASE-04-REPORT.md` içindedir.
- Phase 05: tasarım sistemi, uyarlanır ekranlar, masaüstü companion, global bildirimler ve platform sınırları. Doğrulanan ve bekleyen işler `docs/PHASE-05-REPORT.md` içindedir.

Product design, support matrix, desktop companion, and a reproducible demo flow are documented in `docs/DESIGN_SYSTEM.md`, `docs/PLATFORMS.md`, `docs/DESKTOP_COMPANION.md`, and `docs/DEMO_SCRIPT.md`.

Ubuntu 24.04 VPS deployment scripts are under `deployment/linux/`. They do not access a remote host or deploy automatically; migration and fresh demo seeding are separate explicit steps. Caddy/firewall/DNS must be reviewed on the host. Windows scripts remain under `deployment/windows/`. See [Linux guide](docs/DEPLOYMENT_LINUX.md), [Windows guide](docs/DEPLOYMENT_WINDOWS.md), and [Phase 06C report](docs/PHASE-06C-REPORT.md).

Raporlar backend `REPORT_STORAGE_PATH` altında, statik sunum dışındaki özel depoda tutulur. Kurulum, voice/TTS platform sınırları ve maliyetsiz sağlayıcı ayarları için `docs/VOICE.md`, `docs/REPORTING.md` ve `docs/KNOWLEDGE.md` dosyalarına bakın.
