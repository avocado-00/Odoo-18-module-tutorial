from bisect import bisect_right
from datetime import datetime, time, timedelta
from math import ceil, floor

import pytz

from odoo import _, fields, models
from odoo.exceptions import UserError

from .schedule_preview import ACTIVE_STATES, DAY_FIELDS


def _opening_windows(resource, first_day, days):
    """Yield UTC windows for open local dates, including clock changes."""
    zone = pytz.timezone(resource.timezone)
    transitions = getattr(zone, "_utc_transition_times", ())
    for offset in range(days):
        day = first_day + timedelta(days=offset)
        if not getattr(resource, DAY_FIELDS[day.weekday()]):
            continue
        midnight = datetime.combine(day, time.min)
        opening = midnight + timedelta(seconds=ceil(resource.availability_start * 3600))
        # The booking validator requires both endpoints on the same local date.
        closing = midnight + timedelta(seconds=min(floor(resource.availability_end * 3600), 86399))
        lower = midnight - timedelta(days=1)
        upper = midnight + timedelta(days=2)
        cuts = [lower, *transitions[bisect_right(transitions, lower):bisect_right(transitions, upper)], upper]
        windows = []
        for left, right in zip(cuts, cuts[1:]):
            utc_offset = pytz.UTC.localize(left).astimezone(zone).utcoffset()
            start = max(left, opening - utc_offset)
            end = min(right, closing - utc_offset)
            if start < end:
                if windows and windows[-1][1] == start:
                    windows[-1] = (windows[-1][0], end)
                else:
                    windows.append((start, end))
        for start, end in windows:
            # At a clock jump the endpoint itself must still be within hours.
            if not opening <= pytz.UTC.localize(end).astimezone(zone).replace(tzinfo=None) <= closing:
                end -= timedelta(seconds=1)
            yield start, end


class RoomBooking(models.Model):
    _inherit = "room.booking"

    def suggest_next_slot(self, resource_id, start_datetime, end_datetime):
        self.check_access("read")
        if self:
            self.ensure_one()
        resource = self.env["room.booking.resource"].browse(resource_id).exists()
        if not resource or not resource.active:
            raise UserError(_("Select an active resource."))
        resource.check_access("read")
        start = fields.Datetime.to_datetime(start_datetime)
        end = fields.Datetime.to_datetime(end_datetime)
        if not start or not end or end <= start:
            raise UserError(_("Enter a start time and a later end time."))
        duration = end - start
        day = pytz.UTC.localize(start).astimezone(pytz.timezone(resource.timezone)).date()
        windows = list(_opening_windows(resource, day, 90))
        if not windows:
            raise UserError(_("The resource has no available hours in the next 90 days."))
        reservations = iter(self.search([
            ("resource_id", "=", resource.id), ("id", "not in", self.ids),
            ("state", "in", ACTIVE_STATES), ("end_datetime", ">", start),
            ("start_datetime", "<", windows[-1][1]),
        ], order="start_datetime, id"))
        busy = next(reservations, None)
        for opening, closing in windows:
            candidate = max(start, opening)
            while candidate + duration <= closing:
                if not busy or candidate + duration <= busy.start_datetime:
                    return [fields.Datetime.to_string(candidate), fields.Datetime.to_string(candidate + duration)]
                candidate = max(candidate, busy.end_datetime)
                if candidate >= closing:
                    break
                busy = next(reservations, None)
        raise UserError(_("No slot of this duration fits in the next 90 days. Try a shorter duration or another resource."))
