import os
import sys

# We need to run this via odoo shell or similar
# Let's create an Odoo script to print rules
script = """
import logging
from odoo import api, SUPERUSER_ID

env = odoo.api.Environment(odoo.registry(odoo.tools.config['db_name']).cursor(), SUPERUSER_ID, {})
rules = env['ir.rule'].search([('model_id.model', '=', 'hr.applicant')])
for rule in rules:
    print(f"Rule: {rule.name}")
    print(f"Global: {rule.global}")
    print(f"Domain: {rule.domain_force}")
    print(f"Groups: {rule.groups.mapped('name')}")
    print("-" * 40)
"""
