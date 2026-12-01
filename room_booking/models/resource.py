import pytz

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class BookingResource(models.Model):
    _name = "room.booking.resource"
    _description = "Bookable Resource"
    _order = "name"

    name = fields.Char(required=True, index=True)
    resource_type = fields.Selection(
        [("room", "Room"), ("equipment", "Equipment"), ("other", "Other")],
        required=True,
        default="room",
    )
    location = fields.Char()
    capacity = fields.Integer(default=1)
    timezone = fields.Char(
        required=True,
        default=lambda self: self.env.user.tz or "UTC",
        help="Timezone used to interpret this resource's weekly availability hours.",
    )
    availability_start = fields.Float(string="Available from", default=9.0, required=True)
    availability_end = fields.Float(string="Available until", default=17.0, required=True)
    monday = fields.Boolean(default=True)
    tuesday = fields.Boolean(default=True)
    wednesday = fields.Boolean(default=True)
    thursday = fields.Boolean(default=True)
    friday = fields.Boolean(default=True)
    saturday = fields.Boolean()
    sunday = fields.Boolean()
    active = fields.Boolean(default=True)
    booking_ids = fields.One2many("room.booking", "resource_id", string="Bookings")
    booking_count = fields.Integer(compute="_compute_booking_count")

    @api.depends("booking_ids")
    def _compute_booking_count(self):
        for resource in self:
            resource.booking_count = len(resource.booking_ids)

    @api.constrains("availability_start", "availability_end")
    def _check_availability_hours(self):
        for resource in self:
            if not 0 <= resource.availability_start < resource.availability_end <= 24:
                raise ValidationError(
                    "Availability must start before it ends and stay within one day."
                )

    @api.constrains("timezone")
    def _check_timezone(self):
        for resource in self:
            try:
                pytz.timezone(resource.timezone)
            except pytz.UnknownTimeZoneError as error:
                raise ValidationError("Enter a valid IANA timezone, such as Asia/Bangkok.") from error

    @api.constrains(
        "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"
    )
    def _check_available_day(self):
        for resource in self:
            if not any(
                getattr(resource, day)
                for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
            ):
                raise ValidationError("Select at least one available day.")
