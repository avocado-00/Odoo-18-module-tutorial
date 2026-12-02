# Odoo 18 Custom Modules

This repository contains two standalone Odoo 18 addons:

- [`room_booking/`](room_booking/README.md) — internal room and equipment booking with availability and overlap enforcement, Calendar integration, AI-assisted quick booking, and scheduled in-app reminders.
- [`poll/`](poll/README.md) — a small polling application built while following the Odoo 18 module tutorial.

## Run Roots Booking on your laptop

1. Install and start Docker Desktop on Windows or macOS. On Linux, use Docker Engine with the Compose plugin. Open PowerShell on Windows or a terminal on macOS or Linux. Extract the project ZIP or check out the project locally, then open the folder containing `compose.yaml`. [Docker installation guide](https://docs.docker.com/get-started/get-docker/)
2. Check that Compose is available, start PostgreSQL, initialize the booking addon, and start Odoo. Run these commands one at a time from the project folder.

   ```sh
   docker compose version
   docker compose up -d --wait db
   docker compose run --rm --build odoo odoo --addons-path=/opt/tutorial-addons -d room_booking -i room_booking --without-demo=all --stop-after-init --no-http --max-cron-threads=0
   docker compose up -d odoo
   ```

3. Open `http://localhost:8069` and sign in to the fresh local database with username `admin` and password `admin`. If the page is still starting, run `docker compose logs -f odoo` and refresh once Odoo reports that the HTTP service is running.
4. Click the nine-square app launcher beside **Discuss** and choose **Roots Booking**. The default administrator receives Booking Manager access on installation or upgrade to version 18.0.1.4.0. For another user, open **Settings → Users & Companies → Users**, select their account, and assign **Booking User** or **Booking Manager** under **Access Rights → Productivity**. Save and reload. Set your local time zone in your Odoo preferences. Under **Roots Booking → Resources**, choose a starter room or projector, or add your own resource. Use **Bookings → New Booking** to reserve a slot. Confirm it to create an entry in Odoo Calendar.
5. To try **Quick Book**, create a plain-text file named `.env` beside `compose.yaml` containing the line below, with your own provider key. Then run `docker compose up -d --force-recreate odoo`. In the app, open **Quick Book**, describe a reservation during the resource's opening hours, select **Interpret Request**, and review the result before using **Create Booking**. The key stays in the ignored local file.

   ```dotenv
   ROOM_BOOKING_OPENAI_API_KEY=replace_with_your_key
   ```

Stop with `docker compose down` and resume with `docker compose up -d`. PostgreSQL data and Odoo files persist in Docker volumes. If local port 8069 is occupied, add `ROOM_BOOKING_PORT=8070` to `.env`, run `docker compose up -d`, and open `http://localhost:8070`.

After changing the addon, rebuild the image and upgrade the existing database from the project folder.

```sh
docker compose stop odoo
docker compose run --rm --build -T odoo odoo --addons-path=/opt/tutorial-addons -d room_booking -u room_booking --stop-after-init --no-http --max-cron-threads=0
docker compose up -d odoo
```

## Install an addon

Copy the addon directory into an Odoo custom addons path, include that path in `addons_path`, restart Odoo, update the Apps list, and install the module. See the addon README for its configuration and design notes.
