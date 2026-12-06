# Phase 06 — Windows VPS yayını ve final demo raporu

Tarih: 3 Aralık 2026 (Europe/Istanbul). Phase 06 yerel hazırlık, platform derlemeleri ve hedef Windows sunucuda yayın olarak ayrı değerlendirildi. VPS'e bağlanılmadı; hizmet, güvenlik duvarı, DNS/TLS, kimlik bilgisi, veritabanı veya mevcut web sitesi değiştirilmedi. Ücretli servis, public repository veya gerçek dış iletişim kullanılmadı.

## Genel hazırlık durumu

**Public VPS demosu hazır değil.** Windows yayın paketi ve dokümantasyonu hazırlandı; HTTPS adı/DNS bilgisi, sunucu erişimi ve operatör hesabı bulunmadığından uzaktaki kurulum yapılmadı. Caddy için placeholder reverse proxy örneği var; Caddy yüklenmedi, dosya doğrulanmadı ve firewall değişmedi. Login hız sınırlama, seeded demo parolası hash yenileme ve güvenli production tracker yaşam döngüsü açık engellerdir. İstenen final demo kabul ölçütleri henüz karşılanmış sayılmaz.

## Checkpoint A — yerel yayın hazırlığı

### Depo ve veri incelemesi

- Çalışma alanı `/Users/oguzhan/Desktop/infinity-ai`, branch `master`; Git remote yapılandırılmamış ve proje kaynakları Git'te untracked durumda. Commit/revision üretilemedi.
- `backend/.env`, iki SQLite dosyası ve `backend/.private_reports` ignore kurallarıyla korunuyor. Bu dosyaların içerikleri gösterilmedi, kopyalanmadı veya değiştirilmedi.
- Backend bağımlılıkları `backend/pyproject.toml` altında Python 3.11+ için tanımlı; Flutter lockfile `infinity_app/pubspec.lock` mevcut.
- Backend ayarları çalışma dizinine göre `backend/.env`/`.env` dosyasını okuyor. SQLite WAL kullanıyor; sunucu için DB ve rapor yolları mutlak ve Web statik dizininden ayrı olmalı.
- `deployment/windows/` altında preflight, bağımlılık kurulumu, tek worker/loopback başlatma, durdurma/yeniden başlatma/durum, sağlık kontrolü, Task Scheduler kurulumu/kaldırma, SQLite online backup, boş hedefe restore ve Türkçe SAPI kontrolü hazırlandı. Windows/PowerShell'de çalıştırılmadılar.
- `deployment/windows/backend.env.example` yalnızca yer tutucu içeriyor. Gerçek anahtar veya parola oluşturulmadı.

### Güvenlik ve yayın bulguları

- Başlatma betiği `APP_ENV=production`, `DEMO_MODE=true`, `ZERO_COST_MODE=true`, ücretli model kapalı ve tracker kapalı olmasını şart koşuyor. Uvicorn `127.0.0.1` üzerinde tek worker ve reload olmadan açılır; Ollama portu dışarı açılmaz.
- Uygulama tracker'ı yalnızca `APP_ENV=development` iken başlatıyor. Tracker'ı çalıştırmak için VPS'te development ayarlarını açmayacağız; production'da güvenli tracker yaşam döngüsü geliştirilene kadar proaktif uzak tarama çalışmayacak.
- API'de yerleşik login hız sınırlaması yok. Public erişimden önce onaylı reverse proxy'de hız sınırlama ve erişim testleri gerekiyor.
- Windows stop betiği PID/komut satırı kontrolü yapıyor; aktif istekleri graceful drain ettiği doğrulanmış bir sinyal kullanmıyor. Windows runtime testi tamamlanana kadar yalnızca uygulama boşken stop/restart yapılmalı.
- `DEMO_USER_PASSWORD` değerini değiştirmek mevcut kullanıcı hash'lerini güncellemiyor. Güvenli demo kullanıcı hash yenileme prosedürü uygulanmadan uzaktan login açılmamalı.
- Domain, DNS, public IP, TLS/proxy ve servis hesabı bilgileri verilmedi. Port 8000 ve Ollama 11434 public olmamalı.
- Yedek/restore betikleri hazırlandı; Phase 06'da DB yedeği veya restore provası yapılmadı.

## Checkpoint B — Windows VPS

**Yayın yapılmadı.** Sunucu özellikleri ve Ollama bilgisi Phase 06 brief'inden alınmıştır; bu oturumda bağımsız doğrulanmadı. Sunucu adresi/erişim yolu ve HTTPS alan adı yoktur. Uygulama, sertifika, firewall, servis, backup, Türkçe TTS ve uzaktan smoke test çalıştırılmadı.

Operatörün sağlayacağı sonraki bilgiler: erişim yöntemi ve yetkili hesap; hostname/domain ile DNS kontrolü; onaylı HTTPS/reverse proxy seçimi; mevcut IIS/proxy/listener ve firewall politikası; düşük yetkili servis hesabı. Sonrasında ilk adım hedef Windows'ta `deployment/windows/preflight.ps1` ve `test_turkish_tts.ps1` çalıştırmaktır. Mevcut RDP, siteler ve servisler incelenmeden firewall veya makine ayarı değiştirilmemeli; VPS reboot edilmemelidir.

Kurulum ve başlangıç komutları [Windows kılavuzunda](DEPLOYMENT_WINDOWS.md) ve [script notlarında](../deployment/windows/README.md) yer alıyor. Kurulum otomatik migration/seed yapmaz. Mevcut uzak veritabanının üstüne yazmaz.

## Checkpoint C — testler ve platformlar

