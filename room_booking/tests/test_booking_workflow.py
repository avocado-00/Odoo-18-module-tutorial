import json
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

    def test_quick_book_interprets_without_saving_and_requires_review(self):
        wizard = self.env["room.booking.assistant"].with_user(self.user).create({
            "prompt": "Reserve Conference Room from 10 to 11 AM on January 7 for a project review.",
        })
        with self.assertRaises(UserError):
            wizard.action_create_booking()

        response = {
            "resource": self.resource.name,
            "title": "AI proposal",
            "start": "2030-01-07T10:00:00",
            "end": "2030-01-07T11:00:00",
            "purpose": "Review the project",
        }
        with patch.dict("os.environ", {"ROOM_BOOKING_OPENAI_API_KEY": "test"}), patch(
            "odoo.addons.room_booking.wizard.booking_assistant.requests.post"
        ) as post:
            post.return_value.json.return_value = {"choices": [{"message": {"content": json.dumps(response)}}]}
            wizard.action_parse()
        self.assertTrue(wizard.preview_ready)
        self.assertEqual(wizard.start_datetime, self.start)
        self.assertFalse(self.bookings.search_count([("resource_id", "=", self.resource.id)]))

        wizard.booking_title = "Reviewed project plan"
        result = wizard.action_create_booking()
        booking = self.bookings.browse(result["res_id"])
        self.assertEqual(booking.name, "Reviewed project plan")
        self.assertEqual(booking.state, "requested")

        wizard.action_edit_request()
        with self.assertRaises(UserError):
            wizard.action_create_booking()
