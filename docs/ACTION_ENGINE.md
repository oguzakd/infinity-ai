# Action engine

The Phase 03 action path separates preparation from execution:

1. An authorized typed tool validates input and resolves visible records.
2. A prepare call stores an expiring pending action with canonical payload hash, idempotency key, and a human-readable preview. Preparation does not mutate the business record.
3. The authenticated owner approves through `/api/v1/crm/actions/{id}/approve`.
4. The handler rechecks organization, owner, permission, expiry, payload hash, and pending state. A conditional state transition and business write share a transaction.
5. The write and audit record commit together. Duplicate/concurrent execution is rejected or returns the existing terminal state without writing twice.

Supported action types:

- `crm_create_activity`: records a simulated CRM activity.
- `crm_create_task`: creates a local CRM sales task.
- `mail_simulated_send`: adds a sent-status message to the local simulated outbox after restricting the recipient to a fictional `.invalid` address.
- `reminder_create`, `reminder_update`, `reminder_cancel`: mutates only the caller's reminder after approval; customer scope is checked again at approval.
- `whatsapp_simulated_send`: executive-only approval writes a local `whatsapp_outbox` row to a configured fictional recipient; no WhatsApp delivery occurs.

Simulated mail may attach an owner-scoped generated report; its file reference and size are revalidated at approval and persisted in `email_attachments`. WhatsApp report attachments use the same owner/scope/size checks and persist the artifact reference in the outbox row.

No email, CRM, or other external provider is called. Demo notifications have no approval side effect. Pending actions are scoped to the requesting user. Rejected/expired actions do not create business records. Audit rows identify the actor and the resulting local record.

The current actions API is named under `/api/v1/crm/actions` for compatibility with the Phase 02 client, even though it also handles the simulated mail action. No generic external action dispatcher is enabled.
