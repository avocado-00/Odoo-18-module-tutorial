# Room and Equipment Booking

An Odoo 18 addon for internal users to reserve shared rooms and equipment. The standard booking action opens in a **list view** first; users can switch to the Calendar view to review schedules.

## Features

- Create, read, and update bookings. Booking users can read the full schedule and edit their own bookings; booking managers can configure resources and delete bookings.
- Resource availability uses a weekly day selection, local opening and closing hours, and an IANA timezone per resource.
- Requested and confirmed bookings reserve a resource. Overlapping slots for the same resource are rejected. A PostgreSQL transaction advisory lock serializes competing writes for that resource before the overlap check.
- Booking lifecycle is enforced in the model: new bookings start as Requested; Requested can become Confirmed or Cancelled; Confirmed can become Cancelled or Completed. Cancelled and completed bookings no longer block future availability.
- Confirming a booking creates or updates an Odoo Calendar event. Cancelling it removes the linked event.
- Quick Book sends a natural-language request to a configurable OpenAI-compatible Chat Completions endpoint, then fills a review form. It never creates a booking until the user checks the extracted resource, title, purpose, and times and presses **Create Booking**.
- A scheduled job checks every 15 minutes for confirmed bookings starting within 30 minutes. If a booking is confirmed within that window, its activity is created immediately. Each booking gets at most one Odoo to-do activity for its current start time; rescheduling removes the old reminder and resets the flag.
- Booking messages and activities use Odoo's mail thread and activity system.

## Setup

1. Install the addon and assign **Booking User** or **Booking Manager** under the user's access rights. Managers inherit user access.
2. As a Booking Manager, create resources. Set the timezone, available days, and local available-from/to hours. The default schedule is Monday–Friday, 09:00–17:00 in the manager's timezone.
3. To enable AI parsing, set `ROOM_BOOKING_OPENAI_API_KEY` in the Odoo server environment. Optional settings are `ROOM_BOOKING_OPENAI_BASE_URL` (defaults to `https://api.openai.com/v1/chat/completions`) and `ROOM_BOOKING_OPENAI_MODEL` (defaults to `gpt-4o-mini`). Restart Odoo after setting environment variables.
4. Open **Resource Booking → Quick Book**, describe a request, choose **Interpret Request**, review the fields, and create the booking. Users can open the selected resource's calendar from the wizard.

## Design decisions and trade-offs

- **Native Odoo views:** The list is the default as required by the brief. Calendar, form, search filters, status badges, chatter, and activities use Odoo's standard views so the module stays maintainable and fits the backend.
- **Calendar integration:** Only confirmed bookings become `calendar.event` records, so unapproved requests do not appear as reserved calendar time. Cancelling removes the linked event. The booking remains the source of truth.
- **AI boundary:** The external model extracts structured intent; the user reviews every value, and normal model validation still rejects conflicts or out-of-hours slots. If AI is not configured or unavailable, Quick Book reports the issue rather than silently claiming to parse with AI. The request text and resource names are sent to the configured AI endpoint; do not include confidential details unless that endpoint is approved for them.
- **Reminder trade-off:** Reminders are in-app activities assigned to the organizer, not email or push notifications. The scheduled job runs every 15 minutes and sends at most one reminder per booking.
- **Availability simplification:** A resource has one daily availability window and one timezone, with the same hours applied on each selected weekday. Bookings cannot cross local midnight. Holiday calendars, split shifts, setup buffers, capacity-based resource combinations, recurrence, and approval routing are out of scope.
- **Concurrency:** A transaction-scoped advisory lock plus an overlap query prevents two concurrent booking transactions from reserving the same resource/time. This relies on PostgreSQL, which Odoo uses.
- **Multi-company:** The addon does not add company-specific resource or booking rules; access is controlled by the two addon groups and booking ownership.

## Example request

> Book Conference Room A tomorrow from 2:00 PM to 3:00 PM for a project review.

The assistant proposes values in the user's timezone. The booking is created in Requested state only after confirmation, then checked against resource hours and other active bookings.
