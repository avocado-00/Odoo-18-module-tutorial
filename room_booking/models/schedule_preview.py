from datetime import datetime, time, timedelta

import pytz

from odoo import _, api, fields, models
from odoo.tools.misc import format_date


ACTIVE_STATES = ("requested", "confirmed")
DAY_FIELDS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


class BookingSchedulePreview(models.AbstractModel):
    _name = "room.booking.schedule.preview"
    _description = "Read-only resource schedule preview"

    resource_id = fields.Many2one("room.booking.resource", domain="[('active', '=', True)]")
    start_datetime = fields.Datetime()
    schedule_hours = fields.Char(compute="_compute_schedule_preview")
    schedule_booking_ids = fields.Many2many("room.booking", compute="_compute_schedule_preview")

    @api.depends("resource_id", "start_datetime")
    @api.depends_context("lang")
    def _compute_schedule_preview(self):
        for record in self:
            record.schedule_hours = False
            record.schedule_booking_ids = False
            resource = record.resource_id
            if not resource:
                continue

            zone = pytz.timezone(resource.timezone)
            start = record.start_datetime or fields.Datetime.now()
            day = pytz.UTC.localize(start).astimezone(zone).date()
            local_start = zone.localize(datetime.combine(day, time.min))
            local_end = zone.localize(datetime.combine(day + timedelta(days=1), time.min))
            date_label = format_date(self.env, day)
            if getattr(resource, DAY_FIELDS[day.weekday()]):
                hours = []
                for value in (resource.availability_start, resource.availability_end):
                    hour, minute = divmod(round(value * 60), 60)
                    hours.append(f"{hour:02d}:{minute:02d}")
                record.schedule_hours = _(
                    "%(date)s · %(start)s–%(end)s (%(timezone)s)",
                    date=date_label, start=hours[0], end=hours[1], timezone=resource.timezone,
                )
            else:
                record.schedule_hours = _(
                    "%(date)s · Closed (%(timezone)s)",
                    date=date_label, timezone=resource.timezone,
                )

            domain = [
                ("resource_id", "=", resource.id),
                ("state", "in", ACTIVE_STATES),
                ("start_datetime", "<", local_end.astimezone(pytz.UTC).replace(tzinfo=None)),
                ("end_datetime", ">", local_start.astimezone(pytz.UTC).replace(tzinfo=None)),
            ]
            if record._name == "room.booking" and record._origin.id:
                domain.append(("id", "!=", record._origin.id))
            record.schedule_booking_ids = self.env["room.booking"].search(domain)
