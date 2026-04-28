# -*- coding: utf-8 -*-
from odoo import api, fields, models

class OrderPolicy(models.Model):
    _name = 'order.policy'
    _description = 'Chính sách đơn hàng'

    name = fields.Char(string='Tên chính sách', required=True)
    content = fields.Html(string='Nội dung chính sách')
