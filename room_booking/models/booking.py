from datetime import timedelta

import pytz
from markupsafe import escape

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.misc import format_datetime

from .schedule_preview import ACTIVE_STATES, DAY_FIELDS


REMINDER_SUMMARY = "Room or equipment booking starts soon"


class RoomBooking(models.Model):
    _name = "room.booking"
    _description = "Room and Equipment Booking"
    _inherit = ["mail.thread", "mail.activity.mixin", "room.booking.schedule.preview"]
    _order = "start_datetime asc, id desc"

    name = fields.Char(string="Booking title", required=True, tracking=True)
    resource_id = fields.Many2one(
        "room.booking.resource", required=True, index=True, tracking=True,
    )
    start_datetime = fields.Datetime(required=True, index=True, tracking=True)
    end_datetime = fields.Datetime(required=True, index=True, tracking=True)
    purpose = fields.Text(required=True)
    user_id = fields.Many2one(
        "res.users", string="Organizer", required=True, default=lambda self: self.env.user,
        index=True, tracking=True,
    )
    state = fields.Selection(
        [
            ("requested", "Requested"),
            ("confirmed", "Confirmed"),
            ("cancelled", "Cancelled"),
            ("completed", "Completed"),
        ],
        default="requested",
        required=True,
        tracking=True,
        index=True,
        copy=False,
    )
    calendar_event_id = fields.Many2one("calendar.event", readonly=True, copy=False)
    reminder_sent = fields.Boolean(default=False, readonly=True, copy=False)
    duration_hours = fields.Float(compute="_compute_duration", string="Duration (hours)")

    @api.depends("start_datetime", "end_datetime")
    def _compute_duration(self):
        for booking in self:
            if booking.start_datetime and booking.end_datetime:
                booking.duration_hours = (
                    booking.end_datetime - booking.start_datetime
                ).total_seconds() / 3600
            else:
                booking.duration_hours = 0.0

    @api.model_create_multi
    def create(self, vals_list):
        if any(values.get("state", "requested") != "requested" for values in vals_list):
            raise ValidationError("New bookings must begin in the Requested state.")
        vals_list = [
            dict(values, state="requested", calendar_event_id=False, reminder_sent=False)
            for values in vals_list
        ]
        default_resource = False
        if any("resource_id" not in values for values in vals_list):
            default_resource = self.default_get(["resource_id"]).get("resource_id")
        self._lock_resources(values.get("resource_id", default_resource) for values in vals_list)
        records = super().create(vals_list)
        return records

    def write(self, values):
        if not self.env.su and {"calendar_event_id", "reminder_sent"} & values.keys():
            raise AccessError(_("Odoo manages the linked Calendar event and reminder."))
        if (
            "user_id" in values
            and values["user_id"] != self.env.uid
            and not (self.env.su or self.env.user.has_group("room_booking.group_room_booking_manager"))
        ):
            raise AccessError(_("Only Booking Managers can assign bookings to another organizer."))

        schedule_changed = bool({"resource_id", "start_datetime", "end_datetime"} & values.keys())
        organizer_changed = "user_id" in values
        closes_booking = values.get("state") in ("cancelled", "completed")
        if "state" in values:
            if values["state"] == "completed" and not (
                self.env.su or self.env.user.has_group("room_booking.group_room_booking_manager")
            ):
                raise AccessError(_("Only Booking Managers can complete bookings."))
            allowed = {
                "requested": {"confirmed", "cancelled"},
                "confirmed": {"cancelled", "completed"},
                "cancelled": set(),
                "completed": set(),
            }
            for booking in self:
                if values["state"] != booking.state and values["state"] not in allowed[booking.state]:
                    raise UserError(
                        _("This booking cannot move from %(old)s to %(new)s.",
                          old=booking.state, new=values["state"])
                    )
        if schedule_changed or "state" in values:
            self.check_access("write")
            resource_ids = set(self.resource_id.ids)
            if values.get("resource_id"):
                resource_ids.add(values["resource_id"])
            self._lock_resources(resource_ids)
        if (schedule_changed or organizer_changed or closes_booking) and "reminder_sent" not in values:
            values = dict(values, reminder_sent=False)
        result = super().write(values)
        if schedule_changed or organizer_changed or closes_booking:
            todo = self.env.ref("mail.mail_activity_data_todo")
            self.sudo().activity_ids.filtered(
                lambda activity: activity.automated
                and activity.activity_type_id == todo
                and activity.summary == REMINDER_SUMMARY
            ).unlink()
        if {"state", "name", "purpose"} & values.keys() or schedule_changed or organizer_changed:
            for booking in self:
                booking._sync_calendar_event()
        if schedule_changed or organizer_changed or values.get("state") == "confirmed":
            self._schedule_start_reminders()
        return result

    def unlink(self):
        self.check_access("unlink")
        self.mapped("calendar_event_id").sudo().unlink()
        return super().unlink()

    @api.constrains("resource_id", "start_datetime", "end_datetime", "state")
    def _check_booking_rules(self):
        for booking in self:
            if not booking.start_datetime or not booking.end_datetime:
                continue
            if booking.end_datetime <= booking.start_datetime:
                raise ValidationError("The end time must be after the start time.")
            if booking.state not in ACTIVE_STATES:
                continue

            resource = booking.resource_id
            if not resource.active:
                raise ValidationError(_("Choose an active resource for this booking."))
            zone = pytz.timezone(resource.timezone)
            start_local = pytz.UTC.localize(booking.start_datetime).astimezone(zone)
            end_local = pytz.UTC.localize(booking.end_datetime).astimezone(zone)
            if start_local.date() != end_local.date():
                raise ValidationError("Bookings must start and end on the same local calendar day.")
            if not getattr(resource, DAY_FIELDS[start_local.weekday()]):
                raise ValidationError("This resource is not available on that day of the week.")
            start_hour = (
                start_local.hour + start_local.minute / 60 + start_local.second / 3600
            )
            end_hour = end_local.hour + end_local.minute / 60 + end_local.second / 3600
            if start_hour < resource.availability_start or end_hour > resource.availability_end:
                raise ValidationError(
                    _("Choose a time within %(start)s–%(end)s for this resource.",
                      start=resource.availability_start, end=resource.availability_end)
                )

            conflict = self.sudo().search_count([
                ("id", "!=", booking.id),
                ("resource_id", "=", resource.id),
                ("state", "in", ACTIVE_STATES),
                ("start_datetime", "<", booking.end_datetime),
                ("end_datetime", ">", booking.start_datetime),
            ])
            if conflict:
                raise ValidationError("This resource already has a booking during that time. Use Find Next Slot to suggest a free time.")

    @api.model
    def _lock_resources(self, resource_ids):
        """Force a retry when a reservation's transaction has an older snapshot."""
        for resource_id in sorted({int(item) for item in resource_ids if item}):
            self.env.cr.execute(
                "UPDATE room_booking_resource SET id = id WHERE id = %s", (resource_id,)
            )

    def action_confirm(self):
        for booking in self:
            if booking.state != "requested":
                raise UserError("Only requested bookings can be confirmed.")
            booking.write({"state": "confirmed"})
        return True

    def action_cancel(self):
        for booking in self:
            if booking.state not in ("requested", "confirmed"):
                raise UserError("Only requested or confirmed bookings can be cancelled.")
            booking.write({"state": "cancelled"})
        return True

    def action_complete(self):
        for booking in self:
            if booking.state != "confirmed":
                raise UserError("Only confirmed bookings can be marked completed.")
            booking.write({"state": "completed"})
        return True

    def _sync_calendar_event(self):
        self.ensure_one()
        event = self.calendar_event_id.sudo()
        if self.state == "cancelled":
            if event:
                event.unlink()
            return
        if self.state != "confirmed":
            return
        values = {
            "name": self.name,
            "start": self.start_datetime,
            "stop": self.end_datetime,
            "user_id": self.user_id.id,
            "location": self.resource_id.location or self.resource_id.name,
            "description": self.purpose,
        }
        if event:
            event.write(values)
        else:
            event = self.env["calendar.event"].sudo().create(values)
            super(RoomBooking, self.sudo()).write({"calendar_event_id": event.id})

    @api.model
    def _cron_schedule_start_reminders(self):
        now = fields.Datetime.now()
        cutoff = now + timedelta(minutes=30)
        bookings = self.sudo().search([
            ("state", "=", "confirmed"),
            ("reminder_sent", "=", False),
            ("start_datetime", ">", now),
            ("start_datetime", "<=", cutoff),
        ])
        bookings._schedule_start_reminders()

    def _schedule_start_reminders(self):
        now = fields.Datetime.now()
        cutoff = now + timedelta(minutes=30)
        for booking in self.sudo().filtered(
            lambda record: record.state == "confirmed"
            and not record.reminder_sent
            and record.start_datetime
            and now < record.start_datetime <= cutoff
        ):
            timezone = booking.user_id.tz or "UTC"
            reminder = booking.activity_schedule(
                "mail.mail_activity_data_todo",
                user_id=booking.user_id.id,
                date_deadline=fields.Date.context_today(
                    booking.with_context(tz=timezone), timestamp=booking.start_datetime,
                ),
                summary=REMINDER_SUMMARY,
                note=escape(_(
                    "%(booking)s starts at %(start)s. Resource: %(resource)s.",
                    booking=booking.name,
                    start=format_datetime(booking.env, booking.start_datetime, tz=timezone, dt_format="long"),
                    resource=booking.resource_id.name,
                )),
            )
            if reminder:
                booking.reminder_sent = True
