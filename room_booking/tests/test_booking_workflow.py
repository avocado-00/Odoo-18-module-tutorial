from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestBookingWorkflow(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.env["res.users"].with_context(no_reset_password=True).create({
            "name": "Booking Test User",
            "login": "room_booking_test_user",
            "tz": "Asia/Bangkok",
            "groups_id": [Command.set([cls.env.ref("room_booking.group_room_booking_user").id])],
        })
        cls.resource = cls.env["room.booking.resource"].create({
            "name": "Conference Room",
            "timezone": "Asia/Bangkok",
        })
        cls.bookings = cls.env["room.booking"].with_user(cls.user)
        cls.start = datetime(2030, 1, 7, 3)
        cls.booking_values = {
            "name": "Project review",
            "resource_id": cls.resource.id,
            "start_datetime": cls.start,
            "end_datetime": cls.start + timedelta(hours=1),
            "purpose": "Review the project",
        }

    def test_schedule_preview_uses_resource_date_and_active_reservations(self):
        booking = self.bookings.create(self.booking_values)
        candidate = self.bookings.new(self.booking_values)
        self.assertIn("09:00–17:00 (Asia/Bangkok)", candidate.schedule_hours)
        self.assertEqual(candidate.schedule_booking_ids._origin, booking)
        self.assertFalse(booking.schedule_booking_ids)
        self.assertFalse(self.bookings.new({
            **self.booking_values, "start_datetime": self.start - timedelta(hours=12),
        }).schedule_booking_ids)
        with self.assertRaisesRegex(ValidationError, "already has a booking"):
            with self.cr.savepoint():
                self.bookings.create(self.booking_values)
        booking.action_cancel()
        self.assertFalse(self.bookings.new(self.booking_values, ref="after_cancel").schedule_booking_ids)

    def test_booking_user_cannot_create_for_another_organizer_or_complete(self):
        with self.assertRaises(AccessError):
            self.bookings.create({**self.booking_values, "user_id": self.env.user.id})
        booking = self.bookings.with_context(default_state="confirmed").create(self.booking_values)
        self.assertEqual(booking.state, "requested")
        with self.assertRaises(AccessError):
            booking.user_id = self.env.user.id
        with self.assertRaises(AccessError):
            booking.reminder_sent = True
        booking.action_confirm()
        with self.assertRaises(AccessError):
            booking.action_complete()

    def test_booking_manager_can_manage_bookings_and_user_can_only_read_other_bookings(self):
        manager = self.env["res.users"].with_context(no_reset_password=True).create({
            "name": "Booking Test Manager",
            "login": "room_booking_test_manager",
            "groups_id": [Command.set([self.env.ref("room_booking.group_room_booking_manager").id])],
        })
        booking = self.bookings.with_user(manager).create(self.booking_values)
        other_booking = booking.with_user(self.user)
        self.assertEqual(other_booking.name, self.booking_values["name"])
        with self.assertRaises(AccessError):
            other_booking.name = "Unauthorized edit"
        with self.assertRaises(AccessError):
            other_booking.unlink()
        with self.assertRaises(UserError):
            booking.state = "completed"
        booking.name = "Manager edited this booking"
        booking.action_confirm()
        booking.action_complete()
        self.assertEqual(booking.state, "completed")
        booking.unlink()
        self.assertFalse(booking.exists())

    def test_availability_rejects_closed_days_and_out_of_hours(self):
        for offset, message in (
            (timedelta(days=-1), "not available on that day"),
            (timedelta(hours=-2), "Choose a time within"),
        ):
            with self.assertRaisesRegex(ValidationError, message):
                with self.cr.savepoint():
                    self.bookings.create({
                        **self.booking_values,
                        "start_datetime": self.start + offset,
                        "end_datetime": self.start + offset + timedelta(hours=1),
                    })

    def test_cancellation_removes_calendar_event_and_pending_reminder(self):
        booking = self.bookings.create(self.booking_values)
        with patch.object(fields.Datetime, "now", return_value=self.start - timedelta(hours=1)):
            booking.action_confirm()
        self.assertFalse(booking.activity_ids)
        with patch.object(fields.Datetime, "now", return_value=self.start - timedelta(minutes=15)):
            self.bookings._cron_schedule_start_reminders()
            self.bookings._cron_schedule_start_reminders()
        self.assertEqual(len(booking.activity_ids), 1)
        event = booking.calendar_event_id
        self.assertTrue(event.exists())
        booking.action_cancel()
        self.assertFalse(event.exists())
        self.assertFalse(booking.activity_ids)
        self.assertFalse(booking.reminder_sent)
        self.assertEqual(self.bookings.create(self.booking_values).state, "requested")

    def test_next_slot_respects_adjacent_bookings_and_cancellation(self):
        first = self.bookings.create(self.booking_values)
        hour = timedelta(hours=1)
        second = self.bookings.create({
            **self.booking_values, "start_datetime": self.start + hour,
            "end_datetime": self.start + 2 * hour,
        })
        slot = self.bookings.suggest_next_slot(self.resource.id, self.start, self.start + hour)
        self.assertEqual(fields.Datetime.to_datetime(slot[0]), self.start + 2 * hour)
        first.action_cancel()
        slot = self.bookings.suggest_next_slot(self.resource.id, self.start, self.start + hour)
        self.assertEqual(fields.Datetime.to_datetime(slot[0]), self.start)
        self.assertEqual(second.suggest_next_slot(self.resource.id, second.start_datetime, second.end_datetime),
                         list(map(fields.Datetime.to_string, (second.start_datetime, second.end_datetime))))
        self.assertEqual(self.bookings.search_count([("resource_id", "=", self.resource.id)]), 2)

    def test_next_slot_preserves_duration_across_closed_weekend(self):
        friday = self.start + timedelta(days=4, hours=6)  # 16:00 Bangkok
        end = friday + timedelta(hours=2)
        with self.assertRaisesRegex(ValidationError, "Choose a time within"):
            with self.cr.savepoint():
                self.bookings.create({**self.booking_values, "start_datetime": friday, "end_datetime": end})
        slot = self.bookings.suggest_next_slot(self.resource.id, friday, end)
        monday = self.start + timedelta(days=7, hours=-1)
        self.assertEqual(list(map(fields.Datetime.to_datetime, slot)), [monday, monday + (end - friday)])
        with self.assertRaisesRegex(UserError, "No slot"):
            self.bookings.suggest_next_slot(self.resource.id, friday, friday + timedelta(days=1))

    def test_confirm_tracks_actor_and_state_in_chatter(self):
        booking = self.bookings.create(self.booking_values)
        self.env.cr.precommit.run()
        booking.action_confirm()
        self.env.cr.precommit.run()
        changes = booking.sudo().message_ids.filtered(lambda message: "state" in message.tracking_value_ids.field_id.mapped("name"))
        self.assertTrue(changes)
        self.assertEqual(changes[0].author_id, self.user.partner_id)

    def test_next_slot_uses_elapsed_duration_through_clock_change(self):
        self.resource.write({
            "timezone": "America/New_York", "sunday": True,
            "availability_start": 1, "availability_end": 4,
        })
        # On the spring-forward Sunday the three clock hours span two real hours.
        start = datetime(2030, 3, 10, 6)
        end = start + timedelta(hours=3)
        slot = self.bookings.suggest_next_slot(self.resource.id, start, end)
        self.assertEqual(list(map(fields.Datetime.to_datetime, slot)),
                         [datetime(2030, 3, 11, 5), datetime(2030, 3, 11, 8)])
