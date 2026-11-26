{
    "name": "Polling System",
    "version": "1.0",
    "summary": "Create and manage poll questions and answers",
    "description": "A simple polling application built as an Odoo 18 module.",
    "category": "Productivity/Polling",
    "author": "Aye Myo Myat",
    "website": "https://github.com/avocado-00/Odoo-18-module-tutorial",
    "license": "LGPL-3",
    "depends": ["base"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/views.xml",
        "views/poll.xml",
    ],
    "application": True,
    "installable": True,
}
