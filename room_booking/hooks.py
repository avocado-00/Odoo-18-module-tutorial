import base64

from odoo import Command
from odoo.tools import file_open


def post_init_hook(env):
    company = env.ref("base.main_company")
    if company.name == "My Company":
        company.name = "Roots"
    if company.uses_default_logo:
        with file_open("room_booking/static/description/roots-logo.png", "rb") as logo:
            company.logo = base64.b64encode(logo.read())

    manager = env.ref("room_booking.group_room_booking_manager")
    env.ref("base.user_admin").write({"groups_id": [Command.link(manager.id)]})
