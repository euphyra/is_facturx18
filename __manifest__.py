# Copyright 2026 InfoSaône
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

{
    "name"      : "InfoSaône - Factur-X pour Odoo 18",
    "version"   : "18.0.1.1.0",
    "author"    : "InfoSaône / Tony Galmiche",
    "maintainer": "InfoSaône",
    "website"   : "http://www.infosaone.com",
    "category"  : "InfoSaône",
    "summary"   : "Compatibilité Factur-X avec les plateformes PDP (superpdp.tech, Chorus Pro, etc.)",
    "description": """
Factur-X PDP Compatibility
==========================

Ce module ajoute les éléments requis par les plateformes PDP (Portail de 
Dématérialisation Partenaire) dans le XML Factur-X généré par Odoo.

Éléments ajoutés:
-----------------
1. **BusinessProcessSpecifiedDocumentContextParameter** (ID: M1)
   - Requis par les PDP pour identifier le processus métier
   
2. **GlobalID** (schemeID configurable, ex: 0225)
   - Identifiant global du vendeur et de l'acheteur
   
3. **URIUniversalCommunication** (Seller/Buyer Electronic Address)
   - Adresse électronique pour la facturation

Configuration:
--------------
Sur la fiche de votre société et de vos clients (partenaire), dans l'onglet Facturation:
- Renseignez le champ "EAS" (ex: 0225 pour PDP France, 0009 pour SIRET)
- Renseignez le champ "Identifiant électronique" (ex: votre identifiant PDP)

Plateformes testées:
--------------------
- superpdp.tech
- Chorus Pro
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
