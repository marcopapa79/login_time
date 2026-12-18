# Extra Off API Manual

## Purpose

Use this flow to add annual leave, sick leave, or other `OFF` entries that must appear in Quixant Hub Monthly Report under `Miscellaneous (TRR "Day Off") - GC`.

## Verified Request Flow

The portal creates a server-side GUID before inserting a new extra-hours record.

1. Authenticate through `POST /api/login`.
2. Request a new entry identifier with `GET /api/tickets/newguid`.
3. Read the `guid` value from the response.
4. Send `POST /api/extrahours/add` with this JSON payload:

```json
{
  "uuid": "<guid returned by /api/tickets/newguid>",
  "id_clockify_task": "652434fef8763231c98909ee",
  "hours": 4,
  "log_date_start": "01/09/2026",
  "log_date_end": "01/09/2026",
  "description": "Annual leave"
}
```

`id_clockify_task` must correspond to the selected leave type. For `Annual Leave`, the verified ID is `652434fef8763231c98909ee`.

## Important Rules

- Do not send an empty `uuid` for a new extra-off entry. The API may return success, but the entry may not appear in Monthly Report.
- `uuid` is the new record GUID from `/api/tickets/newguid`; it is not the Clockify user UUID.
- Send `log_date_start` and `log_date_end` in `dd/mm/yyyy` format.
- Use the lowercase field names shown above. They mirror the Quixant Hub `/admin/ExtraHours` page JavaScript.
- A response containing `This entry is locked` means that an entry already exists for that date/type; do not create a duplicate.

## Others (Internal Meeting, Training, ...)

The portal Extra Hours page has two tabs: **Off** and **Others**. The app sends Others rows
(ticket `OTHERS`, `entry_type` = `others`, category in `off_type`) with the same flow and payload,
changing only `id_clockify_task`:

| Category | id_clockify_task |
|----------|------------------|
| Internal Meeting | `64e6345e97f5910c716e1a16` |
| Customer Meeting | `64e6344d66b77570d7510aaf` |
| Customer Support | `64e6345466b77570d7510ba9` |
| Training | `64e6348866b77570d7511303` |
| Research | `64e6346debeee150226d337c` |
| Administration | `64e634463e2c1102ee9ab801` |
| Demos | `64e63459ebeee150226d30f6` |
| Suppliers | `64e6347894577124655aab45` |
| Trade Show | `64e63480ebeee150226d35a2` |

Not yet captured from the portal page (18/12/2026): after the first send, check that the entry appears
in the Others tab. Others hours count as work in the dashboard, not as absence.

## Verification

After a successful request, open Monthly Report for the matching month. The hours should appear under `Miscellaneous (TRR "Day Off") - GC` and contribute to `Total/Resource`.