- Backend: `pytest -q` — **54 geçti**, bir upstream Starlette/httpx deprecation uyarısı.
- Alembic: `alembic check` — **yeni upgrade işlemi yok**; mevcut revizyon `7c2f4b1a9d30` (head).
- Flutter: `flutter analyze` — **sorun yok**; `flutter test` — **8 test geçti**.
- Web release build başarılı: `infinity_app/build/web`. Bilinmeyen sunucu adı nedeniyle `https://infinity-ai-phase06-unconfigured.invalid` kullanıldı. Pakette 42 dosya bulundu; `.env`, DB, PDF/XLSX ve anahtar sertifikası uzantılı dosya yoktu, localhost API URL'i bulunmadı. Bu paket VPS'e bağlanamaz; onaylı hostname ile yeniden build edilmeli.
- macOS universal release app başarılı: `infinity_app/build/macos/Build/Products/Release/infinity_ai.app` (x86_64 + arm64); ad hoc imzalı, notarize edilmemiş. `objective_c` asset hook framework adı için uyarı verdi. Uygulama açılışı doğrulanmadı.
- iOS simulator debug build ve imzasız cihaz release build başarılı; minimum hedef 13.4. Simulator release modu Flutter tarafından desteklenmiyor. Uygulama başlatma ve fiziksel cihaz testi yapılmadı.
- `flutter doctor -v`: Flutter 3.44.4 ve Xcode 26 mevcut. Android SDK 36 / build tools 36 ve Java 17 bulundu; Android SDK lisansları kabul edilmemiş durumda ve bu oturumda kabul edilmedi. Android build çalıştırılmadı.
- Windows ve Linux native uygulama derlemeleri için bu Mac'te hedef toolchain/host yok.

Ayrıntılı matris ve secret içermeyen release manifesti: [RELEASE_MATRIX.md](RELEASE_MATRIX.md), [PHASE-06-RELEASE-MANIFEST.json](PHASE-06-RELEASE-MANIFEST.json).

## Checkpoint D — final demo kabulü

Phase 06'da müşteriye dönük uçtan uca senaryolar çalıştırılmadı. Phase 04'te Groq chat/tool kullanımı, Whisper ile sentetik Türkçe ses, PDF/XLSX üretimi ve macOS TTS daha önce doğrulanmıştı; bunlar bu oturumda tekrarlanmadı ve Phase 06 VPS doğrulaması olarak gösterilemez. Windows SAPI, VPS Groq kotası, approval/duplicate testi, tracker bildirimi, WSS reconnect, rapor indirme, ikinci istemci senkronizasyonu ve desktop tray davranışı bu fazda doğrulanmadı. Gerçek SMTP/WhatsApp veya başka dış entegrasyon gönderimi yoktur.

macOS yerel fallback için README başlangıç komutları var; fakat mevcut provider hazır oluşu ve demo kullanıcı/parolası sunumdan önce operatör tarafından tekrar doğrulanmalıdır. Fiziksel mikrofon/ses ve tray davranışı ayrıca denenmelidir. Provider yoksa gerçek hata gösterilmeli; model yanıtı taklit edilmemelidir.

## Demo öncesi gerekli operatör işleri

1. VPS erişim yöntemi, hostname/DNS ve yetkili hesabı doğrulayın.
2. Hedef Windows'ta preflight ve SAPI testini, uygulama değişikliği yapmadan çalıştırın.
3. HTTPS proxy/sertifika/yenileme yolunu ve gerekli firewall portlarını mevcut servisleri inceleyerek kararlaştırın.
4. Placeholder environment şablonunu gerçek sunucuya özel, güçlü sırlarla doldurun; demo kullanıcı hash'lerini ayrıca döndürün.
5. Login rate limitini ve demo-event yetkilerini doğrulayın; tracker production desteği gelmeden tracker'ı açmayın.
6. Yalnızca boş DB için migration ve fictional seed uygulayın; mevcut DB aktarımı seçilirse önce online backup, integrity ve restore provası yapın.
7. Windows servis hesabı, Türkçe voice, HTTPS, WSS, rapor indirme, onay/idempotency, bildirim ve restart senaryolarını kaydedin.
8. Onaylı hostname ile Web build'i yeniden alın; gerçek sunucuya bağlanan müşteri demo kontrol listesini tamamlayın.

## Uygulandı / derlendi / doğrulandı ayrımı

- **Uygulandı:** Windows hazırlık scriptleri, salt yer tutuculu env şablonu, deployment/security/backup/release/demo dokümanları.
- **Build doğrulandı:** Web release, macOS release, iOS simulator debug, iOS device unsigned release.
- **Runtime doğrulandı:** Bu fazda uygulama/Windows sunucu runtime'ı doğrulanmadı.
- **Canlı sağlayıcı doğrulandı:** Phase 06'da Groq/Whisper çağrısı yapılmadı. Phase 04 kayıtları tarihsel doğrulamadır.
- **Simüle:** CRM/ERP/mail/WhatsApp iş verileri ve dış gönderimler simüle/yerel; gerçek dış teslimat yok.
- **Dış girdiye bağlı:** VPS erişimi, domain/TLS, Windows SAPI, fiziksel cihaz, Android lisansı ve native Windows/Linux host.

## Artefaktlar ve takip

Derleme artefaktları `infinity_app/build/` altında. Windows betikleri `deployment/windows/` altında; proje ve platform belgeleri bu raporla aynı `docs/` dizininde. Müşteri demo kabul adımları [FINAL_DEMO_CHECKLIST.md](FINAL_DEMO_CHECKLIST.md), güvenlik ve veri koruma [SECURITY_CHECKLIST.md](SECURITY_CHECKLIST.md) ile [BACKUP_AND_RESTORE.md](BACKUP_AND_RESTORE.md) içinde.
