from odoo import fields, models


class PollQuestion(models.Model):
    _name = "poll.question"
    _description = "Poll Question"
    _order = "id desc"

    name = fields.Char(string="Question", required=True)
    description = fields.Text()
    answer_ids = fields.One2many(
        "poll.answer", "question_id", string="Answers"
    )


class PollAnswer(models.Model):
    _name = "poll.answer"
    _description = "Poll Answer"
    _order = "id"

    name = fields.Char(string="Answer", required=True)
    count = fields.Integer(string="Count", default=0)
    question_id = fields.Many2one(
        "poll.question", string="Question", required=True, ondelete="cascade"
    )
