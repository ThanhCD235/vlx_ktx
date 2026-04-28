import re

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


KTX_SUB_ZONE_SELECTION = [
    ("male", "Nam"),
    ("female", "Nu"),
    ("waiting", "Cho"),
    ("other", "Khac"),
]

KTX_ROOM_GENDER_SELECTION = [
    ("male", "Nam"),
    ("female", "Nu"),
]


class KtxBulkRoomCreateWizard(models.TransientModel):
    _name = "ktx.bulk.room.create.wizard"
    _description = "Tao phong KTX"

    create_mode = fields.Selection(
        [("single", "1 phong"), ("bulk", "Hang loat")],
        string="Che do tao",
        default="single",
        required=True,
    )
    ktx_site_id = fields.Many2one("ktx.site", string="Thuoc KTX", required=True)
    x_ktx_location = fields.Selection(
        related="ktx_site_id.x_ktx_location",
        string="Khu vuc",
        readonly=True,
    )
    site_address = fields.Char(related="ktx_site_id.address", string="Dia chi", readonly=True)
    room_name = fields.Char(string="Ten phong")
    start_name = fields.Char(string="Phong bat dau", required=True, default="P101")
    quantity = fields.Integer(string="So phong can tao", required=True, default=10)
    rooms_per_floor = fields.Integer(string="So phong moi tang", required=True, default=10)
    max_capacity = fields.Integer(string="Suc chua moi phong", required=True, default=4)
    x_sub_zone_gender = fields.Selection(KTX_SUB_ZONE_SELECTION, string="Khu")
    x_studio_loai_phong = fields.Selection(KTX_ROOM_GENDER_SELECTION, string="Gioi tinh phong")
    first_room_name = fields.Char(string="Phong dau", compute="_compute_preview")
    last_room_name = fields.Char(string="Phong cuoi", compute="_compute_preview")
    preview_text = fields.Text(string="Xem truoc", compute="_compute_preview")

    @api.onchange("x_sub_zone_gender")
    def _onchange_sub_zone_gender(self):
        if self.x_sub_zone_gender in ("male", "female") and not self.x_studio_loai_phong:
            self.x_studio_loai_phong = self.x_sub_zone_gender

    @api.depends("create_mode", "start_name", "quantity", "rooms_per_floor")
    def _compute_preview(self):
        for wizard in self:
            wizard.first_room_name = False
            wizard.last_room_name = False
            wizard.preview_text = False
            if wizard.create_mode != "bulk":
                continue
            try:
                room_names = wizard._generate_room_names()
            except ValidationError:
                continue
            if not room_names:
                continue
            wizard.first_room_name = room_names[0]
            wizard.last_room_name = room_names[-1]
            if len(room_names) <= 6:
                wizard.preview_text = ", ".join(room_names)
            else:
                wizard.preview_text = ", ".join(room_names[:5]) + " ... " + room_names[-1]

    @api.constrains("quantity", "rooms_per_floor", "max_capacity")
    def _check_positive_values(self):
        for wizard in self:
            if wizard.quantity <= 0:
                raise ValidationError(_("So phong can tao phai lon hon 0."))
            if wizard.rooms_per_floor <= 0:
                raise ValidationError(_("So phong moi tang phai lon hon 0."))
            if wizard.max_capacity <= 0:
                raise ValidationError(_("Suc chua moi phong phai lon hon 0."))

    @api.constrains("start_name", "rooms_per_floor")
    def _check_start_name(self):
        for wizard in self:
            if wizard.create_mode != "bulk":
                continue
            wizard._parse_start_name()

    def _parse_start_name(self):
        self.ensure_one()
        start_name = (self.start_name or "").strip()
        if not start_name:
            raise ValidationError(_("Phong bat dau khong duoc de trong."))

        match = re.match(r"^(.*?)(\d+)$", start_name)
        if not match:
            raise ValidationError(_("Phong bat dau phai co duoi so. Vi du: P101."))

        prefix, numeric_part = match.groups()
        room_digits = max(2, len(str(self.rooms_per_floor or 0)))
        if len(numeric_part) <= room_digits:
            raise ValidationError(
                _("Phong bat dau phai gom ca so tang va so phong. Vi du: P101.")
            )

        floor_part = numeric_part[:-room_digits]
        room_part = numeric_part[-room_digits:]
        floor_no = int(floor_part)
        room_no = int(room_part)
        if floor_no <= 0:
            raise ValidationError(_("Tang bat dau phai lon hon 0."))
        if room_no <= 0 or room_no > self.rooms_per_floor:
            raise ValidationError(
                _("So phong bat dau phai nam trong khoang 1 den %s.")
                % self.rooms_per_floor
            )
        return prefix, floor_no, room_no, room_digits

    def _generate_room_names(self):
        self.ensure_one()
        prefix, floor_no, room_no, room_digits = self._parse_start_name()
        room_names = []
        current_floor = floor_no
        current_room = room_no

        for _index in range(self.quantity):
            room_names.append(f"{prefix}{current_floor}{str(current_room).zfill(room_digits)}")
            current_room += 1
            if current_room > self.rooms_per_floor:
                current_floor += 1
                current_room = 1
        return room_names

    def _build_room_vals(self, room_name):
        self.ensure_one()
        room_gender = self.x_studio_loai_phong
        if not room_gender and self.x_sub_zone_gender in ("male", "female"):
            room_gender = self.x_sub_zone_gender

        vals = {
            "name": room_name,
            "x_ktx_site_id": self.ktx_site_id.id,
            "x_ktx_location": self.ktx_site_id.x_ktx_location,
            "x_address": self.ktx_site_id.address or False,
            "max_capacity": self.max_capacity,
        }
        if self.x_sub_zone_gender:
            vals["x_sub_zone_gender"] = self.x_sub_zone_gender
        if room_gender:
            vals["x_studio_loai_phong"] = room_gender
        return vals

    def _build_list_action(self):
        self.ensure_one()
        next_action = self.env["ir.actions.actions"]._for_xml_id("vlx_ktx.action_vlx_ktx_room_tags")
        next_action["domain"] = [("x_ktx_site_id", "=", self.ktx_site_id.id)]
        next_action["context"] = {"group_by": ["x_ktx_location", "x_ktx_site_id"]}
        return next_action

    def action_create_rooms(self):
        self.ensure_one()
        if not self.ktx_site_id.x_ktx_location:
            raise UserError(_("KTX duoc chon chua co khu vuc. Vui long cap nhat KTX truoc."))

        room_model = self.env["hr.applicant.category"]
        if self.create_mode == "single":
            room_name = (self.room_name or "").strip()
            if not room_name:
                raise UserError(_("Vui long nhap ten phong."))
            existing_room = room_model.search(
                [
                    ("x_site_id", "=", self.ktx_site_id.id),
                    ("name", "=", room_name),
                ],
                limit=1,
            )
            if existing_room:
                raise UserError(
                    _("Phong %s da ton tai trong KTX %s.") % (room_name, self.ktx_site_id.name)
                )
            room = room_model.create([self._build_room_vals(room_name)])
            return {
                "type": "ir.actions.act_window",
                "name": _("Thong tin phong"),
                "res_model": "hr.applicant.category",
                "res_id": room.id,
                "view_mode": "form",
                "views": [(self.env.ref("vlx_ktx.view_vlx_ktx_room_tags_form").id, "form")],
                "target": "current",
            }

        room_names = self._generate_room_names()
        existing_rooms = room_model.search(
            [
                ("x_ktx_site_id", "=", self.ktx_site_id.id),
                ("name", "in", room_names),
            ]
        )
        if existing_rooms:
            duplicate_names = sorted(existing_rooms.mapped("name"))
            preview_duplicates = ", ".join(duplicate_names[:10])
            if len(duplicate_names) > 10:
                preview_duplicates += ", ..."
            raise UserError(
                _("Cac phong sau da ton tai trong KTX %s: %s")
                % (self.ktx_site_id.name, preview_duplicates)
            )

        room_model.create([self._build_room_vals(room_name) for room_name in room_names])

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Thanh cong"),
                "message": _(
                    "Da tao %s phong tu %s den %s cho KTX %s."
                )
                % (
                    self.quantity,
                    self.first_room_name,
                    self.last_room_name,
                    self.ktx_site_id.name,
                ),
                "type": "success",
                "sticky": False,
                "next": self._build_list_action(),
            },
        }
