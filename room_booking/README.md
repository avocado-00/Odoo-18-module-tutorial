# Roots Room and Equipment Booking

Roots Booking is an Odoo 18 addon for internal teams sharing rooms and equipment. Open **Bookings** to see upcoming reservations, choose **New Booking** to reserve a resource, or switch to the weekly calendar to compare schedules. The assessment extensions are Odoo Calendar and chatter integration, plus scheduled activity reminders.

## Data model and lifecycle

A resource (`room.booking.resource`) owns its location, capacity, time zone, and weekly opening hours. A booking (`room.booking`) links one resource and one organizer to a title, purpose, start, end, and state. Keeping hours on the resource lets every booking use the same availability rules. Odoo stores timestamps in UTC, checks business hours in the resource’s local time, and displays bookings in the viewer’s time zone.

| State | Holds the resource? | Available transitions | Calendar behavior |
| --- | --- | --- | --- |
| Requested | Yes | Confirm or cancel | Visible in the booking calendar immediately |
| Confirmed | Yes | Cancel or mark completed | Creates a linked Odoo Calendar event and updates it when the booking changes |
| Cancelled | No | Final | Removes the linked event and releases the time |
| Completed | No | Final | Retains the event as a record of the meeting |

Saving a new booking makes it Requested. Giving a request an immediate hold prevents two people from preparing for the same slot. Booking Users can read the shared schedule and create, edit, confirm, or cancel their own reservations. Booking Managers can manage resources, act on other users’ bookings, mark them completed, and delete them. Cancellation preserves history in chatter.

## Design decisions and trade-offs

| Choice | Reason and consequence |
| --- | --- |
| List first, calendar one click away | The list makes titles, times, and status easy to scan. The weekly calendar shows occupied time by resource. Text badges, an explicit **Save** button, a **Saved** indicator, and **Back** clarify what happened. Roots colors identify the workspace while familiar Odoo controls keep it easy to navigate. |
| Enforce conflicts in the model | Forms and API calls share the same checks. Two intervals overlap when each starts before the other ends, so 10:00–11:00 and 11:00–12:00 can both succeed. Updating the resource row serializes competing reservations. Odoo can then retry a stale transaction and check the winning reservation. Contention is local to the resource. |
| Offer a concrete next slot | **Find Next Slot** preserves the selected resource and duration, and searches 90 local dates from the entered start. The limit bounds the search cost. The suggestion fills the form for review. Saving checks availability again because someone else could book it in the meantime. |
| Keep scheduling local | Natural-language entry and paid LLM APIs were intentionally omitted. The resource, start, and duration already determine the earliest free time. A deterministic search gives a reproducible answer without credentials, usage fees, or sending booking details outside Odoo. |
| Reuse Calendar, chatter, and activities | The booking controls the linked event. Scheduling changes belong on the booking so conflict checks run. Direct Calendar edits do not write back. Chatter records who changed the resource, dates, or state. One in-app to-do reminds the organizer without requiring an email service. |
| Poll for reminders every 15 minutes | The scheduler looks 30 minutes ahead. Confirming inside that window schedules the activity immediately. Polling avoids a separate job per booking. Delivery time depends on Odoo running and the scheduler executing before the start. |

## Intentional scope limits

- **One resource per booking.** Capacity describes a room or item. Each reservation occupies the whole resource. Seat sharing, equipment bundles, and pooled inventory would need quantity or multi-resource allocation rules.
- **One opening window on each selected weekday.** The window is the same for all enabled days. Bookings must fit within one local date. Split shifts, holidays, overnight stays, and setup buffers would require exceptions or additional intervals that the office-room workflow does not use.
- **One occurrence at a time.** Recurring series are omitted because the application would need a policy for a series with only some dates available.
- **One shared internal schedule.** Group membership and booking ownership control access. This assumes colleagues may see each other’s reservations. Company-specific isolation and public or portal booking would require a different visibility policy.
- **Organizer confirmation and manual completion.** There is no separate approval chain or automatic no-show cancellation. The assessment specifies no approver or attendance signal that would justify either decision.

## Setup

For a fresh laptop setup with Docker, follow the [project README](../README.md#run-roots-booking-on-your-laptop).

1. Install the addon and assign **Booking User** or **Booking Manager** under the user's access rights. Managers inherit user access. To convert a portal test account, sign in as an administrator and open its user form in developer mode (append `?debug=1` to the form URL). Under **Access Rights → User Type**, select **Internal User**, then choose **Booking User** under **Productivity** and save. Sign back in with the test account.
2. As a Booking Manager, create resources. Set the timezone, available days, and local available-from/to hours. The default schedule is Monday–Friday, 09:00–17:00 in the manager's timezone.

## Tests

Run the booking suite on a development database with `odoo-bin -d <database> -u room_booking --test-tags /room_booking --stop-after-init`. It exercises permissions, lifecycle, chatter attribution, adjacent and overlapping reservations, closed hours, slot suggestions across weekends and a clock change, Calendar event cleanup, and reminder deduplication.

## Test the booking workflow in Odoo

1. Sign in as a Booking Manager. Open **Resources** and check the three editable starter resources. Conference Room A seats eight, Huddle Room seats four, and Portable Projector represents one unit. All three open Monday–Friday, 09:00–17:00 Bangkok time.
2. Sign in as a second internal **Booking User**. Create, reopen, and edit your own booking. Use **My Bookings** to find it. Try editing another organizer’s booking or deleting your own. Odoo should restrict both. As manager, delete a disposable test booking.
3. Confirm a free booking starting in 15–20 minutes during opening hours. Check the organizer’s activity in chatter, then cancel and verify it clears. For the scheduled path, confirm more than 30 minutes ahead and leave Odoo running through the reminder window.

## Reviewer walkthrough

1. Follow the fresh reviewer demo instructions in the project README. Set your user time zone to Asia/Bangkok. Open **ERP project review** to find the sample Monday and its 10:00–11:00 reservation in Conference Room A.
2. Click **New Booking**. For that room and date enter 10:30–11:30 and click **Find Next Slot**. Expect 11:00–12:00. Enter a title and purpose, then save. The adjacent bookings should both appear on the schedule.
3. Open the new booking and confirm it. Change its dates to a free time, save, then cancel. Inspect the chatter for the actor and the changes. Start another booking in the cancelled slot and check that the finder accepts it.
4. Try Friday 16:00–18:00 in the same room. Saving should reject the closing-time overrun. Click **Find Next Slot** and verify that the two-hour suggestion falls within the next open day's hours.
