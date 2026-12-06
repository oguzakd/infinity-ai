from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.security import hash_password
from app.db.models import (
    AuditLog, CRMActivity, Contact, Customer, CustomerAssignment, CustomerVisit,
    Department, EmailAccount, EmailMessage, EmailThread, Invoice, KnowledgeDocument,
    KnowledgeDocumentMetadata, ManagedDevice, Organization, OrderItem, PaymentStatus,
    PermissionPolicy, Product, Reminder, Role, SalesOpportunity, SalesOrder, SalesTask,
    Shipment, StockRecord, User, Vehicle, VehicleLocation, utcnow,
)

SEED_NAMESPACE = uuid.UUID("aab37fa2-365f-4a8c-8fea-c32e05032101")
COMPANY_CODE = "INFINITY-DEMO"


def stable_id(kind: str, key: str | int) -> str:
    return str(uuid.uuid5(SEED_NAMESPACE, f"{kind}:{key}"))


def _summary(db: Session, organization_id: str) -> dict[str, int]:
    models = {
        "organizations": Organization, "departments": Department, "users": User,
        "customers": Customer, "crm_activities": CRMActivity, "opportunities": SalesOpportunity,
        "tasks": SalesTask, "visits": CustomerVisit, "emails": EmailMessage,
        "orders": SalesOrder, "products": Product, "vehicles": Vehicle,
        "shipments": Shipment, "devices": ManagedDevice, "knowledge_documents": KnowledgeDocument,
    }
    counts = {}
    for key, model in models.items():
        if model is Organization:
            statement = select(func.count()).select_from(model).where(model.id == organization_id)
        elif model is EmailMessage:
            statement = select(func.count()).select_from(model).join(EmailThread).where(EmailThread.organization_id == organization_id)
        else:
            statement = select(func.count()).select_from(model).where(model.organization_id == organization_id)
        counts[key] = db.scalar(statement) or 0
    return counts


