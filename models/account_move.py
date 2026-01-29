# -*- coding: utf-8 -*-
import base64
import logging
import re
from datetime import datetime
from odoo import models, fields
from odoo.tools import float_repr, html2plaintext

_logger = logging.getLogger(__name__)

# Importer la bibliothèque facturx pour générer un PDF/A-3 conforme
try:
    from facturx import generate_from_binary
    FACTURX_LIB_AVAILABLE = True
except ImportError:
    FACTURX_LIB_AVAILABLE = False
    _logger.warning("La bibliothèque 'facturx' n'est pas installée. Installez-la avec: pip install facturx")

# Importer lxml pour la génération XML
try:
    from lxml import etree
    LXML_AVAILABLE = True
except ImportError:
    LXML_AVAILABLE = False
    _logger.warning("La bibliothèque 'lxml' n'est pas installée.")

# Namespaces CII Factur-X
CII_NS = {
    'rsm': 'urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100',
    'ram': 'urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100',
    'udt': 'urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100',
    'qdt': 'urn:un:unece:uncefact:data:standard:QualifiedDataType:100',
}


class AccountMove(models.Model):
    _inherit = "account.move"

    def _generate_xml(self, format_type='ubl'):
        """Génère le XML selon le format demandé.
        
        Args:
            format_type: 'ubl' pour UBL BIS3, 'cii' pour Factur-X CII
            
        Returns:
            tuple: (xml_content, filename)
        """
        self.ensure_one()
        
        if format_type == 'ubl':
            builder = self.env['account.edi.xml.ubl_bis3']
            filename = f"{self.name.replace('/', '_')}_ubl_bis3.xml"
            format_name = "UBL BIS3"
        else:
            builder = self.env['account.edi.xml.cii']
            filename = f"{self.name.replace('/', '_')}_facturx.xml"
            format_name = "Factur-X CII"
        
        _logger.info("=== Génération %s pour la facture %s ===", format_name, self.name)
        
        xml_content, errors = builder._export_invoice(self)
        
        if errors:
            _logger.error("Erreurs lors de la génération du XML %s: %s", format_name, errors)
            raise models.ValidationError("\n".join(errors))
        
        _logger.info("Contenu XML:\n%s", xml_content.decode('utf-8') if xml_content else "VIDE")
        
        return xml_content, filename

    def _create_attachment(self, content, filename, mimetype='application/xml'):
        """Crée ou met à jour une pièce jointe et retourne l'action de téléchargement."""
        self.ensure_one()
        
        attachment = self.env['ir.attachment'].search([
            ('res_model', '=', 'account.move'),
            ('res_id', '=', self.id),
            ('name', '=', filename),
        ], limit=1)
        
        attachment_vals = {
            'name': filename,
            'type': 'binary',
            'datas': base64.b64encode(content) if isinstance(content, bytes) else content,
            'res_model': 'account.move',
            'res_id': self.id,
            'mimetype': mimetype,
        }
        
        if attachment:
            attachment.write(attachment_vals)
        else:
            attachment = self.env['ir.attachment'].create(attachment_vals)
        
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'new',
        }

    def _transform_xml_for_pdp(self, xml_content):
        """Transforme le XML UBL pour le rendre compatible avec les plateformes PDP.
        
        Ne modifie rien car le format Peppol BIS 3.0 standard est déjà correct.
        Corrige uniquement les TaxScheme/ID qui doivent être 'VAT'.
        """
        from lxml import etree
        
        # Parser le XML
        root = etree.fromstring(xml_content)
        
        # Namespaces UBL
        namespaces = {
            'ubl': 'urn:oasis:names:specification:ubl:schema:xsd:Invoice-2',
            'cbc': 'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2',
            'cac': 'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2',
        }
        
        # Log les valeurs actuelles
        customization_id = root.find('.//cbc:CustomizationID', namespaces)
        if customization_id is not None:
            _logger.info("CustomizationID: %s", customization_id.text)
        
        profile_id = root.find('.//cbc:ProfileID', namespaces)
        if profile_id is not None:
            _logger.info("ProfileID: %s", profile_id.text)
        
        # Corriger tous les TaxScheme/ID qui doivent être 'VAT'
        for tax_scheme in root.findall('.//cac:TaxScheme', namespaces):
            tax_id = tax_scheme.find('cbc:ID', namespaces)
            if tax_id is not None and tax_id.text != 'VAT':
                _logger.info("TaxScheme/ID corrigé: %s -> VAT", tax_id.text)
                tax_id.text = 'VAT'
        
        return etree.tostring(root, encoding='UTF-8', xml_declaration=True)

    def action_generate_ubl_xml(self):
        """Génère le XML UBL BIS Billing 3.0 compatible avec les plateformes PDP."""
        xml_content, filename = self._generate_xml('ubl')
        
        # Pour les tests PDP (EAS 0225), transformer le XML au format attendu
        seller = self.company_id.partner_id
        if seller.peppol_eas == '0225' and seller.peppol_endpoint:
            _logger.info("PDP Test mode: Transformation du XML pour superpdp.tech")
            
            # Transformer le XML (namespaces inline, CustomizationID, ProfileID)
            xml_content = self._transform_xml_for_pdp(xml_content)
            
            # Remplacer le VAT par l'endpoint PDP dans CompanyID
            xml_str = xml_content.decode('utf-8')
            if self.company_id.vat:
                xml_str = xml_str.replace(
                    f'>{self.company_id.vat}<',
                    f'>{seller.peppol_endpoint}<'
                )
            xml_content = xml_str.encode('utf-8')
            
            _logger.info("PDP Test mode: XML transformé avec succès")
        
        return self._create_attachment(xml_content, filename)

    def action_generate_facturx_pdf(self):
        """Génère le PDF Factur-X conforme PDF/A-3."""
        self.ensure_one()
        
        if not FACTURX_LIB_AVAILABLE:
            raise models.ValidationError(
                "La bibliothèque 'facturx' n'est pas installée.\n"
                "Installez-la avec: pip install facturx"
            )
        
        # Générer le XML CII
        xml_content, _ = self._generate_xml('cii')
        
        # Générer le PDF via le rapport standard
        report = self.env.ref('account.account_invoices')
        pdf_content, _ = report.with_context(force_report_rendering=True)._render_qweb_pdf(
            report.report_name, res_ids=self.ids
        )
        
        # Générer le PDF Factur-X conforme PDF/A-3
        lang = self.partner_id.lang.replace('_', '-') if self.partner_id.lang else 'fr-FR'
        pdf_facturx = generate_from_binary(
            pdf_content,
            xml_content,
            flavor='factur-x',
            level='extended',
            check_xsd=False,
            pdf_metadata={
                'author': self.company_id.name,
                'keywords': f"Factur-X, Invoice, {self.name}",
                'title': f"Facture {self.name}",
                'subject': f"Facture {self.name} - {self.partner_id.name}",
            },
            lang=lang,
        )
        
        filename = f"{self.name.replace('/', '_')}_facturx.pdf"
        return self._create_attachment(pdf_facturx, filename, 'application/pdf')

    def _get_superpdp_legal_notes(self):
        """Retourne les mentions légales obligatoires BR-FR-05 pour les factures françaises.
        
        Returns:
            list: Liste de tuples (code, contenu) pour les notes légales
        """
        company = self.company_id
        
        # Récupérer les paramètres de paiement depuis les conditions de paiement ou valeurs par défaut
        late_payment_rate = "3 fois le taux d'intérêt légal"
        recovery_fee = "40"  # Indemnité forfaitaire de recouvrement en euros
        discount_text = "Pas d'escompte pour paiement anticipé"
        
        # Essayer de récupérer des valeurs personnalisées si disponibles
        if hasattr(company, 'is_late_payment_rate') and company.is_late_payment_rate:
            late_payment_rate = company.is_late_payment_rate
        if hasattr(company, 'is_recovery_fee') and company.is_recovery_fee:
            recovery_fee = company.is_recovery_fee
        if hasattr(company, 'is_discount_text') and company.is_discount_text:
            discount_text = company.is_discount_text
        
        notes = [
            ('PMD', f"Pénalités de retard : {late_payment_rate}"),
            ('PMT', f"Indemnité forfaitaire pour frais de recouvrement : {recovery_fee} EUR"),
            ('AAB', discount_text),
        ]
        
        return notes

    def _format_superpdp_date(self, date_val):
        """Formate une date au format CII (YYYYMMDD)."""
        if not date_val:
            date_val = datetime.now().date()
        return date_val.strftime('%Y%m%d')

    def _format_superpdp_monetary(self, amount, decimals=2):
        """Formate un montant monétaire."""
        return float_repr(amount, decimals)

    def _get_unece_uom_code(self, uom):
        """Retourne le code UNECE pour une unité de mesure."""
        # Codes UNECE standards
        uom_mapping = {
            'unit(s)': 'C62',
            'units': 'C62', 
            'unit': 'C62',
            'unité(s)': 'C62',
            'unités': 'C62',
            'unité': 'C62',
            'pièce': 'C62',
            'pièce(s)': 'C62',
            'hour(s)': 'HUR',
            'hours': 'HUR',
            'hour': 'HUR',
            'heure(s)': 'HUR',
            'heures': 'HUR',
            'heure': 'HUR',
            'day(s)': 'DAY',
            'days': 'DAY',
            'day': 'DAY',
            'jour(s)': 'DAY',
            'jours': 'DAY',
            'jour': 'DAY',
            'kg': 'KGM',
            'kilogram': 'KGM',
            'km': 'KMT',
            'liter': 'LTR',
            'litre': 'LTR',
            'm': 'MTR',
            'meter': 'MTR',
            'mètre': 'MTR',
        }
        if uom and uom.name:
            uom_name = uom.name.lower().strip()
            return uom_mapping.get(uom_name, 'C62')
        return 'C62'

    def _get_tax_category_code(self, tax):
        """Retourne le code de catégorie de taxe UNECE."""
        if not tax:
            return 'S'
        
        # Taxes à taux zéro
        if tax.amount == 0:
            if 'exonéré' in (tax.name or '').lower() or 'exempt' in (tax.name or '').lower():
                return 'E'  # Exempt
            elif 'intracommunautaire' in (tax.name or '').lower() or 'intra' in (tax.name or '').lower():
                return 'K'  # Intra-community supply
            elif 'export' in (tax.name or '').lower():
                return 'G'  # Export
            else:
                return 'Z'  # Zero rated
        
        return 'S'  # Standard rated

    def _generate_superpdp_xml(self):
        """Génère un XML Factur-X conforme au profil EN16931 pour SuperPDP.
        
        Ce XML est conforme aux validations:
        - EN16931-CII-validation.xslt
        - BR-FR-Flux2 (mentions légales françaises)
        - Sans DefinedTradeContact ni URIUniversalCommunication dans ShipToTradeParty
        
        Returns:
            tuple: (xml_bytes, filename)
        """
        self.ensure_one()
        
        if not LXML_AVAILABLE:
            raise models.ValidationError("La bibliothèque 'lxml' n'est pas installée.")
        
        invoice = self
        
        # Créer le document XML racine
        nsmap = {
            'rsm': CII_NS['rsm'],
            'ram': CII_NS['ram'],
            'udt': CII_NS['udt'],
            'qdt': CII_NS['qdt'],
        }
        
        RSM = '{%s}' % CII_NS['rsm']
        RAM = '{%s}' % CII_NS['ram']
        UDT = '{%s}' % CII_NS['udt']
        
        root = etree.Element(RSM + 'CrossIndustryInvoice', nsmap=nsmap)
        
        # === ExchangedDocumentContext ===
        doc_context = etree.SubElement(root, RSM + 'ExchangedDocumentContext')
        
        # BusinessProcessSpecifiedDocumentContextParameter (pour PDP)
        business_process = etree.SubElement(doc_context, RAM + 'BusinessProcessSpecifiedDocumentContextParameter')
        bp_id = etree.SubElement(business_process, RAM + 'ID')
        bp_id.text = 'M1'
        
        # GuidelineSpecifiedDocumentContextParameter - Profil EN16931
        guideline = etree.SubElement(doc_context, RAM + 'GuidelineSpecifiedDocumentContextParameter')
        gl_id = etree.SubElement(guideline, RAM + 'ID')
        gl_id.text = 'urn:cen.eu:en16931:2017'
        
        # === ExchangedDocument ===
        exchanged_doc = etree.SubElement(root, RSM + 'ExchangedDocument')
        
        doc_id = etree.SubElement(exchanged_doc, RAM + 'ID')
        doc_id.text = invoice.name
        
        type_code = etree.SubElement(exchanged_doc, RAM + 'TypeCode')
        type_code.text = '380' if invoice.move_type == 'out_invoice' else '381'
        
        issue_date_time = etree.SubElement(exchanged_doc, RAM + 'IssueDateTime')
        date_string = etree.SubElement(issue_date_time, UDT + 'DateTimeString', format='102')
        date_string.text = self._format_superpdp_date(invoice.invoice_date)
        
        # Ajouter les notes (narration + mentions légales BR-FR-05)
        # Note générale de la facture
        if invoice.narration:
            note_elem = etree.SubElement(exchanged_doc, RAM + 'IncludedNote')
            note_content = etree.SubElement(note_elem, RAM + 'Content')
            note_content.text = html2plaintext(invoice.narration)
        
        # Mentions légales obligatoires BR-FR-05
        for code, content in self._get_superpdp_legal_notes():
            note_elem = etree.SubElement(exchanged_doc, RAM + 'IncludedNote')
            note_content = etree.SubElement(note_elem, RAM + 'Content')
            note_content.text = content
            note_code = etree.SubElement(note_elem, RAM + 'SubjectCode')
            note_code.text = code
        
        # === SupplyChainTradeTransaction ===
        supply_chain = etree.SubElement(root, RSM + 'SupplyChainTradeTransaction')
        
        # === Invoice Lines ===
        line_index = 0
        for line in invoice.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
            line_index += 1
            self._add_superpdp_invoice_line(supply_chain, line, line_index, RAM, UDT)
        
        # === ApplicableHeaderTradeAgreement ===
        trade_agreement = etree.SubElement(supply_chain, RAM + 'ApplicableHeaderTradeAgreement')
        
        # BuyerReference
        buyer_ref = etree.SubElement(trade_agreement, RAM + 'BuyerReference')
        buyer_ref.text = invoice.commercial_partner_id.ref or invoice.partner_id.name[:35]
        
        # SellerTradeParty
        self._add_superpdp_seller_party(trade_agreement, RAM)
        
        # BuyerTradeParty
        self._add_superpdp_buyer_party(trade_agreement, RAM)
        
        # BuyerOrderReferencedDocument
        if invoice.ref or invoice.name:
            order_ref_doc = etree.SubElement(trade_agreement, RAM + 'BuyerOrderReferencedDocument')
            order_ref_id = etree.SubElement(order_ref_doc, RAM + 'IssuerAssignedID')
            order_ref_id.text = invoice.ref or invoice.name
        
        # === ApplicableHeaderTradeDelivery ===
        trade_delivery = etree.SubElement(supply_chain, RAM + 'ApplicableHeaderTradeDelivery')
        
        # ShipToTradeParty - Version simplifiée pour EN16931 (sans DefinedTradeContact ni URIUniversalCommunication)
        ship_to = invoice.commercial_partner_id
        if hasattr(invoice, 'partner_shipping_id') and invoice.partner_shipping_id and invoice.partner_shipping_id.id:
            ship_to = invoice.partner_shipping_id
        
        ship_to_party = etree.SubElement(trade_delivery, RAM + 'ShipToTradeParty')
        
        ship_to_name = etree.SubElement(ship_to_party, RAM + 'Name')
        ship_to_name.text = ship_to.display_name or ship_to.name or 'Client'
        
        # Adresse postale - OBLIGATOIRE: CountryID doit être présent (BR-57)
        # On ne crée PostalTradeAddress que si on a un pays, sinon on utilise FR par défaut
        ship_to_country_code = ship_to.country_id.code if ship_to.country_id else 'FR'
        
        ship_to_address = etree.SubElement(ship_to_party, RAM + 'PostalTradeAddress')
        if ship_to.zip:
            ship_to_zip = etree.SubElement(ship_to_address, RAM + 'PostcodeCode')
            ship_to_zip.text = ship_to.zip
        if ship_to.street:
            ship_to_line1 = etree.SubElement(ship_to_address, RAM + 'LineOne')
            ship_to_line1.text = ship_to.street
        if ship_to.street2:
            ship_to_line2 = etree.SubElement(ship_to_address, RAM + 'LineTwo')
            ship_to_line2.text = ship_to.street2
        if ship_to.city:
            ship_to_city = etree.SubElement(ship_to_address, RAM + 'CityName')
            ship_to_city.text = ship_to.city
        # CountryID est OBLIGATOIRE dans PostalTradeAddress (BR-57)
        ship_to_country = etree.SubElement(ship_to_address, RAM + 'CountryID')
        ship_to_country.text = ship_to_country_code
        
        # ActualDeliverySupplyChainEvent
        if invoice.invoice_date:
            actual_delivery = etree.SubElement(trade_delivery, RAM + 'ActualDeliverySupplyChainEvent')
            occurrence = etree.SubElement(actual_delivery, RAM + 'OccurrenceDateTime')
            occ_date = etree.SubElement(occurrence, UDT + 'DateTimeString', format='102')
            occ_date.text = self._format_superpdp_date(invoice.invoice_date)
        
        # === ApplicableHeaderTradeSettlement ===
        trade_settlement = etree.SubElement(supply_chain, RAM + 'ApplicableHeaderTradeSettlement')
        
        # PaymentReference
        if invoice.payment_reference:
            pay_ref = etree.SubElement(trade_settlement, RAM + 'PaymentReference')
            pay_ref.text = invoice.payment_reference
        
        # InvoiceCurrencyCode
        currency_code = etree.SubElement(trade_settlement, RAM + 'InvoiceCurrencyCode')
        currency_code.text = invoice.currency_id.name or 'EUR'
        
        # SpecifiedTradeSettlementPaymentMeans
        if invoice.partner_bank_id and invoice.partner_bank_id.sanitized_acc_number:
            payment_means = etree.SubElement(trade_settlement, RAM + 'SpecifiedTradeSettlementPaymentMeans')
            pm_type_code = etree.SubElement(payment_means, RAM + 'TypeCode')
            pm_type_code.text = '30'  # Credit transfer
            
            creditor_account = etree.SubElement(payment_means, RAM + 'PayeePartyCreditorFinancialAccount')
            if invoice.partner_bank_id.acc_type == 'iban':
                iban_id = etree.SubElement(creditor_account, RAM + 'IBANID')
                iban_id.text = invoice.partner_bank_id.sanitized_acc_number
            else:
                prop_id = etree.SubElement(creditor_account, RAM + 'ProprietaryID')
                prop_id.text = invoice.partner_bank_id.sanitized_acc_number
        
        # ApplicableTradeTax (résumé des taxes)
        self._add_superpdp_tax_summary(trade_settlement, RAM)
        
        # SpecifiedTradePaymentTerms
        payment_terms = etree.SubElement(trade_settlement, RAM + 'SpecifiedTradePaymentTerms')
        if invoice.invoice_payment_term_id:
            pt_desc = etree.SubElement(payment_terms, RAM + 'Description')
            pt_desc.text = invoice.invoice_payment_term_id.name
        if invoice.invoice_date_due:
            due_date = etree.SubElement(payment_terms, RAM + 'DueDateDateTime')
            due_date_str = etree.SubElement(due_date, UDT + 'DateTimeString', format='102')
            due_date_str.text = self._format_superpdp_date(invoice.invoice_date_due)
        
        # SpecifiedTradeSettlementHeaderMonetarySummation
        monetary_sum = etree.SubElement(trade_settlement, RAM + 'SpecifiedTradeSettlementHeaderMonetarySummation')
        
        line_total = etree.SubElement(monetary_sum, RAM + 'LineTotalAmount')
        line_total.text = self._format_superpdp_monetary(invoice.amount_untaxed)
        
        tax_basis = etree.SubElement(monetary_sum, RAM + 'TaxBasisTotalAmount')
        tax_basis.text = self._format_superpdp_monetary(invoice.amount_untaxed)
        
        tax_total = etree.SubElement(monetary_sum, RAM + 'TaxTotalAmount', currencyID=invoice.currency_id.name or 'EUR')
        tax_total.text = self._format_superpdp_monetary(invoice.amount_tax)
        
        grand_total = etree.SubElement(monetary_sum, RAM + 'GrandTotalAmount')
        grand_total.text = self._format_superpdp_monetary(invoice.amount_total)
        
        prepaid = etree.SubElement(monetary_sum, RAM + 'TotalPrepaidAmount')
        prepaid.text = self._format_superpdp_monetary(invoice.amount_total - invoice.amount_residual)
        
        due_payable = etree.SubElement(monetary_sum, RAM + 'DuePayableAmount')
        due_payable.text = self._format_superpdp_monetary(invoice.amount_residual)
        
        # Générer le XML
        xml_bytes = etree.tostring(root, encoding='UTF-8', xml_declaration=True, pretty_print=True)
        filename = f"{invoice.name.replace('/', '_')}_superpdp.xml"
        
        return xml_bytes, filename

    def _add_superpdp_invoice_line(self, parent, line, index, RAM, UDT):
        """Ajoute une ligne de facture au XML."""
        line_item = etree.SubElement(parent, RAM + 'IncludedSupplyChainTradeLineItem')
        
        # AssociatedDocumentLineDocument
        assoc_doc = etree.SubElement(line_item, RAM + 'AssociatedDocumentLineDocument')
        line_id = etree.SubElement(assoc_doc, RAM + 'LineID')
        line_id.text = str(index)
        
        # SpecifiedTradeProduct
        product = etree.SubElement(line_item, RAM + 'SpecifiedTradeProduct')
        if line.product_id and line.product_id.barcode:
            global_id = etree.SubElement(product, RAM + 'GlobalID', schemeID='0160')
            global_id.text = line.product_id.barcode
        if line.product_id and line.product_id.default_code:
            seller_id = etree.SubElement(product, RAM + 'SellerAssignedID')
            seller_id.text = line.product_id.default_code
        prod_name = etree.SubElement(product, RAM + 'Name')
        # Utiliser la description de la ligne de facture (line.name) et non le nom du produit
        prod_name.text = line.name[:256] if line.name else (line.product_id.name if line.product_id else 'Article')
        
        # SpecifiedLineTradeAgreement
        trade_agreement = etree.SubElement(line_item, RAM + 'SpecifiedLineTradeAgreement')
        
        # GrossPriceProductTradePrice
        gross_price = etree.SubElement(trade_agreement, RAM + 'GrossPriceProductTradePrice')
        gross_amount = etree.SubElement(gross_price, RAM + 'ChargeAmount')
        
        # Calculer le prix unitaire brut (avant remise)
        if line.quantity:
            unit_price = line.price_unit
            gross_amount.text = self._format_superpdp_monetary(unit_price)
            
            # Remise
            if line.discount:
                allowance = etree.SubElement(gross_price, RAM + 'AppliedTradeAllowanceCharge')
                indicator_elem = etree.SubElement(allowance, RAM + 'ChargeIndicator')
                indicator = etree.SubElement(indicator_elem, UDT + 'Indicator')
                indicator.text = 'false'
                actual_amount = etree.SubElement(allowance, RAM + 'ActualAmount')
                discount_amount = unit_price * line.discount / 100
                actual_amount.text = self._format_superpdp_monetary(discount_amount)
        else:
            gross_amount.text = '0.00'
        
        # NetPriceProductTradePrice
        net_price = etree.SubElement(trade_agreement, RAM + 'NetPriceProductTradePrice')
        net_amount = etree.SubElement(net_price, RAM + 'ChargeAmount')
        if line.quantity:
            net_unit_price = line.price_unit * (1 - (line.discount or 0) / 100)
            net_amount.text = self._format_superpdp_monetary(net_unit_price)
        else:
            net_amount.text = '0.00'
        
        # SpecifiedLineTradeDelivery
        trade_delivery = etree.SubElement(line_item, RAM + 'SpecifiedLineTradeDelivery')
        billed_qty = etree.SubElement(trade_delivery, RAM + 'BilledQuantity', 
                                       unitCode=self._get_unece_uom_code(line.product_uom_id))
        billed_qty.text = str(line.quantity)
        
        # SpecifiedLineTradeSettlement
        trade_settlement = etree.SubElement(line_item, RAM + 'SpecifiedLineTradeSettlement')
        
        # ApplicableTradeTax par ligne
        for tax in line.tax_ids:
            applicable_tax = etree.SubElement(trade_settlement, RAM + 'ApplicableTradeTax')
            tax_type = etree.SubElement(applicable_tax, RAM + 'TypeCode')
            tax_type.text = 'VAT'
            tax_category = etree.SubElement(applicable_tax, RAM + 'CategoryCode')
            tax_category.text = self._get_tax_category_code(tax)
            if tax.amount_type == 'percent':
                tax_rate = etree.SubElement(applicable_tax, RAM + 'RateApplicablePercent')
                tax_rate.text = str(tax.amount)
        
        # SpecifiedTradeSettlementLineMonetarySummation
        line_sum = etree.SubElement(trade_settlement, RAM + 'SpecifiedTradeSettlementLineMonetarySummation')
        line_total = etree.SubElement(line_sum, RAM + 'LineTotalAmount')
        line_total.text = self._format_superpdp_monetary(line.price_subtotal)

    def _add_superpdp_seller_party(self, parent, RAM):
        """Ajoute les informations du vendeur."""
        seller = self.company_id.partner_id
        
        seller_party = etree.SubElement(parent, RAM + 'SellerTradeParty')
        
        # GlobalID pour PDP
        if hasattr(seller, 'peppol_endpoint') and seller.peppol_endpoint and hasattr(seller, 'peppol_eas') and seller.peppol_eas:
            global_id = etree.SubElement(seller_party, RAM + 'GlobalID', schemeID=seller.peppol_eas)
            global_id.text = seller.peppol_endpoint
        
        seller_name = etree.SubElement(seller_party, RAM + 'Name')
        seller_name.text = seller.display_name
        
        # SpecifiedLegalOrganization (SIRET)
        siret = None
        if hasattr(self.company_id, 'siret') and self.company_id.siret:
            siret = self.company_id.siret
        elif self.company_id.company_registry:
            siret = self.company_id.company_registry
        
        if siret:
            legal_org = etree.SubElement(seller_party, RAM + 'SpecifiedLegalOrganization')
            legal_id = etree.SubElement(legal_org, RAM + 'ID', schemeID='0002')
            legal_id.text = siret
        
        # DefinedTradeContact
        contact = etree.SubElement(seller_party, RAM + 'DefinedTradeContact')
        person_name = etree.SubElement(contact, RAM + 'PersonName')
        person_name.text = seller.name
        if seller.phone or seller.mobile:
            tel = etree.SubElement(contact, RAM + 'TelephoneUniversalCommunication')
            tel_number = etree.SubElement(tel, RAM + 'CompleteNumber')
            tel_number.text = seller.phone or seller.mobile
        if seller.email:
            email_com = etree.SubElement(contact, RAM + 'EmailURIUniversalCommunication')
            email_uri = etree.SubElement(email_com, RAM + 'URIID')
            email_uri.text = seller.email
        
        # PostalTradeAddress
        address = etree.SubElement(seller_party, RAM + 'PostalTradeAddress')
        if seller.zip:
            postal_code = etree.SubElement(address, RAM + 'PostcodeCode')
            postal_code.text = seller.zip
        if seller.street:
            line_one = etree.SubElement(address, RAM + 'LineOne')
            line_one.text = seller.street
        if seller.street2:
            line_two = etree.SubElement(address, RAM + 'LineTwo')
            line_two.text = seller.street2
        if seller.city:
            city = etree.SubElement(address, RAM + 'CityName')
            city.text = seller.city
        if seller.country_id:
            country = etree.SubElement(address, RAM + 'CountryID')
            country.text = seller.country_id.code
        
        # URIUniversalCommunication (Electronic Address pour vendeur)
        if hasattr(seller, 'peppol_endpoint') and seller.peppol_endpoint and hasattr(seller, 'peppol_eas') and seller.peppol_eas:
            uri_com = etree.SubElement(seller_party, RAM + 'URIUniversalCommunication')
            uri_id = etree.SubElement(uri_com, RAM + 'URIID', schemeID=seller.peppol_eas)
            uri_id.text = seller.peppol_endpoint
        
        # SpecifiedTaxRegistration (VAT)
        if self.company_id.vat:
            tax_reg = etree.SubElement(seller_party, RAM + 'SpecifiedTaxRegistration')
            tax_id = etree.SubElement(tax_reg, RAM + 'ID', schemeID='VA')
            tax_id.text = self.company_id.vat

    def _add_superpdp_buyer_party(self, parent, RAM):
        """Ajoute les informations de l'acheteur."""
        buyer = self.partner_id
        commercial = self.commercial_partner_id
        
        buyer_party = etree.SubElement(parent, RAM + 'BuyerTradeParty')
        
        # GlobalID pour PDP
        if hasattr(buyer, 'peppol_endpoint') and buyer.peppol_endpoint and hasattr(buyer, 'peppol_eas') and buyer.peppol_eas:
            global_id = etree.SubElement(buyer_party, RAM + 'GlobalID', schemeID=buyer.peppol_eas)
            global_id.text = buyer.peppol_endpoint
        
        buyer_name = etree.SubElement(buyer_party, RAM + 'Name')
        buyer_name.text = buyer.display_name
        
        # SpecifiedLegalOrganization (SIRET)
        siret = None
        if hasattr(commercial, 'siret') and commercial.siret:
            siret = commercial.siret
        elif commercial.company_registry:
            siret = commercial.company_registry
        
        if siret:
            legal_org = etree.SubElement(buyer_party, RAM + 'SpecifiedLegalOrganization')
            legal_id = etree.SubElement(legal_org, RAM + 'ID', schemeID='0002')
            legal_id.text = siret
        
        # DefinedTradeContact (autorisé pour l'acheteur)
        contact = etree.SubElement(buyer_party, RAM + 'DefinedTradeContact')
        person_name = etree.SubElement(contact, RAM + 'PersonName')
        person_name.text = buyer.name
        if buyer.phone or buyer.mobile:
            tel = etree.SubElement(contact, RAM + 'TelephoneUniversalCommunication')
            tel_number = etree.SubElement(tel, RAM + 'CompleteNumber')
            tel_number.text = buyer.phone or buyer.mobile
        if buyer.email:
            email_com = etree.SubElement(contact, RAM + 'EmailURIUniversalCommunication')
            email_uri = etree.SubElement(email_com, RAM + 'URIID')
            email_uri.text = buyer.email
        
        # PostalTradeAddress
        address = etree.SubElement(buyer_party, RAM + 'PostalTradeAddress')
        if buyer.zip:
            postal_code = etree.SubElement(address, RAM + 'PostcodeCode')
            postal_code.text = buyer.zip
        if buyer.street:
            line_one = etree.SubElement(address, RAM + 'LineOne')
            line_one.text = buyer.street
        if buyer.street2:
            line_two = etree.SubElement(address, RAM + 'LineTwo')
            line_two.text = buyer.street2
        if buyer.city:
            city = etree.SubElement(address, RAM + 'CityName')
            city.text = buyer.city
        if buyer.country_id:
            country = etree.SubElement(address, RAM + 'CountryID')
            country.text = buyer.country_id.code
        
        # URIUniversalCommunication (Electronic Address pour acheteur)
        if hasattr(buyer, 'peppol_endpoint') and buyer.peppol_endpoint and hasattr(buyer, 'peppol_eas') and buyer.peppol_eas:
            uri_com = etree.SubElement(buyer_party, RAM + 'URIUniversalCommunication')
            uri_id = etree.SubElement(uri_com, RAM + 'URIID', schemeID=buyer.peppol_eas)
            uri_id.text = buyer.peppol_endpoint
        
        # SpecifiedTaxRegistration (VAT)
        if commercial.vat:
            tax_reg = etree.SubElement(buyer_party, RAM + 'SpecifiedTaxRegistration')
            tax_id = etree.SubElement(tax_reg, RAM + 'ID', schemeID='VA')
            tax_id.text = commercial.vat

    def _add_superpdp_tax_summary(self, parent, RAM):
        """Ajoute le résumé des taxes."""
        invoice = self
        
        # Grouper les taxes par taux et catégorie
        tax_groups = {}
        for line in invoice.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
            for tax in line.tax_ids:
                key = (tax.amount, self._get_tax_category_code(tax), tax.amount_type)
                if key not in tax_groups:
                    tax_groups[key] = {
                        'amount': tax.amount,
                        'category_code': self._get_tax_category_code(tax),
                        'amount_type': tax.amount_type,
                        'base': 0,
                        'tax_amount': 0,
                    }
                tax_groups[key]['base'] += line.price_subtotal
        
        # Calculer les montants de taxe
        for key, group in tax_groups.items():
            if group['amount_type'] == 'percent':
                group['tax_amount'] = group['base'] * group['amount'] / 100
        
        # Ajouter chaque groupe de taxe au XML
        for (rate, category, amount_type), group in tax_groups.items():
            tax_elem = etree.SubElement(parent, RAM + 'ApplicableTradeTax')
            
            calc_amount = etree.SubElement(tax_elem, RAM + 'CalculatedAmount')
            calc_amount.text = self._format_superpdp_monetary(group['tax_amount'])
            
            type_code = etree.SubElement(tax_elem, RAM + 'TypeCode')
            type_code.text = 'VAT'
            
            basis_amount = etree.SubElement(tax_elem, RAM + 'BasisAmount')
            basis_amount.text = self._format_superpdp_monetary(group['base'])
            
            cat_code = etree.SubElement(tax_elem, RAM + 'CategoryCode')
            cat_code.text = group['category_code']
            
            due_type_code = etree.SubElement(tax_elem, RAM + 'DueDateTypeCode')
            due_type_code.text = '5'  # Tax is exigible on the date on the invoice
            
            if amount_type == 'percent':
                rate_percent = etree.SubElement(tax_elem, RAM + 'RateApplicablePercent')
                rate_percent.text = str(rate)

    def action_generate_superpdp_xml(self):
        """Génère le XML Factur-X conforme au profil EN16931 pour SuperPDP."""
        self.ensure_one()
        
        xml_content, filename = self._generate_superpdp_xml()
        
        _logger.info("=== Génération SuperPDP XML pour la facture %s ===", self.name)
        _logger.info("Contenu XML:\n%s", xml_content.decode('utf-8'))
        
        return self._create_attachment(xml_content, filename)

    def action_generate_superpdp_pdf(self):
        """Génère le PDF Factur-X conforme EN16931 avec le XML intégré pour SuperPDP."""
        self.ensure_one()
        
        if not FACTURX_LIB_AVAILABLE:
            raise models.ValidationError(
                "La bibliothèque 'facturx' n'est pas installée.\n"
                "Installez-la avec: pip install facturx"
            )
        
        # Générer le XML SuperPDP conforme EN16931
        xml_content, _ = self._generate_superpdp_xml()
        
        _logger.info("=== Génération PDF Factur-X SuperPDP pour la facture %s ===", self.name)
        
        # Générer le PDF via le rapport standard
        report = self.env.ref('account.account_invoices')
        pdf_content, _ = report.with_context(force_report_rendering=True)._render_qweb_pdf(
            report.report_name, res_ids=self.ids
        )
        
        # Générer le PDF Factur-X conforme PDF/A-3 avec le XML intégré
        lang = self.partner_id.lang.replace('_', '-') if self.partner_id.lang else 'fr-FR'
        
        try:
            # Essayer avec la méthode standard
            pdf_facturx = generate_from_binary(
                pdf_content,
                xml_content,
                flavor='factur-x',
                level='en16931',  # Profil EN16931 (conforme)
                check_xsd=False,
                pdf_metadata={
                    'author': self.company_id.name,
                    'keywords': f"Factur-X, EN16931, Invoice, {self.name}",
                    'title': f"Facture {self.name}",
                    'subject': f"Facture {self.name} - {self.partner_id.name}",
                },
                lang=lang,
                output_pdf_file=None,  # Retourner les bytes directement
            )
        except Exception as e:
            _logger.warning("Erreur avec generate_from_binary standard, essai avec options réduites: %s", e)
            # Essayer sans les métadonnées qui peuvent causer des problèmes
            pdf_facturx = generate_from_binary(
                pdf_content,
                xml_content,
                flavor='factur-x',
                level='en16931',
                check_xsd=False,
            )
        
        filename = f"{self.name.replace('/', '_')}_superpdp.pdf"
        return self._create_attachment(pdf_facturx, filename, 'application/pdf')

    def action_generate_superpdp_pdf_ghostscript(self):
        """Génère le PDF Factur-X EN16931 avec une meilleure conformité PDF/A-3.
        
        Utilise pikepdf pour une meilleure gestion du PDF/A-3 avec XML intégré.
        """
        self.ensure_one()
        
        if not FACTURX_LIB_AVAILABLE:
            raise models.ValidationError(
                "La bibliothèque 'facturx' n'est pas installée.\n"
                "Installez-la avec: pip install facturx"
            )
        
        # Vérifier si pikepdf est disponible
        try:
            import pikepdf
            PIKEPDF_AVAILABLE = True
        except ImportError:
            PIKEPDF_AVAILABLE = False
            _logger.warning("pikepdf non disponible, utilisation de facturx standard")
        
        # Générer le XML SuperPDP conforme EN16931
        xml_content, xml_filename = self._generate_superpdp_xml()
        
        _logger.info("=== Génération PDF Factur-X SuperPDP (PDF/A-3) pour la facture %s ===", self.name)
        
        # Générer le PDF via le rapport standard
        report = self.env.ref('account.account_invoices')
        pdf_content, _ = report.with_context(force_report_rendering=True)._render_qweb_pdf(
            report.report_name, res_ids=self.ids
        )
        
        if PIKEPDF_AVAILABLE:
            # Méthode avec pikepdf pour un meilleur contrôle du PDF/A-3
            pdf_facturx = self._create_facturx_with_pikepdf(pdf_content, xml_content)
        else:
            # Fallback sur facturx standard
            lang = self.partner_id.lang.replace('_', '-') if self.partner_id.lang else 'fr-FR'
            pdf_facturx = generate_from_binary(
                pdf_content,
                xml_content,
                flavor='factur-x',
                level='en16931',
                check_xsd=False,
                pdf_metadata={
                    'author': self.company_id.name,
                    'keywords': f"Factur-X, EN16931, Invoice, {self.name}",
                    'title': f"Facture {self.name}",
                    'subject': f"Facture {self.name} - {self.partner_id.name}",
                },
                lang=lang,
            )
        
        filename = f"{self.name.replace('/', '_')}_superpdp_pdfa.pdf"
        return self._create_attachment(pdf_facturx, filename, 'application/pdf')

    def _create_facturx_with_pikepdf(self, pdf_content, xml_content):
        """Crée un PDF Factur-X en utilisant pikepdf pour un meilleur contrôle PDF/A-3.
        
        Args:
            pdf_content: bytes du PDF source
            xml_content: bytes du XML Factur-X
            
        Returns:
            bytes: PDF Factur-X conforme
        """
        import pikepdf
        import tempfile
        import os
        from datetime import datetime
        from io import BytesIO
        
        # D'abord, utiliser facturx pour créer le PDF avec XML intégré
        lang = self.partner_id.lang.replace('_', '-') if self.partner_id.lang else 'fr-FR'
        
        pdf_with_xml = generate_from_binary(
            pdf_content,
            xml_content,
            flavor='factur-x',
            level='en16931',
            check_xsd=False,
            pdf_metadata={
                'author': self.company_id.name,
                'keywords': f"Factur-X, EN16931, Invoice, {self.name}",
                'title': f"Facture {self.name}",
                'subject': f"Facture {self.name} - {self.partner_id.name}",
            },
            lang=lang,
        )
        
        # Ouvrir avec pikepdf pour optimiser et corriger les problèmes PDF/A
        try:
            with pikepdf.open(BytesIO(pdf_with_xml)) as pdf:
                # Définir les métadonnées PDF/A
                with pdf.open_metadata() as meta:
                    meta['dc:title'] = f"Facture {self.name}"
                    meta['dc:creator'] = [self.company_id.name]
                    meta['dc:description'] = f"Facture {self.name} - {self.partner_id.name}"
                    meta['pdf:Producer'] = 'Odoo / pikepdf / facturx'
                    meta['xmp:CreatorTool'] = 'Odoo ERP'
                    meta['xmp:CreateDate'] = datetime.now().isoformat()
                    meta['xmp:ModifyDate'] = datetime.now().isoformat()
                
                # Sauvegarder avec optimisation
                output = BytesIO()
                pdf.save(
                    output,
                    linearize=True,  # Optimisation pour le web
                    compress_streams=True,
                )
                return output.getvalue()
                
        except Exception as e:
            _logger.warning("Erreur pikepdf, retour au PDF facturx standard: %s", e)
            return pdf_with_xml

