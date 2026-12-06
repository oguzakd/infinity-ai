# Roles and permissions

The API identifies a user from a signed JWT plus a live, non-revoked database session. Callers cannot provide a user ID or role to widen access. Organization scope is applied to business queries; private conversations and pending actions are additionally restricted to their owner. The centralized rules are implemented in `backend/app/services/permissions.py` and rechecked by CRM/ERP/mail tools and approval execution. Agent/tool metadata is not an authorization boundary by itself.

| Role | Default data scope | CRM and reporting behavior |
| --- | --- | --- |
| `EXECUTIVE` | Authorized records in own organization | Organization-wide reports, fleet/shipment/device records, and sole role permitted to prepare/approve simulated WhatsApp actions. |
| `EXECUTIVE_ASSISTANT` | Explicit user-specific `PermissionPolicy` grants within own organization | No implicit executive impersonation. Seed contains explicit Phase 04 read grants; WhatsApp is hard-blocked to the executive role. |
| `SALES_DIRECTOR` | Own organization and department | Department customer/shipments, reports, location, fleet, and device reads. |
| `SALES_REPRESENTATIVE` | Own organization, assigned customers, owned activities/tasks | Assigned-customer location/shipment reads and own reminders/reports; no vehicle/MDM or unassigned-customer access. |

All roles see only their own conversations and pending actions. Tool handlers apply the same backend permissions as API endpoints; hiding a screen is not an authorization boundary. Approval execution checks requester ownership, action integrity hash, customer scope, required permission, expiry, and a conditional pending-state transition before writing an activity.

`erp.read`, `mail.read`, `mail.send.prepare`, `mail.send.approve`, CRM task grants, `reports.read`, `knowledge.read`, reminder grants, voice grants, `location.read`, `vehicle.read`, `shipment.read`, and `mdm.read` are distinct checks. Email visibility is further restricted to assigned customer accounts; report files are owner-only and attachments recheck the same owner and organization. Demo event triggers are executive-only and disabled outside local demo development/test. Tests exercise authentication, ownership, department/org boundaries, document access, approvals, expiry, and duplicate execution.
