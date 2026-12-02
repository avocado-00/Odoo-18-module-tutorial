# Roots Room and Equipment Booking

An Odoo 18 addon for internal users to reserve shared rooms and equipment. Bookings opens in a **list view** with New Booking, Quick Book, status badges, and filters. Switch to Calendar for a weekly schedule grouped by resource color.

## Features

- Booking users can read the full schedule and create or edit their own bookings. Booking managers can manage resources, complete bookings, and delete them.
- Resource availability uses a weekly day selection, local opening and closing hours, and an IANA timezone per resource.
- Requested and confirmed bookings reserve a resource. The booking form and Quick Book show the selected resource's hours and active reservations for the start date. Hours use the resource's time zone. Reservation timestamps use the viewer's Odoo time zone.
- Booking lifecycle is enforced in the model: new bookings start as Requested; Requested can become Confirmed or Cancelled; Confirmed can become Cancelled or Completed. Cancelled and completed bookings no longer block future availability.
- Confirming a booking creates or updates an Odoo Calendar event. Cancelling it removes the linked event.
- Quick Book sends a natural-language request to a configurable OpenAI-compatible Chat Completions endpoint, then fills a review form. It never creates a booking until the user checks the extracted resource, title, purpose, and times and presses **Create Booking**.
- A scheduled job checks every 15 minutes for confirmed bookings starting within 30 minutes. Confirming within that window creates the activity immediately. Rescheduling, cancelling, or completing a booking clears its pending reminder.
- Booking messages and activities use Odoo's mail thread and activity system.

## Setup

For a fresh laptop setup with Docker, follow the [project README](../README.md#run-roots-booking-on-your-laptop).

1. Install the addon and assign **Booking User** or **Booking Manager** under the user's access rights. Managers inherit user access.
2. As a Booking Manager, create resources. Set the timezone, available days, and local available-from/to hours. The default schedule is Monday–Friday, 09:00–17:00 in the manager's timezone.
3. To enable AI parsing, set `ROOM_BOOKING_OPENAI_API_KEY` in the Odoo server environment. Optional settings are `ROOM_BOOKING_OPENAI_BASE_URL` (defaults to `https://api.openai.com/v1/chat/completions`) and `ROOM_BOOKING_OPENAI_MODEL` (defaults to `gpt-4o-mini`). Restart Odoo after setting environment variables.
4. Open **Quick Book** from the booking list or the Roots Booking menu, describe a request, and choose **Interpret Request**. Review and edit the proposed details next to the resource schedule, then choose **Create Booking**. **Edit Request** returns to the prompt.

## Design decisions and trade-offs

- **Native Odoo views.** The list opens first for fast scanning and filtering. Status badges pair text with color. The calendar shows Requested and Confirmed reservations with a color and filter for each resource. The list includes Completed and Cancelled bookings for reference.
- **Visual design.** The Roots website's white navigation, indigo actions, and bright yellow accents carry through to the booking workspace. Rounded action buttons follow the same visual style. Odoo's native status colors still convey booking state.
- **Calendar integration:** Only confirmed bookings become `calendar.event` records, so unapproved requests do not appear as reserved calendar time. Cancelling removes the linked event. The booking remains the source of truth.
- **AI boundary:** The external model extracts structured intent; the user reviews every value, and normal model validation still rejects conflicts or out-of-hours slots. If AI is not configured or unavailable, Quick Book reports the issue rather than silently claiming to parse with AI. The request text and resource names are sent to the configured AI endpoint; do not include confidential details unless that endpoint is approved for them.
- **Reminder trade-off.** The organizer has at most one pending booking reminder. The job runs every 15 minutes, so the exact lead time varies.
- **Availability simplification:** A resource has one daily availability window and one timezone, with the same hours applied on each selected weekday. Bookings cannot cross local midnight. Holiday calendars, split shifts, setup buffers, capacity-based resource combinations, recurrence, and approval routing are out of scope.
- **Concurrency.** Reserving a resource updates its PostgreSQL row before checking for overlapping bookings. If another transaction has already updated that row since the current transaction's snapshot, Odoo retries the request against a newer snapshot. Reservations for different resources can proceed independently.
- **Multi-company:** The addon does not add company-specific resource or booking rules; access is controlled by the two addon groups and booking ownership.

## Example request

> Book Conference Room A tomorrow from 2:00 PM to 3:00 PM for a project review.

The assistant proposes values in the user's timezone. The booking is created in Requested state only after confirmation, then checked against resource hours and other active bookings.

## Tests

Run the booking regression tests against a development database with `odoo-bin -d <database> -u room_booking --test-tags /room_booking --stop-after-init`. Quick Book tests use a local mock response and require no provider credentials.

## Test the booking workflow in Odoo

**Roots Booking → Resources** includes three editable examples for the assessment. Conference Room A seats eight, Huddle Room seats four, and Portable Projector represents one shared unit. Each resource starts with Monday–Friday availability from 09:00 to 17:00 in Asia/Bangkok. A Booking Manager can rename or archive the examples and adjust their schedules.

Sign in as a Booking Manager, set your user time zone to Asia/Bangkok, and choose a future Monday with free slots.

| Check | Steps and expected result |
| --- | --- |
| List, create, read, edit | Open **Roots Booking → Bookings**. The list opens first. Choose **New Booking**, enter a title and purpose, select Conference Room A and reserve 10:00–11:00 on your chosen Monday. Save, reopen and edit the purpose. The badge reads **Requested**. Use the Requested and My Bookings filters to find it. |
| Availability and conflicts | Start another booking for the same room and date. The inline schedule shows the first booking. Try 10:30–11:30 and expect an overlap error. Change to Huddle Room and save the same slot successfully. For the projector, try Monday 08:00–09:00 and Saturday 10:00–11:00. Both are rejected. |
| Calendar and lifecycle | Confirm the first booking. Switch from list to the weekly Calendar and navigate to that Monday. Verify the room and time. Open the booking form's linked Odoo Calendar event. Cancel the booking and verify the event is removed and the room can be rebooked at 10:00. Confirm the Huddle Room booking and select **Mark Completed**. Both closed bookings remain searchable in the list. |
| Permissions and deletion | In Settings, assign a second internal account **Booking User**. Sign in as that user in a private browser window. Read the manager's schedule, create and edit your own booking, and check that editing someone else's booking and deleting bookings are restricted. Back as manager, delete a disposable test booking from its action menu. |
| Quick Book | With the AI key configured, open **Quick Book** and enter “Reserve Portable Projector next Monday from 2 PM to 3 PM for training.” Select **Interpret Request**. Review the date, resource and schedule. Close once and verify the list has no new booking. Repeat, edit the suggested title and choose **Create Booking**. One Requested booking appears with the edited title. |
| In-app reminder | During an open window, confirm a free booking starting 15–20 minutes from now. The organizer gets a to-do in the booking's chatter. Cancel it and verify the pending reminder disappears. To exercise the scheduled path, confirm more than 30 minutes ahead, leave Odoo running, and check again during the last 15 minutes before the start. The scheduler runs every 15 minutes. If testing after hours, use a temporary resource open on the current day and covering the test slot. |
