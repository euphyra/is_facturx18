# Copyright 2026 InfoSaône
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

{
    "name"      : "InfoSaône - Factur-X pour Odoo 18",
    "version"   : "18.0.1.0.0",
    "author"    : "InfoSaône / Tony Galmiche",
    "maintainer": "InfoSaône",
    "website"   : "http://www.infosaone.com",
    "category"  : "InfoSaône",
    "summary"   : "Ajoute l'adresse électronique du vendeur (Seller.ElectronicAddress) dans Factur-X",
    "description": """
Factur-X Electronic Address
===========================

Ce module ajoute l'élément URIUniversalCommunication (Seller.ElectronicAddress) 
dans le XML Factur-X généré par Odoo.

Cet élément est requis par les plateformes de facturation électronique agréées
(Chorus Pro, etc.) pour identifier le vendeur.

Configuration:
--------------
Sur la fiche de votre société (partenaire), dans l'onglet Facturation:
- Renseignez le champ "Adresse électronique (EAS)" (ex: 0009 pour SIRET France)
- Renseignez le champ "Identifiant électronique" (ex: votre numéro SIRET)

Pour la France, utilisez:
- EAS: 0009 (France SIRET)
- Identifiant: Votre numéro SIRET (14 chiffres)
    """,
    "website": "https://www.infosaone.com",
    "license": "AGPL-3",
    "depends": [
        "account_edi_ubl_cii",
    ],
    "data": [
        "views/res_partner_views.xml",
        "views/account_move_view.xml",
        "data/cii_templates.xml",
    ],
    "installable": True,
    "auto_install": False,
    "application": False,
}
