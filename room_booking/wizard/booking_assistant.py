import json
import os
from datetime import datetime

import pytz
import requests

from odoo import fields, models, _
from odoo.exceptions import UserError


class BookingAssistant(models.TransientModel):
    _name = "room.booking.assistant"
    _description = "AI Booking Assistant"

    prompt = fields.Text(
        required=True,
        help="Describe what you need, including a resource and start/end time.",
    )
    resource_id = fields.Many2one("room.booking.resource", domain="[('active', '=', True)]")
    booking_title = fields.Char(string="Booking title")
    start_datetime = fields.Datetime()
    end_datetime = fields.Datetime()
    purpose = fields.Text()
    parse_message = fields.Char(readonly=True)

    def action_parse(self):
        self.ensure_one()
        api_key = os.getenv("ROOM_BOOKING_OPENAI_API_KEY")
        if not api_key:
            raise UserError(
                "AI parsing is not configured. Set ROOM_BOOKING_OPENAI_API_KEY in the Odoo server environment and restart Odoo."
            )
        resources = self.env["room.booking.resource"].search([("active", "=", True)])
        if not resources:
            raise UserError("Create at least one active bookable resource before using Quick Book.")
        resource_names = [resource.name for resource in resources]
        timezone = self.env.user.tz or "UTC"
        system_prompt = (
            "Convert a user's internal room/equipment booking request into JSON only. "
            "Return keys resource, title, start, end, purpose, clarification. "
            "resource must exactly match one of the supplied names or be an empty string. "
            "start and end must be local ISO datetimes formatted YYYY-MM-DDTHH:MM:SS, "
            "or empty if not clear. Never invent a date or time; use the supplied current "
            "local datetime for relative dates. Keep purpose concise."
        )
        user_prompt = (
            "Available resources: %s\nUser timezone: %s\nCurrent local datetime: %s\nRequest: %s"
            % (
                ", ".join(resource_names), timezone,
                fields.Datetime.context_timestamp(self, fields.Datetime.now()).strftime("%Y-%m-%d %H:%M:%S"),
                self.prompt,
            )
        )
        endpoint = os.getenv("ROOM_BOOKING_OPENAI_BASE_URL", "https://api.openai.com/v1/chat/completions")
        model = os.getenv("ROOM_BOOKING_OPENAI_MODEL", "gpt-4o-mini")
        try:
            response = requests.post(
                endpoint,
                headers={"Authorization": "Bearer %s" % api_key, "Content-Type": "application/json"},
                json={
                    "model": model,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=20,
            )
            response.raise_for_status()
            result = response.json()["choices"][0]["message"]["content"]
            parsed = json.loads(result)
        except (requests.RequestException, KeyError, IndexError, TypeError, ValueError) as error:
            raise UserError(
                "The AI service could not parse this request. Check the server configuration and try a clearer prompt."
            ) from error

        if not isinstance(parsed, dict):
            raise UserError("The AI service returned an unexpected response. Try the request again.")
        resource_value = parsed.get("resource")
        resource_name = resource_value.strip().casefold() if isinstance(resource_value, str) else ""
        resource = resources.filtered(lambda item: item.name.casefold() == resource_name)[:1]
        title = parsed.get("title") if isinstance(parsed.get("title"), str) else ""
        purpose = parsed.get("purpose") if isinstance(parsed.get("purpose"), str) else ""
        clarification = parsed.get("clarification")
        if not isinstance(clarification, str):
            clarification = "Review the interpreted details before creating the booking."
        values = {
            "parse_message": clarification,
            "resource_id": resource.id if resource else False,
            "booking_title": title[:120],
            "purpose": purpose[:2000],
            "start_datetime": False,
            "end_datetime": False,
        }
        for field_name, response_key in (("start_datetime", "start"), ("end_datetime", "end")):
            if parsed.get(response_key):
                try:
                    values[field_name] = self._local_datetime_to_utc(parsed[response_key], timezone)
                except (TypeError, ValueError, pytz.UnknownTimeZoneError) as error:
                    raise UserError("The AI service returned an invalid date or time. Please interpret it again.") from error
        self.write(values)
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "view_id": self.env.ref("room_booking.view_booking_assistant_form").id,
            "target": "new",
        }

    @staticmethod
    def _local_datetime_to_utc(value, timezone):
        if not isinstance(value, str) or ("T" not in value and " " not in value):
            raise ValueError("A complete local date and time is required.")
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        zone = pytz.timezone(timezone)
        if parsed.tzinfo is None:
            parsed = zone.localize(parsed)
        return parsed.astimezone(pytz.UTC).replace(tzinfo=None)

    def action_open_resource_calendar(self):
        self.ensure_one()
        if not self.resource_id:
            raise UserError("Choose a resource first to view its schedule.")
        return {
            "type": "ir.actions.act_window",
            "name": _("Schedule: %s", self.resource_id.name),
            "res_model": "room.booking",
            "view_mode": "calendar,list,form",
            "views": [
                (self.env.ref("room_booking.view_room_booking_calendar").id, "calendar"),
                (self.env.ref("room_booking.view_room_booking_list").id, "list"),
                (self.env.ref("room_booking.view_room_booking_form").id, "form"),
            ],
            "domain": [("resource_id", "=", self.resource_id.id)],
            "target": "current",
        }

    def action_create_booking(self):
        self.ensure_one()
        if not all((self.resource_id, self.booking_title, self.start_datetime, self.end_datetime, self.purpose)):
            raise UserError("Review the AI result and complete the resource, title, time, and purpose fields.")
        booking = self.env["room.booking"].create({
            "name": self.booking_title,
            "resource_id": self.resource_id.id,
            "start_datetime": self.start_datetime,
            "end_datetime": self.end_datetime,
            "purpose": self.purpose,
        })
        return {
            "type": "ir.actions.act_window",
            "res_model": "room.booking",
            "res_id": booking.id,
            "view_mode": "form",
            "target": "current",
        }
