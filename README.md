# Factur-X Electronic Address

Module Odoo 18 pour ajouter l'adresse électronique (URIUniversalCommunication) dans les factures Factur-X.

## Contexte

La facturation électronique B2B devient obligatoire en France :
- **1er septembre 2026** : Obligation de réception pour toutes les entreprises
- **1er septembre 2026** : Obligation d'émission pour les grandes entreprises et ETI
- **1er septembre 2027** : Obligation d'émission pour les PME et micro-entreprises

Ce module complète le module standard Odoo `account_edi_ubl_cii` en ajoutant l'élément `URIUniversalCommunication` (BT-34 pour le vendeur, BT-49 pour l'acheteur) requis par les plateformes de facturation électronique agréées.

## Prérequis

### Modules Odoo requis
- `account_edi_ubl_cii` (module standard Odoo, auto-installé)

### Configuration de la société (vendeur)

1. Aller dans **Paramètres → Utilisateurs et sociétés → Sociétés**
2. Sur la fiche de votre société, onglet **Informations générales** :
   - **Numéro de TVA** : Renseigner votre numéro de TVA intracommunautaire (ex: `FR76529460909`)
   - **Registre de la société** : Renseigner votre SIRET (14 chiffres)
   - **Téléphone** et **Email** : Obligatoires pour Factur-X

3. Dans l'onglet **Facturation** ou via le partenaire lié à la société :
   - **Peppol EAS** : Sélectionner `0009 - France SIRET`
   - **Peppol Endpoint** : Renseigner votre SIRET (14 chiffres)

### Configuration du compte bancaire

1. Aller dans **Comptabilité → Configuration → Comptes bancaires**
2. Créer ou modifier votre compte bancaire :
   - **Numéro de compte** : Votre IBAN complet (ex: `FR7612345678901234567890123`)
   - **Banque** : Sélectionner ou créer la banque avec son BIC

3. Sur chaque facture, sélectionner le **Compte bancaire destinataire** dans l'onglet "Autres informations"

### Configuration des clients (acheteurs)

Sur la fiche de chaque client :
1. **Numéro de TVA** : Si le client est assujetti
2. **Registre de la société** : SIREN ou SIRET du client
3. **Peppol EAS** : `0009 - France SIRET`
4. **Peppol Endpoint** : SIRET du client (14 chiffres)

## Génération d'une facture Factur-X

### Bouton "Générer Factur-X" 

1. Ouvrir une facture validée (état "Comptabilisé")
2. Cliquer sur le bouton **"Générer Factur-X"**
3. Le PDF avec le XML intégré est téléchargé automatiquement

## Structure du XML Factur-X

L'ordre des éléments dans le XML est crucial pour la conformité XSD. Pour le `TradeParty` (vendeur/acheteur), l'ordre est :

1. `Name` - Nom de l'entreprise
2. `SpecifiedLegalOrganization` - SIRET/SIREN
3. `DefinedTradeContact` - Contact (nom, téléphone, email)
4. `PostalTradeAddress` - Adresse postale
5. **`URIUniversalCommunication`** - Adresse électronique (ajouté par ce module)
6. `SpecifiedTaxRegistration` - Numéro de TVA

## Validation du XML Factur-X

### Extraction du XML depuis le PDF

```bash
# Installer la bibliothèque facturx
pip install facturx

# Extraire le XML
facturx-pdfextractxml facture.pdf facture.xml
```

### Validateurs en ligne

- **Validateur Factur-X** : https://services.fnfe-mpe.org
- **Ecosio** : https://ecosio.com/en/peppol-and-xml-document-validator/

## Dépannage

### Erreur "No valid factur-x XML file found in this PDF"

Le XML n'est pas correctement intégré dans le PDF. Vérifiez :
- Le module `account_edi_ubl_cii` est installé
- Le module `is_facturx_electronic_address` est à jour

### Erreur XSD "SpecifiedLegalOrganization: This element is not expected"

L'ordre des éléments XML n'est pas correct. Mettez à jour le module `is_facturx_electronic_address`.

### Erreur "Le champ 'Compte bancaire destinataire' est requis"

Configurez un compte bancaire et sélectionnez-le sur la facture (champ `partner_bank_id`).

### Erreur "Seller.ElectronicAddress manquant"

Configurez les champs Peppol sur la fiche société :
- **Peppol EAS** : `0009`
- **Peppol Endpoint** : Votre SIRET

## Codes EAS pour la France

| Code | Description |
|------|-------------|
| 0009 | France SIRET |
| 0002 | SIREN |
| 9957 | France TVA |

## Niveaux Factur-X

Le module génère du Factur-X niveau **Extended** (le plus complet) :
- `urn:cen.eu:en16931:2017#conformant#urn:factur-x.eu:1p0:extended`

## Fichiers du module

```
is_facturx_electronic_address/
├── __init__.py
├── __manifest__.py
├── README.md              # Cette documentation
├── data/
│   └── cii_templates.xml  # Template héritant du module standard
└── views/
    └── res_partner_views.xml  # (si présent) Vues pour les champs Peppol
```

## Changelog

### Version 18.0.1.0.0
- Correction de l'ordre des éléments XML pour conformité XSD Factur-X Extended
- `URIUniversalCommunication` placé après `PostalTradeAddress`

## Auteur

**InfoSaône**  
https://www.infosaone.com  
contact@infosaone.com

## Licence

AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html)
