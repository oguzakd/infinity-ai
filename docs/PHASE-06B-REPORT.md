# Infinity AI — Phase 06B Report

**Tarih:** 3 Aralık 2026  
**Kapsam:** Yerel dağıtım engellerinin giderilmesi. VPS bağlantısı, deploy, firewall değişikliği, GitHub remote oluşturma veya push yapılmadı.

## Sonuç

Faz 06 raporundaki parola rotasyonu, login hız sınırlaması, production tracker yaşam döngüsü ve kontrollü Windows durdurma engelleri için kod ve operatör akışı eklendi. Production başlatıcısı; güçlü konfigürasyon, özel depolama yolları ve tüm etkin demo kullanıcılarının ayrı ayrı parola rotasyonunu zorunlu kılıyor. Mevcut yerel veritabanına migration uygulanmadı; migration geçici SQLite veritabanında doğrulandı.

**Yerel doğrulama başarılı. Public demo henüz kabul edilmiş veya yayınlanmış değildir.** Sunucu adı/DNS, TLS, Windows servis kimliği/ACL’leri, Caddy doğrulaması, Türkçe SAPI ve gerçek host smoke testleri hâlâ operatör doğrulaması gerektiriyor.

## Giderilen engeller

- **Demo parolaları:** `python -m app.operator_cli rotate-demo-password` tek bir aktif kullanıcıyı açık organizasyon kodu ve e-posta ile hedefler. İki parola girişi gizlidir; parola CLI argümanında veya audit kaydında bulunmaz. Argon2 hash yazılır, yenileme oturumları iptal edilir ve gizli olmayan audit metadata kaydedilir. Her etkin demo kullanıcısının parolası farklı olmalıdır. Production preflight, rotasyonu tamamlanmamış hesaplarda başlatmayı reddeder. Reset veya seed işlemi yapmaz.
- **Login brute-force kontrolü:** Kaynak IP ve hesap boyutlarında 5 dakikalık, kapasiteli bellek içi kayan pencere eklendi. Varsayılan eşikler kaynak başına 30, hesap başına 10 başarısız denemedir. Süre dolunca otomatik açılır; kalıcı kilit yoktur. Limit yanıtı güvenli `429` ve `Retry-After` döndürür. Hesap kimliği sırla HMAC’lenir. Yalnızca `TRUSTED_PROXY_CIDRS` içindeki doğrudan peer’in ilettiği tek IP kabul edilir; Caddy şablonu kullanıcıdan gelen `X-Forwarded-For` değerini değiştirir. Production tek worker zorunludur.
- **Tracker ve demo olayları:** Tracker production’da yalnızca `TRACKERS_ENABLED=true` ve `DEMO_MODE=true` ile açılır. Paketli runner tek Uvicorn worker, tek tracker task ve reload kapalı olacak şekilde başlar. Bildirim deduplikasyonu SQLite’da kalıcıdır. Demo olay uç noktası production’da ek olarak `DEMO_EVENT_TRIGGERS_ENABLED=true` ve executive rolü ister; Caddy örneği public erişimi varsayılan olarak 404 ile engeller. Reset için public API yoktur.
- **Graceful Windows stop:** Runner’a loopback ve sabit-zaman karşılaştırmalı token korumalı shutdown yolu eklendi; Caddy bunu dışarıya kapatır. Stop betiği PID komut satırında `app.run_backend` kimliğini doğrular, 20 saniyelik Uvicorn drain’a izin verir ve yalnızca istek kabul edilmiş, aynı PID hâlâ doğrulanmışsa sınırlı zorunlu durdurmaya geçer. Kimlik veya token belirsizliğinde başka Python süreci durdurulmaz.
- **Caddy/public yüzey:** Şablon diagnostics, health/docs/OpenAPI, iç shutdown, demo event, Ollama yolları ve private/source dosya-yollarını reddeder. SQLite, rapor, yedek, log, kaynak dosya uzantıları, Web root’a yanlışlıkla konmuş rapor/arsivler engellenir. `/api/*` reverse proxy WebSocket upgrade’lerini destekler; rapor indirmeleri kimlik doğrulamalı API yolunda kalır; frontend için SPA fallback korunur. Caddy çalıştırılmadı veya Windows üzerinde parse edilmedi.
- **Production konfigürasyonu:** Uygulama başlangıcında ve `validate-deployment` komutunda JWT/token placeholder’ları, örnek demo parolası, ücretli model modu, yetkisiz gerçek dış yazma, development modu, eksik HTTPS frontend/API origin’leri, host/proxy allowlist’i, SQLite dosyası ve private report dizini kontrol edilir. API docs production’da kapanır; FastAPI debug kapalıdır.
- **Python:** Paket aralığı `>=3.11,<3.15` olarak sınırlandı; 3.15.2 mevcut kurulumdan silinmez ve proje için kullanılmaz. Kurulum betiği 3.14’ü, sonra 3.12/3.11’i seçer. Hedef için en güncel Python 3.14.x (bu rapor tarihinde 3.14.9) önerilir: 3.14 bug-fix desteği Ekim 2030’a kadar planlanmıştır ve Windows kurulum paketi vardır. Proje geliştirme testleri 3.12.7 üzerinde yapıldı; 3.14 için Windows dependency/startup smoke test hâlâ gereklidir. [Python sürüm takvimi](https://devguide.python.org/versions/), [Python 3.14.9 Windows sürümü](https://www.python.org/downloads/release/python-3149/).
- **TTS:** Mevcut Windows SAPI kodu korundu. `docs/TURKISH_TTS_WINDOWS.md`, SAPI denemesini gelecekte gerçek Task Scheduler servis kimliğiyle yapma talimatlarını içerir. Doğrulanmış Türkçe ses yoksa `VOICE_TTS_ENABLED=false` ile yazılı sohbet çalışmaya devam eder; ses paketi indirilmez.
- **Git/private transfer:** `.gitignore` env, SQLite/WAL, private reports, backup, log, venv ve build çıktıları için genişletildi. Ignore örnekleri `git check-ignore` ile doğrulandı. 302 aday dosyada yüksek güvenli provider-token/PEM/JWT kalıpları tarandı; 0 eşleşme. Bu tarama tam secret-scanner yerine geçmez. Branch `master`, henüz commit yok, remote yok; public repo açılmadı ve push yapılmadı. Private transfer adımları `docs/PRIVATE_GITHUB_TRANSFER.md` içinde.

## Doğrulama sonuçları

| Kontrol | Sonuç |
|---|---|
| Backend pytest | **63 geçti**; bir bağımlılık `Starlette TestClient`/httpx deprecation uyarısı verdi. |
| Alembic | Boş geçici SQLite DB’de tüm migration’lar `b731f0d2a8c4` head’e yükseltildi; `alembic check`: **No new upgrade operations detected**. Mevcut yerel DB değiştirilmedi. |
| Flutter analyze | **No issues found**. |
| Flutter test | **8 test geçti**. |
| Provider kullanımı | Live/ücretli veya gereksiz AI sağlayıcı isteği yapılmadı. |
| Windows/Caddy | PowerShell ve Caddy bu geliştirme makinesinde mevcut değil; betikler ve Caddyfile hedefte çalıştırılmadı. |

## Önemli değişen dosyalar

- Backend: `backend/app/config.py`, `backend/app/api/auth.py`, `backend/app/api/notifications.py`, `backend/app/main.py`, `backend/app/db/models.py`
- Yeni backend modülleri: `backend/app/core/login_limiter.py`, `backend/app/deployment_validation.py`, `backend/app/operator_cli.py`, `backend/app/run_backend.py`
- Migration ve testler: `backend/migrations/versions/b731f0d2a8c4_track_demo_password_rotation.py`, `backend/tests/test_phase06b_security.py`, `backend/tests/conftest.py`
- Windows: `deployment/windows/Caddyfile.example`, `backend.env.example`, `install_backend.ps1`, `preflight.ps1`, `start_backend.ps1`, `stop_backend.ps1`, `restart_backend.ps1`, `monitor_backend.ps1`
- Proje notları: `.gitignore`, `backend/pyproject.toml`, `docs/DEPLOYMENT_WINDOWS.md`, `docs/SECURITY_CHECKLIST.md`, `docs/TRACKER_ENGINE.md`, `docs/API.md`, `docs/ARCHITECTURE.md`, `docs/TASKS.md`, `deployment/windows/README.md`
- Yeni dokümanlar: `docs/PHASE-06B-REPORT.md`, `docs/TURKISH_TTS_WINDOWS.md`, `docs/PRIVATE_GITHUB_TRANSFER.md`

## Gelecekteki Windows operatör komutları

Bu komutlar hedef sunucuda, onaylı özel release hazırlandıktan sonra çalıştırılmak içindir; bu fazda çalıştırılmadı.

### Python ve hazırlık

Python 3.14.9 x64’ü Python.org’dan 3.15.2’nin yanına kurun; mevcut Python’ı kaldırmayın. Python install manager kullanılıyorsa `py install 3.14` ile 3.14 hattını kurup `py -3.14 --version` ile doğrulayın.

```powershell
Set-ExecutionPolicy -Scope Process RemoteSigned
Set-Location 'C:\InfinityAI\releases\phase06b-<release-id>'
.\deployment\windows\preflight.ps1
.\deployment\windows\install_backend.ps1 -InstallRoot $PWD.Path
```

`preflight.ps1` mevcut listener/site/firewall durumunu raporlar; herhangi bir firewall kuralını değiştirmez. Kurulum betiği bağımlılıkları release içindeki `.venv` ortamına kurar; migration veya seed yapmaz.

### Private ortam dosyası ve veri yolları

`C:\InfinityAI\data` ile `C:\InfinityAI\reports` gibi Web root dışında dizinleri, seçilen servis kimliği için minimum gerekli NTFS ACL’leriyle oluşturun. Herhangi bir mevcut DB veya rapor klasörünün üzerine yazmayın. Placeholder içeren `.env` dosyasını yalnızca henüz yoksa oluşturun ve gerçek host bilgileriyle yerel olarak düzenleyin:

```powershell
if (Test-Path '.\backend\.env') { throw 'Mevcut private .env üzerine yazılmayacak.' }
Copy-Item '.\deployment\windows\backend.env.example' '.\backend\.env'
icacls '.\backend\.env' /inheritance:r /grant:r 'SYSTEM:F' 'BUILTIN\Administrators:F' '<DOMAIN\service-account>:R'
icacls 'C:\InfinityAI\data' /grant:r '<DOMAIN\service-account>:(OI)(CI)M'
icacls 'C:\InfinityAI\reports' /grant:r '<DOMAIN\service-account>:(OI)(CI)M'
```

`JWT_SECRET_KEY`, `DEMO_USER_PASSWORD`, `LOCAL_DIAGNOSTICS_TOKEN`, `LOCAL_SHUTDOWN_TOKEN` için birbirinden farklı rastgele değer kullanın. `PUBLIC_FRONTEND_ORIGIN`, `PUBLIC_API_BASE_URL`, `CORS_ORIGINS`, `TRUSTED_HOSTS`, `TRUSTED_PROXY_CIDRS` değerlerini gerçek onaylı hostname ve Caddy loopback proxy’sine göre ayarlayın. `AI_PROVIDER` için ücretli olmayan, gerçekten doğrulanmış sağlayıcı yapılandırın. `TRACKERS_ENABLED` isteniyorsa true; real writes ve demo event erişimi onaylanmadıkça false kalsın. `.env` değerlerini komut satırına veya loga yapıştırmayın.

Bir rastgele token üretmek için private backend venv’inde şu komutu çalıştırın; her secret alanı için ayrı çalıştırıp sonucu güvenli biçimde `.env` dosyasına aktarın. Komutun kendisinde secret bulunmadığı için shell history’ye değer yazılmaz; terminal çıktısını paylaşmayın:

```powershell
& '.\.venv\Scripts\python.exe' -c "import secrets; print(secrets.token_urlsafe(48))"
```

### Veritabanı

Mevcut DB varsa önce `backup.ps1` ile online SQLite yedeği alın, revision ve restore hedefini inceleyin. Ardından aşağıdaki migration yalnızca gözden geçirilmiş DB yoluna uygulanır; **seed veya reset çalıştırılmaz**:

```powershell
Set-Location 'C:\InfinityAI\releases\phase06b-<release-id>'
.\deployment\windows\backup.ps1 -DatabasePath 'C:\InfinityAI\data\infinity.db' -ReportsPath 'C:\InfinityAI\reports' -Destination 'D:\InfinityAI-backups\before-phase06b-<timestamp>'
Set-Location '.\backend'
& '.\.venv\Scripts\python.exe' -m alembic current
& '.\.venv\Scripts\python.exe' -m alembic upgrade head
& '.\.venv\Scripts\python.exe' -m alembic check
```

Sadece yeni ve boş olduğu ayrıca doğrulanmış DB için aşağıdaki seed adımını ayrıca çalıştırın. Mevcut DB yolunda seed/reset komutu kullanmayın:

```powershell
$dbPath = 'C:\InfinityAI\data\infinity.db'
if (Test-Path $dbPath) { throw 'DB zaten var; seed adımı iptal edildi.' }
Set-Location 'C:\InfinityAI\releases\phase06b-<release-id>\backend'
$env:APP_ENV = 'test'
try {
  & '.\.venv\Scripts\python.exe' -m alembic upgrade head
  if ($LASTEXITCODE -ne 0) { throw 'Migration başarısız.' }
  & '.\.venv\Scripts\python.exe' scripts\seed_demo.py
  if ($LASTEXITCODE -ne 0) { throw 'Demo seed başarısız.' }
} finally { Remove-Item Env:APP_ENV -ErrorAction SilentlyContinue }
```

### Demo kullanıcıları ve production preflight

```powershell
Set-Location 'C:\InfinityAI\releases\phase06b-<release-id>\backend'
& '.\.venv\Scripts\python.exe' -m app.operator_cli list-demo-users-needing-rotation
& '.\.venv\Scripts\python.exe' -m app.operator_cli rotate-demo-password --organization-code INFINITY-DEMO --email ceo@infinity.demo
& '.\.venv\Scripts\python.exe' -m app.operator_cli validate-deployment
```

`rotate-demo-password` komutunu listelenen **her hesap** için ayrı çalıştırın. İki gizli parola prompt’una farklı, benzersiz parola girilir. Parolayı argüman, pipe veya dosya üzerinden vermeyin. Production preflight tüm etkin demo kullanıcılarının rotasyonunu, gerçek private DB/report klasörlerini ve HTTPS/host/proxy ayarlarını kontrol eder.

### Başlatma, Caddy ve servis kimliği

```powershell
Set-Location 'C:\InfinityAI\releases\phase06b-<release-id>'
.\deployment\windows\start_backend.ps1 -InstallRoot $PWD.Path
.\deployment\windows\healthcheck.ps1 -BaseUrl 'http://127.0.0.1:8000'
.\deployment\windows\status.ps1 -InstallRoot $PWD.Path
```

Caddyfile’de `DOMAIN` ve `WEB_ROOT` değerlerini gerçek release’e göre düzenleyin. Caddy binary kurulup mevcut 80/443 listener/site incelendikten sonra `caddy validate --config <path> --adapter caddyfile` çalıştırın. Önce private test ortamında TLS, SPA fallback, `/api/v1/events` WebSocket, authenticated report download ve deny-path’leri doğrulayın; sonra yalnızca onaylı HTTPS portlarını açın. Public event path varsayılan olarak kapalıdır. Ollama 11434 ve API 8000 dışarı açılmaz, TLS sertifika doğrulaması devre dışı bırakılmaz. Stop/restart, dedicated task identity ile boş olmayan request ve WebSocket senaryolarında test edilmelidir.

```powershell
$env:DOMAIN = 'demo.example.org'
$env:WEB_ROOT = 'C:\InfinityAI\www\phase06b'
caddy validate --config 'C:\InfinityAI\Caddyfile' --adapter caddyfile
```

Gerçek hostname belirlendikten sonra `infinity_app` dizininde Flutter Web release’i API hostname’iyle derleyin: `flutter build web --release --dart-define=API_BASE_URL=https://<approved-host>`. Çıktı dizinini Caddy `WEB_ROOT` olarak kullanın; backend kaynak deposunu Web root yapmayın.

Turkish SAPI kontrolünü `docs/TURKISH_TTS_WINDOWS.md` içindeki Task Scheduler UI adımlarıyla aynı servis kimliği altında yapın. Kullanılabilir `tr-TR` ses yoksa `VOICE_TTS_ENABLED=false` olarak bırakın. SAPI, Caddy, TLS, DNS, firewall, servis drain, yedek geri yükleme ve sunucu smoke testi hedefte doğrulanana kadar public demo kabulü verilmemelidir.
