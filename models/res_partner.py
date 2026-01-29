# -*- coding: utf-8 -*-
from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # Ajouter le code EAS 0225 pour les plateformes PDP France (superpdp.tech, etc.)
    peppol_eas = fields.Selection(
        selection_add=[
            ('0225', "France PDP (Identifiant plateforme)"),
        ],
    )