def seed_demo_data(db: Session, settings: Settings, *, reset: bool = False, confirm_reset: bool = False) -> dict[str, int]:
    if not settings.demo_mode or settings.app_env not in {"development", "test"}:
        raise RuntimeError("Demo seeding is allowed only when DEMO_MODE=true and APP_ENV is development or test")
    if reset and not confirm_reset:
        raise RuntimeError("Reset requires --confirm-demo-reset")
    if reset:
        db.execute(delete(Organization).where(Organization.code == COMPANY_CODE, Organization.is_demo.is_(True)))
        db.commit()
    existing = db.scalar(select(Organization).where(Organization.code == COMPANY_CODE))
    if existing:
        assistant = db.scalar(select(User).where(User.organization_id == existing.id,
                                                  User.role == Role.EXECUTIVE_ASSISTANT))
        grants = {"crm.read", "crm.activity.read", "crm.activity.prepare", "crm.activity.approve",
                  "crm.opportunity.read", "crm.task.read", "reports.read", "erp.read", "mail.read",
                  "mail.send.prepare", "mail.send.approve", "crm.task.prepare", "crm.task.create.approve",
                  "knowledge.read", "reminder.read", "reminder.prepare", "reminder.approve",
                  "voice.transcribe", "voice.synthesize", "location.read", "vehicle.read",
                  "shipment.read", "mdm.read", "whatsapp.prepare", "whatsapp.approve"}
        if assistant:
            current = set(db.scalars(select(PermissionPolicy.permission_key).where(
                PermissionPolicy.user_id == assistant.id,
                PermissionPolicy.scope_type == "organization",
                PermissionPolicy.scope_id == existing.id,
                PermissionPolicy.is_allowed.is_(True),
            )).all())
            db.add_all(PermissionPolicy(id=stable_id("assistant-permission", key), user_id=assistant.id,
                                        permission_key=key, scope_type="organization",
                                        scope_id=existing.id, is_allowed=True)
                       for key in grants - current)
            db.commit()
            phase04_knowledge = [
                (21, "Kurgusal Satış ve İndirim Politikası", "Demo politikası: Satış temsilcisi liste fiyatında en fazla yüzde 5 indirim önerebilir. Yüzde 5'i aşan indirim Satış Direktörü ve finans onayı gerektirir. Her teklif CRM fırsatında gerekçesiyle kaydedilir. Bu kural yalnızca kurgusal demo içindir."),
                (22, "Kurgusal İade Politikası", "Demo politikası: Standart ürünlerde teslimden itibaren 30 takvim günü içinde, kullanılmamış ve orijinal ambalajı korunmuş ürünler için iade talebi açılabilir. Özel üretim ve kişiye göre uyarlanan ürünler kapsam dışıdır. İade kabulü için kalite kontrol kaydı ve yetkili onayı gerekir. Bu kural gerçek şirket politikası değildir."),
                (23, "Kurgusal Müşteri Ziyareti Prosedürü", "Demo prosedürü: Ziyaret öncesi müşteri hedefini ve gündemi CRM görevine yazın. Ziyaret sonrası 1 iş günü içinde görüşme özeti, ihtiyaçlar, karar vericiler ve takip tarihi CRM aktivitesine kaydedilir. Randevu kesinleşmeden ziyaret gerçekleşti olarak işaretlenmez."),
                (24, "Kurgusal Şirket Çalışma İlkeleri", "Demo ilkeleri: Müşteri verisine yalnızca görev için gerekli kapsamda erişin; fiyat, stok ve tahsilat bilgisini kaynaktaki kayıtla doğrulayın; doğrulanmamış teslim tarihi veya indirim sözü vermeyin; müşteri iletişimini CRM'de kayıt altına alın. Bu metin kurgusal eğitim içeriğidir."),
                (25, "Kurgusal Ürün Bilgisi Rehberi", "Demo ürün rehberi: Ürün adı, SKU, teknik özellik ve stok durumu ERP ürün/stok kayıtlarından doğrulanmalıdır. Kritik stok seviyesindeki ürün için müşteriye kesin teslim tarihi verilmez; sevkiyat planı ayrıca doğrulanır. Ürün/özellik bilgisi bulunamazsa yanıt uydurulmaz ve eksik kaynak açıkça belirtilir."),
                (26, "Kurgusal Sipariş Hazırlama Akışı", "Demo akışı: Sipariş miktarı ve teslimat adresi müşteriyle doğrulanır; stok durumu ERP'den kontrol edilir; onaylanan sipariş yerel demo sistemine kaydedilir. Fatura ve sipariş tutarı tahsilat anlamına gelmez. Teslim tarihi, sevkiyat kaydı mevcut değilse kesinleştirilmez."),
                (27, "Kurgusal Tahsilat Takip Rehberi", "Demo rehberi: Vade geçmiş fatura kaydı ilgili hesap sahibi tarafından müşteriyle nazikçe doğrulanır. Kısmi ödeme bakiyesi ayrı ödeme defteri olmadan hesaplanmaz. Ödeme sözü ve takip tarihi CRM'e yazılır; finans onayı gerektiren düzeltmeler otomatik yapılmaz."),
            ]
            current_docs = set(db.scalars(select(KnowledgeDocument.id).where(
                KnowledgeDocument.organization_id == existing.id)).all())
            for index, title, content in phase04_knowledge:
                doc_id = stable_id("knowledge", index)
                if doc_id in current_docs:
                    continue
                db.add(KnowledgeDocument(id=doc_id, organization_id=existing.id, owner_id=assistant.id,
                    title=title, content=content, access_scope="organization"))
                db.add(KnowledgeDocumentMetadata(id=stable_id("knowledge-metadata", index),
                    document_id=doc_id, key="demo_category", value={"category": "company_policy", "language": "tr"}))
            db.commit()
        return _summary(db, existing.id)

    now = utcnow()
    org = Organization(id=stable_id("org", COMPANY_CODE), code=COMPANY_CODE,
                       name="Sonsuz Ufuk Teknoloji ve Dağıtım AŞ", is_demo=True)
    north = Department(id=stable_id("department", "MARMARA"), organization_id=org.id,
                       code="MARMARA", name="Marmara Satış")
    south = Department(id=stable_id("department", "EGE"), organization_id=org.id,
                       code="EGE", name="Ege Satış")
    db.add_all([org, north, south])
    db.flush()

    executives = [
        ("ceo@infinity.demo", "Deniz Yalçın", Role.EXECUTIVE, None, None),
        ("assistant@infinity.demo", "Ece Demir", Role.EXECUTIVE_ASSISTANT, None, None),
    ]
    user_specs = []
    for index, (email, name, role, department, manager) in enumerate(executives):
        user_specs.append((email, name, role, department.id if department else None,
                           stable_id("user", manager) if manager else None, f"executive-{index}"))
    director_specs = [
        ("director.marmara@infinity.demo", "Mert Kaya", north, "director-marmara"),
        ("director.ege@infinity.demo", "Selin Acar", south, "director-ege"),
    ]
    for email, name, department, key in director_specs:
        user_specs.append((email, name, Role.SALES_DIRECTOR, department.id,
                           stable_id("user", "ceo@infinity.demo"), key))
    rep_names = [
        "Ada Akın", "Ahmet Arslan", "Aylin Aslan", "Baran Aydın", "Beren Balcı", "Can Berk",
        "Cemre Bulut", "Deniz Can", "Efe Çelik", "Elif Demir", "Emre Doğan", "Esra Duran",
        "Fırat Ekin", "Gizem Erdem", "Hakan Güneş", "Işıl Işık", "Kaan Kaplan", "Lale Karaca",
        "Mina Keskin", "Naz Koç", "Ozan Kurt", "Pelin Özkan", "Sarp Şahin", "Yasemin Yıldız",
    ]
    reps: list[User] = []
    for index, name in enumerate(rep_names, start=1):
        department, manager_email = (north, "director.marmara@infinity.demo") if index <= 12 else (south, "director.ege@infinity.demo")
        user = User(id=stable_id("user", f"rep-{index:03d}"), organization_id=org.id,
                    department_id=department.id, manager_id=stable_id("user", manager_email),
                    email=f"rep.{index:03d}@infinity.demo", full_name=name,
                    password_hash=hash_password(settings.demo_user_password), role=Role.SALES_REPRESENTATIVE)
        reps.append(user)
    users: list[User] = []
    password_hash = hash_password(settings.demo_user_password)
    for email, name, role, department_id, manager_id, key in user_specs:
        users.append(User(id=stable_id("user", email), organization_id=org.id, department_id=department_id,
                          manager_id=manager_id, email=email, full_name=name,
                          password_hash=password_hash, role=role))
    db.add_all([*users, *reps])
    db.flush()
    exec_assistant = next(user for user in users if user.role == Role.EXECUTIVE_ASSISTANT)
    delegated_permissions = ["crm.read", "crm.activity.read", "crm.activity.prepare", "crm.activity.approve",
                             "crm.opportunity.read", "crm.task.read", "reports.read", "erp.read", "mail.read",
                             "mail.send.prepare", "mail.send.approve", "crm.task.prepare", "crm.task.create.approve",
                             "knowledge.read", "reminder.read", "reminder.prepare", "reminder.approve",
                             "voice.transcribe", "voice.synthesize", "location.read", "vehicle.read",
                             "shipment.read", "mdm.read", "whatsapp.prepare", "whatsapp.approve"]
    db.add_all([PermissionPolicy(
        id=stable_id("assistant-permission", permission), user_id=exec_assistant.id,
        permission_key=permission, scope_type="organization", scope_id=org.id, is_allowed=True,
    ) for permission in delegated_permissions])

    turkish_names = [
        "Kuzey Yıldızı", "Anadolu Rota", "Mavi Liman", "Güneş Enerji", "Pera Lojistik", "Ekin Tarım",
        "Lale Sağlık", "Yakamoz Gıda", "Doruk Makina", "Kent Yapı", "Ufuk Eğitim", "Marmara Teknik",
        "Ege Perakende", "Altın Oran", "Kırmızı Fener", "Yeşil Vadi", "Bulut Bilişim", "Nova Ambalaj",
        "Kıyı Mobilya", "Başak Kimya", "Ahenk Tekstil", "Duru İçecek", "Rota Otomotiv", "Orman Kağıt",
    ]
    sectors = ["Lojistik", "Üretim", "Sağlık", "Gıda", "Teknoloji", "Perakende", "Tarım", "Eğitim"]
    cities = ["İstanbul", "İzmir", "Ankara", "Bursa", "Eskişehir", "Antalya", "Konya", "Denizli", "Manisa", "Balıkesir"]
    contacts = ["Ayşe Yılmaz", "Mehmet Kaya", "Zeynep Demir", "Ali Şahin", "Elif Aydın", "Can Arslan"]
    customers: list[Customer] = []
    assignments: list[CustomerAssignment] = []
    contact_rows: list[Contact] = []
    for index in range(1, 151):
        external_id = f"CUS-{index:03d}"
        rep = reps[(index - 1) % len(reps)]
        customer = Customer(id=stable_id("customer", external_id), organization_id=org.id,
                            external_id=external_id,
                            name=f"{turkish_names[(index - 1) % len(turkish_names)]} {index:03d} {['AŞ', 'Ltd. Şti.', 'Sanayi'][index % 3]}",
                            sector=sectors[(index - 1) % len(sectors)], city=cities[(index - 1) % len(cities)],
                            status="active" if index % 9 else "prospect")
        customers.append(customer)
        assignments.append(CustomerAssignment(id=stable_id("assignment", external_id), customer_id=customer.id, user_id=rep.id))
        contact_rows.append(Contact(id=stable_id("contact", external_id), customer_id=customer.id,
                                    full_name=contacts[(index - 1) % len(contacts)],
                                    title=["Satın Alma Müdürü", "Operasyon Direktörü", "Genel Müdür Yardımcısı"][index % 3],
                                    email=f"yetkili.{index:03d}@customer-{index:03d}.invalid",
                                    phone=f"+90 555 010 {index // 100:02d} {index % 100:02d}"))
    db.add_all([*customers, *assignments, *contact_rows])
    db.flush()

    activities: list[CRMActivity] = []
    for index in range(1, 321):
        customer = customers[(index - 1) % len(customers)]
        rep = reps[(index - 1) % len(reps)]
        activities.append(CRMActivity(
            id=stable_id("crm-activity", index), organization_id=org.id,
            customer_id=customer.id, owner_id=rep.id,
            activity_type=["call", "meeting", "email", "note"][index % 4],
            subject=f"{customer.external_id} için müşteri takibi {index:03d}",
            description="Kurgusal demo görüşmesi: ihtiyaçlar ve sonraki adımlar değerlendirildi.",
            occurred_at=now - timedelta(days=(index % 75), hours=index % 8),
            status="completed", integration_mode="simulated",
        ))
    db.add_all(activities)

    opportunities: list[SalesOpportunity] = []
    for index in range(1, 49):
        customer = customers[(index * 3) % len(customers)]
        rep = reps[(index * 3) % len(reps)]
        opportunities.append(SalesOpportunity(
            id=stable_id("opportunity", index), organization_id=org.id,
            customer_id=customer.id, owner_id=rep.id,
            title=f"{customer.external_id} — {['Yıllık tedarik', 'Dağıtım yenileme', 'Yeni ürün hattı'][index % 3]}",
            stage=["qualification", "proposal", "negotiation"][index % 3],
            amount=Decimal(25000 + (index * 1375)),
            expected_close_date=(now + timedelta(days=14 + (index % 90))).date(),
        ))
    db.add_all(opportunities)

    tasks: list[SalesTask] = []
    for index in range(1, 61):
        rep = reps[(index - 1) % len(reps)]
        customer = customers[(index - 1) % len(customers)]
        due_at = now - timedelta(days=2) if index == 1 else now + timedelta(days=(index % 21) - 7)
        tasks.append(SalesTask(
            id=stable_id("sales-task", index), organization_id=org.id, customer_id=customer.id,
            assigned_to_id=rep.id, created_by_id=rep.id,
            title="Geciken demo müşteri takibi" if index == 1 else f"{customer.external_id} için takip görevi {index:02d}",
            due_at=due_at, status="open" if index % 11 else "completed",
        ))
    db.add_all(tasks)

    visits: list[CustomerVisit] = []
    for index in range(1, 31):
        customer = customers[(index - 1) % len(customers)]
        rep = reps[(index - 1) % len(reps)]
        visits.append(CustomerVisit(
            id=stable_id("visit", index), organization_id=org.id, customer_id=customer.id,
            owner_id=rep.id, scheduled_at=now + timedelta(days=2 if index == 1 else 1 + index % 30),
            status="scheduled", notes="Kurgusal demo müşteri ziyareti.",
        ))
    db.add_all(visits)

    products: list[Product] = []
    stocks: list[StockRecord] = []
    for index in range(1, 21):
        product = Product(id=stable_id("product", index), organization_id=org.id,
                          sku=f"INF-{index:03d}", name=f"Infinity Kurumsal Ürün {index:02d}",
                          unit_price=Decimal(1500 + 325 * index))
        products.append(product)
        stocks.append(StockRecord(id=stable_id("stock", index), organization_id=org.id,
                                  product_id=product.id, warehouse="İstanbul Demo Deposu",
                                  quantity=2 if index == 1 else 20 + index, critical_quantity=10))
    db.add_all([*products, *stocks])
    db.flush()

    orders: list[SalesOrder] = []
    order_items: list[OrderItem] = []
    invoices: list[Invoice] = []
    for index in range(1, 86):
        customer = customers[(index * 2) % len(customers)]
        rep = reps[(index * 2) % len(reps)]
        order_id = stable_id("order", index)
        order = SalesOrder(id=order_id, organization_id=org.id, customer_id=customer.id,
                           owner_id=rep.id, order_number=f"ORD-{index:04d}",
                           status="shipped" if index % 4 else "processing",
                           ordered_at=now - timedelta(days=index % 60))
        orders.append(order)
        product = products[(index - 1) % len(products)]
        quantity = 2 + index % 5
        order_items.append(OrderItem(id=stable_id("order-item", index), order_id=order_id,
                                     product_id=product.id, quantity=quantity, unit_price=product.unit_price))
        invoices.append(Invoice(
            id=stable_id("invoice", index), organization_id=org.id, order_id=order_id,
            customer_id=customer.id, invoice_number=f"INV-{index:04d}",
            amount=product.unit_price * quantity,
            due_at=now - timedelta(days=14) if index == 1 else now + timedelta(days=10 + index % 45),
            payment_status=PaymentStatus.OVERDUE if index == 1 else PaymentStatus.UNPAID,
        ))
    db.add_all([*orders, *order_items, *invoices])
    db.flush()

    accounts: list[EmailAccount] = []
    for index, rep in enumerate(reps, start=1):
        accounts.append(EmailAccount(id=stable_id("email-account", index), organization_id=org.id,
                                     owner_id=rep.id, email_address=f"rep.{index:03d}@mail.infinity.invalid"))
    db.add_all(accounts)
    db.flush()
    threads: list[EmailThread] = []
    email_messages: list[EmailMessage] = []
    for index in range(1, 251):
        customer = customers[(index - 1) % len(customers)]
        account = accounts[(index - 1) % len(accounts)]
        thread_id = stable_id("email-thread", index)
        unanswered = index == 1
        threads.append(EmailThread(
            id=thread_id, organization_id=org.id, customer_id=customer.id, account_id=account.id,
            subject="Yanıt bekleyen demo teklif talebi" if unanswered else f"{customer.external_id} — demo yazışması {index:03d}",
            status="unanswered" if unanswered else "closed",
        ))
        email_messages.append(EmailMessage(
            id=stable_id("email-message", index), thread_id=thread_id,
            sender=f"yetkili.{index:03d}@customer-{index:03d}.invalid",
            recipient=account.email_address,
            body="Kurgusal demo: teklif talebimiz hakkında dönüş rica ederiz." if unanswered else
                 "Kurgusal demo yazışması; harici alıcı kullanılmaz.",
            sent_at=now - timedelta(days=6 if unanswered else index % 80),
            direction="inbound", status="unanswered" if unanswered else "received",
        ))
    db.add_all(threads)
    db.flush()
    db.add_all(email_messages)

    vehicles: list[Vehicle] = []
    locations: list[VehicleLocation] = []
    for index in range(1, 13):
        vehicle = Vehicle(id=stable_id("vehicle", index), organization_id=org.id,
                          vehicle_code=f"V-{index:03d}", fictional_plate=f"DEMO-{index:03d}", status="active")
        vehicles.append(vehicle)
        locations.append(VehicleLocation(id=stable_id("vehicle-location", index), vehicle_id=vehicle.id,
                                         city=cities[(index - 1) % len(cities)],
                                         latitude=Decimal("41.008200") + Decimal(index) / 1000,
                                         longitude=Decimal("28.978400") + Decimal(index) / 1000,
                                         captured_at=now - timedelta(minutes=index * 9)))
    db.add_all([*vehicles, *locations])

    shipments = []
    for index in range(1, 41):
        order = orders[index - 1]
        shipments.append(Shipment(
            id=stable_id("shipment", index), organization_id=org.id, order_id=order.id,
            customer_id=order.customer_id, shipment_number=f"SHP-{index:04d}",
            status="delayed" if index == 1 else ("delivered" if index % 3 == 0 else "in_transit"),
            expected_at=now - timedelta(days=3) if index == 1 else now + timedelta(days=index % 12),
            delivered_at=now - timedelta(days=1) if index % 3 == 0 else None,
        ))
    db.add_all(shipments)

    devices = []
    for index in range(1, 36):
        owner = reps[(index - 1) % len(reps)]
        devices.append(ManagedDevice(
            id=stable_id("device", index), organization_id=org.id, owner_id=owner.id,
            device_code=f"MDM-{index:04d}", platform=["Android", "iOS", "Windows"][index % 3],
            status="offline" if index == 1 else "online",
            last_seen_at=now - timedelta(days=3 if index == 1 else index % 2),
        ))
    db.add_all(devices)

    exec_user = next(user for user in users if user.role == Role.EXECUTIVE)
    knowledge_titles = [
        "Müşteri İletişim İlkeleri", "Teklif Onay Süreci", "İade Politikası", "Satış Ziyareti Rehberi",
        "Kişisel Veri İşleme İlkeleri", "Demo Ürün Kataloğu", "Sipariş Hazırlama Akışı", "Tahsilat Takip Rehberi",
        "Stok Eşik Değerleri", "Teslimat Eskalasyon Süreci", "Uzaktan Çalışma Politikası", "Bilgi Güvenliği Özeti",
        "Bayi İletişim Standardı", "Fiyatlandırma Esasları", "Satış Fırsatı Aşamaları", "Destek Talebi Süreci",
        "Cihaz Kullanım Politikası", "Seyahat Giderleri Esasları", "İzin Talep Akışı", "Kurgusal Şirket Hakkında",
    ]
    knowledge_docs = []
    knowledge_meta = []
    for index, title in enumerate(knowledge_titles, start=1):
        doc_id = stable_id("knowledge", index)
        knowledge_docs.append(KnowledgeDocument(
            id=doc_id, organization_id=org.id, owner_id=exec_user.id,
            title=title, content=f"{title}: Bu metin yalnızca Infinity AI kurgusal demo ortamı için hazırlanmıştır. "
                                "Gerçek şirket politikası değildir. İşlem öncesinde yetki ve kayıt doğrulaması yapılır.",
            access_scope="organization",
        ))
        knowledge_meta.append(KnowledgeDocumentMetadata(
            id=stable_id("knowledge-metadata", index), document_id=doc_id,
            key="demo_category", value={"category": "company_policy" if index % 2 else "product_info", "language": "tr"},
        ))
    phase04_knowledge = [
        (21, "Kurgusal Satış ve İndirim Politikası", "Demo politikası: Satış temsilcisi liste fiyatında en fazla yüzde 5 indirim önerebilir. Yüzde 5'i aşan indirim Satış Direktörü ve finans onayı gerektirir. Her teklif CRM fırsatında gerekçesiyle kaydedilir. Bu kural yalnızca kurgusal demo içindir."),
        (22, "Kurgusal İade Politikası", "Demo politikası: Standart ürünlerde teslimden itibaren 30 takvim günü içinde, kullanılmamış ve orijinal ambalajı korunmuş ürünler için iade talebi açılabilir. Özel üretim ve kişiye göre uyarlanan ürünler kapsam dışıdır. İade kabulü için kalite kontrol kaydı ve yetkili onayı gerekir. Bu kural gerçek şirket politikası değildir."),
        (23, "Kurgusal Müşteri Ziyareti Prosedürü", "Demo prosedürü: Ziyaret öncesi müşteri hedefini ve gündemi CRM görevine yazın. Ziyaret sonrası 1 iş günü içinde görüşme özeti, ihtiyaçlar, karar vericiler ve takip tarihi CRM aktivitesine kaydedilir. Randevu kesinleşmeden ziyaret gerçekleşti olarak işaretlenmez."),
        (24, "Kurgusal Şirket Çalışma İlkeleri", "Demo ilkeleri: Müşteri verisine yalnızca görev için gerekli kapsamda erişin; fiyat, stok ve tahsilat bilgisini kaynaktaki kayıtla doğrulayın; doğrulanmamış teslim tarihi veya indirim sözü vermeyin; müşteri iletişimini CRM'de kayıt altına alın. Bu metin kurgusal eğitim içeriğidir."),
        (25, "Kurgusal Ürün Bilgisi Rehberi", "Demo ürün rehberi: Ürün adı, SKU, teknik özellik ve stok durumu ERP ürün/stok kayıtlarından doğrulanmalıdır. Kritik stok seviyesindeki ürün için müşteriye kesin teslim tarihi verilmez; sevkiyat planı ayrıca doğrulanır. Ürün/özellik bilgisi bulunamazsa yanıt uydurulmaz ve eksik kaynak açıkça belirtilir."),
        (26, "Kurgusal Sipariş Hazırlama Akışı", "Demo akışı: Sipariş miktarı ve teslimat adresi müşteriyle doğrulanır; stok durumu ERP'den kontrol edilir; onaylanan sipariş yerel demo sistemine kaydedilir. Fatura ve sipariş tutarı tahsilat anlamına gelmez. Teslim tarihi, sevkiyat kaydı mevcut değilse kesinleştirilmez."),
        (27, "Kurgusal Tahsilat Takip Rehberi", "Demo rehberi: Vade geçmiş fatura kaydı ilgili hesap sahibi tarafından müşteriyle nazikçe doğrulanır. Kısmi ödeme bakiyesi ayrı ödeme defteri olmadan hesaplanmaz. Ödeme sözü ve takip tarihi CRM'e yazılır; finans onayı gerektiren düzeltmeler otomatik yapılmaz."),
    ]
    for index, title, content in phase04_knowledge:
        doc_id = stable_id("knowledge", index)
        knowledge_docs.append(KnowledgeDocument(id=doc_id, organization_id=org.id, owner_id=exec_user.id,
            title=title, content=content, access_scope="organization"))
        knowledge_meta.append(KnowledgeDocumentMetadata(id=stable_id("knowledge-metadata", index),
            document_id=doc_id, key="demo_category", value={"category": "company_policy", "language": "tr"}))
    db.add_all(knowledge_docs)
    db.flush()
    db.add_all(knowledge_meta)
    assistant_id = exec_assistant.id
    db.add_all([
        Reminder(id=stable_id("reminder", "assistant-weekly"), organization_id=org.id, user_id=assistant_id,
                 title="Haftalık demo iş akışı kontrolü", due_at=now + timedelta(days=2)),
        AuditLog(id=stable_id("audit", "demo-seed"), organization_id=org.id, actor_user_id=None,
                 action="demo.seed.completed", entity_type="organization", entity_id=org.id,
                 details={"seed": settings.demo_seed, "fictional": True}),
    ])
    db.commit()
    return _summary(db, org.id)
