# Roots Room and Equipment Booking

An Odoo 18 addon for internal users to reserve shared rooms and equipment. Bookings opens in a **list view** with New Booking, status badges, and filters. Switch to Calendar for a weekly schedule grouped by resource color.

## Features

- Booking users can read the full schedule and create or edit their own bookings. Booking managers can manage resources, complete bookings, and delete them.
- Resource availability uses a weekly day selection, local opening and closing hours, and an IANA timezone per resource.
- Requested and confirmed bookings reserve a resource. The booking form shows the selected resource's hours and active reservations for the start date. Hours use the resource's time zone. Reservation timestamps use the viewer's Odoo time zone.
- Booking lifecycle is enforced in the model: new bookings start as Requested; Requested can become Confirmed or Cancelled; Confirmed can become Cancelled or Completed. Cancelled and completed bookings no longer block future availability.
- Confirming a booking creates or updates an Odoo Calendar event. Cancelling it removes the linked event.
- A scheduled job checks every 15 minutes for confirmed bookings starting within 30 minutes. Confirming within that window creates the activity immediately. Rescheduling, cancelling, or completing a booking clears its pending reminder.
- Booking messages and activities use Odoo's mail thread and activity system.

## Setup

For a fresh laptop setup with Docker, follow the [project README](../README.md#run-roots-booking-on-your-laptop).

1. Install the addon and assign **Booking User** or **Booking Manager** under the user's access rights. Managers inherit user access. To convert a portal test account, sign in as an administrator and open its user form in developer mode (append `?debug=1` to the form URL). Under **Access Rights → User Type**, select **Internal User**, then choose **Booking User** under **Productivity** and save. Sign back in with the test account.
2. As a Booking Manager, create resources. Set the timezone, available days, and local available-from/to hours. The default schedule is Monday–Friday, 09:00–17:00 in the manager's timezone.

## Data model and scheduling

Each `room.booking.resource` holds one room or piece of equipment, its time zone, and its weekly opening hours. Each `room.booking` links one organizer and one resource to a start, end, purpose, and state. Odoo stores timestamps in UTC. The reservation form displays the user's local time, and availability checks use the resource's local time. A confirmed booking links to one Calendar event. Chatter records the author and time of changes to the state, resource, and dates. The activity mixin assigns upcoming reminders to the organizer.

**Find Next Slot** searches from the entered start through 90 local calendar dates. It preserves the requested duration, skips closed hours and active reservations, and fills the earliest available start and end into the form. The user reviews and saves the suggestion. Saving checks availability again in case another person reserved the slot first.

**Trade-off for the assessment.** We chose direct slot suggestions over paid LLM-based text entry. The reviewer can run the entire flow locally with no API key, credits, or external service. The helper solves one specific problem: given this resource, start, and duration, when can I book it? Users enter the booking details in the standard form.

## Design decisions and trade-offs

- **Native Odoo views.** The list opens first for fast scanning and filtering. Status badges pair text with color. The calendar shows Requested and Confirmed reservations with a color and filter for each resource. The list includes Completed and Cancelled bookings for reference.
- **Visual design.** The Roots website's white navigation, indigo actions, and bright yellow accents carry through to the booking workspace. Rounded action buttons follow the same visual style. Odoo's native status colors still convey booking state.
- **Calendar integration:** Only confirmed bookings become `calendar.event` records, so unapproved requests do not appear as reserved calendar time. Cancelling removes the linked event. The booking remains the source of truth.
- **Reminder trade-off.** The organizer has at most one pending booking reminder. The job runs every 15 minutes, so the exact lead time varies.
- **Availability simplification:** A resource has one daily availability window and one timezone, with the same hours applied on each selected weekday. Bookings cannot cross local midnight. Holiday calendars, split shifts, setup buffers, capacity-based resource combinations, recurrence, and approval routing are out of scope.
- **Concurrency.** Reserving a resource updates its PostgreSQL row before checking for overlapping bookings. If another transaction has already updated that row since the current transaction's snapshot, Odoo retries the request against a newer snapshot. Reservations for different resources can proceed independently.
- **Multi-company:** The addon does not add company-specific resource or booking rules; access is controlled by the two addon groups and booking ownership.

## Tests

Run the booking regression tests against a development database with `odoo-bin -d <database> -u room_booking --test-tags /room_booking --stop-after-init`.

## Test the booking workflow in Odoo

**Roots Booking → Resources** includes three editable examples for the assessment. Conference Room A seats eight, Huddle Room seats four, and Portable Projector represents one shared unit. Each resource starts with Monday–Friday availability from 09:00 to 17:00 in Asia/Bangkok. A Booking Manager can rename or archive the examples and adjust their schedules.

Sign in as a Booking Manager, set your user time zone to Asia/Bangkok, and choose a future Monday with free slots.

| Check | Steps and expected result |
| --- | --- |
| List, create, read, edit | Open **Roots Booking → Bookings**. The list opens first. Choose **New Booking**, enter a title and purpose, select Conference Room A and reserve 10:00–11:00 on your chosen Monday. Save, reopen and edit the purpose. The badge reads **Requested**. Use the Requested and My Bookings filters to find it. |
| Availability and conflicts | Start another booking for the same room and date. The inline schedule shows the first booking. Try 10:30–11:30 and expect an overlap error. Change to Huddle Room and save the same slot successfully. For the projector, try Monday 08:00–09:00 and Saturday 10:00–11:00. Both are rejected. |
| Calendar and lifecycle | Confirm the first booking. Switch from list to the weekly Calendar and navigate to that Monday. Verify the room and time. Open the booking form's linked Odoo Calendar event. Cancel the booking and verify the event is removed and the room can be rebooked at 10:00. Confirm the Huddle Room booking and select **Mark Completed**. Both closed bookings remain searchable in the list. |
| Permissions and deletion | In Settings, assign a second internal account **Booking User**. Sign in as that user in a private browser window. Read the manager's schedule, create and edit your own booking, and check that editing someone else's booking and deleting bookings are restricted. Back as manager, delete a disposable test booking from its action menu. |
| In-app reminder | During an open window, confirm a free booking starting 15–20 minutes from now. The organizer gets a to-do in the booking's chatter. Cancel it and verify the pending reminder disappears. To exercise the scheduled path, confirm more than 30 minutes ahead, leave Odoo running, and check again during the last 15 minutes before the start. The scheduler runs every 15 minutes. If testing after hours, use a temporary resource open on the current day and covering the test slot. |

## Reviewer walkthrough

1. Follow the fresh reviewer demo instructions in the project README. Set your user time zone to Asia/Bangkok. Open **ERP project review** to find the sample Monday and its 10:00–11:00 reservation in Conference Room A.
2. Click **New Booking**. For that room and date enter 10:30–11:30 and click **Find Next Slot**. Expect 11:00–12:00. Enter a title and purpose, then save. The adjacent bookings should both appear on the schedule.
3. Open the new booking and confirm it. Change its dates to a free time, save, then cancel. Inspect the chatter for the actor and the changes. Start another booking in the cancelled slot and check that the finder accepts it.
4. Try Friday 16:00–18:00 in the same room. Saving should reject the closing-time overrun. Click **Find Next Slot** and verify that the two-hour suggestion falls within the next open day's hours.
