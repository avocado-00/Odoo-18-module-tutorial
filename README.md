# Odoo 18 Polling System

This repository contains the `poll` addon, a small Odoo 18 application for managing poll questions and answers.

## Included features

- `poll.question` stores a question, description, and its related answers.
- `poll.answer` stores an answer, its count, and the question it belongs to.
- A window action and Polling menu open the question list and form.
- The question form includes a notebook tab for adding answers inline.
- Poll User can create and edit questions and answers. Poll Admin inherits Poll User and can delete questions.

## Install

Copy the `poll` directory into an Odoo custom addons path, include that path in `addons_path`, restart Odoo, update the Apps list, and install **Polling System**. Assign the Poll User or Poll Admin group to users who should see the app.

See [`poll/README.md`](poll/README.md) for the module layout and details.
