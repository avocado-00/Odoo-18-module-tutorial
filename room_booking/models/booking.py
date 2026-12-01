from datetime import timedelta

import pytz

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


ACTIVE_STATES = ("requested", "confirmed")
DAY_FIELDS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


class RoomBooking(models.Model):
    _name = "room.booking"
    _description = "Room and Equipment Booking"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "start_datetime asc, id desc"

    name = fields.Char(string="Booking title", required=True, tracking=True)
    resource_id = fields.Many2one(
        "room.booking.resource", required=True, index=True, tracking=True,
        domain="[('active', '=', True)]",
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
        self._lock_resources(values.get("resource_id") for values in vals_list)
        records = super().create(vals_list)
        return records

    def write(self, values):
        schedule_changed = bool({"resource_id", "start_datetime", "end_datetime"} & values.keys())
        if "state" in values:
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
        resource_ids = set(self.mapped("resource_id").ids)
        if values.get("resource_id"):
            resource_ids.add(values["resource_id"])
        self._lock_resources(resource_ids)
        if schedule_changed and "reminder_sent" not in values:
            values = dict(values, reminder_sent=False)
        result = super().write(values)
        if schedule_changed:
            for booking in self:
                booking.activity_ids.filtered(
                    lambda activity: activity.summary == "Room or equipment booking starts soon"
                ).sudo().unlink()
        if {"state", "name", "purpose", "resource_id", "start_datetime", "end_datetime"} & values.keys():
            for booking in self:
                booking._sync_calendar_event()
        if schedule_changed or values.get("state") == "confirmed":
            self._schedule_start_reminders()
        return result

    def unlink(self):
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
                raise ValidationError("This resource already has a booking during that time.")

    @api.model
    def _lock_resources(self, resource_ids):
        """Serialize competing reservations for the same resource in PostgreSQL."""
        for resource_id in sorted({int(item) for item in resource_ids if item}):
            self.env.cr.execute("SELECT pg_advisory_xact_lock(%s, %s)", (732184, resource_id))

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
            booking.activity_schedule(
                "mail.mail_activity_data_todo",
                user_id=booking.user_id.id,
                summary="Room or equipment booking starts soon",
                note=(
                    "%s starts at %s. Resource: %s."
                    % (booking.name, booking.start_datetime, booking.resource_id.name)
                ),
            )
            booking.write({"reminder_sent": True})
