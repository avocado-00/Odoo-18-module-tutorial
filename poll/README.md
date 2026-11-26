# Polling System — Odoo 18

A small Odoo application for creating poll questions and maintaining their answers.

## Module layout

- `__manifest__.py`: module metadata and ordered data-file loading.
- `models/`: `poll.question` and `poll.answer` database models.
- `views/`: the question window action, menus, list view, and form view with an Answers tab.
- `security/`: Poll User and Poll Admin groups plus model access rights.
- `static/`: location reserved for module assets.

## Install

1. Copy the `poll` folder into an Odoo custom addons directory.
2. Include that directory in the Odoo configuration's `addons_path` and restart Odoo.
3. Update the Apps list, search for **Polling System**, and install it.
4. Assign the **Poll User** or **Poll Admin** group to the intended users.

Poll Users can create and edit questions and answers but cannot delete them. Poll Admin inherits Poll User access and can also delete questions.
