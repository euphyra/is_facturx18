# Factur-X Electronic Address

Module Odoo 18 pour la génération de factures électroniques Factur-X conformes aux exigences françaises.

## Fonctionnalités

### 1. Adresse électronique URIUniversalCommunication
Ajout de l'élément `URIUniversalCommunication` (BT-34 pour le vendeur, BT-49 pour l'acheteur) requis par les plateformes de facturation électronique agréées.

### 2. Boutons de génération SuperPDP
Génération de factures Factur-X conformes au profil **EN16931** et aux exigences françaises **BR-FR-05**, validées par les Plateformes de Dématérialisation Partenaires (PDP).

## Contexte

La facturation électronique B2B devient obligatoire en France :
- **1er septembre 2026** : Obligation de réception pour toutes les entreprises
- **1er septembre 2026** : Obligation d'émission pour les grandes entreprises et ETI
- **1er septembre 2027** : Obligation d'émission pour les PME et micro-entreprises

Ce module complète le module standard Odoo `account_edi_ubl_cii` en ajoutant les éléments requis pour la conformité PDP.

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

### Boutons disponibles sur les factures

Le module ajoute **5 boutons** sur les factures validées :

| Bouton | Format | Description |
|--------|--------|-------------|
| **Factur-X (PDF)** | PDF Factur-X | Génère un PDF avec XML intégré (format Odoo standard Extended) |
| **UBL BIS3 (XML)** | XML UBL | Génère un fichier XML au format UBL BIS3 (Peppol) |
| **SuperPDP (XML)** | XML CII | Génère un XML Factur-X profil EN16931, conforme aux exigences françaises |
| **Factur-X SuperPDP** | PDF Factur-X | Génère un PDF avec le XML SuperPDP intégré |
| **Factur-X SuperPDP (PDF/A)** | PDF/A-3 | Tentative de génération PDF/A-3 (voir limitations ci-dessous) |

### Bouton "SuperPDP (XML)" - Recommandé pour les PDP

Ce bouton génère un XML Factur-X qui respecte :

#### Profil EN16931
- URN : `urn:cen.eu:en16931:2017`
- Format Cross-Industry Invoice (CII) D22B

#### Conformité CII-SR-312 et CII-SR-313
Le `ShipToTradeParty` ne contient **PAS** :
- `DefinedTradeContact` (interdit par CII-SR-312)
- `URIUniversalCommunication` (interdit par CII-SR-313)

#### Conformité BR-FR-05 (Exigence française)
Ajout automatique des mentions légales obligatoires avec `SubjectCode` :

| Code | Mention |
|------|---------|
| **PMT** | Conditions de paiement (ex: "Paiement à 30 jours fin de mois") |
| **PMD** | Escompte (ex: "Pas d'escompte pour paiement anticipé") |
| **AAB** | Pénalités de retard (ex: "En cas de retard de paiement, une pénalité de 3 fois le taux d'intérêt légal sera appliquée...") |

#### Conformité BR-57
Le `CountryID` est **toujours** présent dans `PostalTradeAddress` (obligatoire).

### Bouton "Factur-X SuperPDP" 

Génère un PDF contenant :
1. Le rendu visuel de la facture
2. Le XML SuperPDP intégré en pièce jointe

Utilise la bibliothèque Python `facturx` pour intégrer le XML dans le PDF.

### Bouton "Générer Factur-X" (Odoo standard) 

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
- **SuperPDP** : https://www.superpdp.tech/outils/validateur-facture-electronique/
- **FacturX API** : https://facturxapi.com — moteur de validation et de réparation Factur-X EN16931 (Schematron + XSD, conversion PDF → PDF/A-3, extraction structurée), intégrable en REST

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

Le module gère deux profils :

| Bouton | Profil | URN |
|--------|--------|-----|
| Factur-X (PDF) | Extended | `urn:cen.eu:en16931:2017#conformant#urn:factur-x.eu:1p0:extended` |
| SuperPDP | EN16931 | `urn:cen.eu:en16931:2017` |

Le profil **EN16931** est recommandé pour les PDP car plus strict et mieux validé.

## Limitation connue : PDF/A-3

### Problème

Le bouton "Factur-X SuperPDP (PDF/A)" tente de générer un PDF/A-3 conforme, mais **la validation PDF/A échoue** sur les validateurs externes.

### Cause technique

1. **wkhtmltopdf** (utilisé par Odoo pour générer les PDF) ne produit pas de PDF/A conformes
2. La conversion post-génération avec **Ghostscript** détruit le XML intégré
3. Les bibliothèques Python (**pikepdf**, **pypdf**) ne peuvent pas convertir un PDF standard en PDF/A conforme

### Impact

- Le **XML est valide** et conforme aux schématrons
- Le **PDF est fonctionnel** mais n'est pas certifié PDF/A-3
- Les validateurs comme facturxapi.com signalent une erreur PDF/A

### Solution de contournement

**Ce n'est pas bloquant pour les PDP** : la plupart des plateformes acceptent :
- Le XML seul (bouton "SuperPDP (XML)")
- Le PDF avec XML intégré même si non PDF/A strict

### Solution définitive (non implémentée)

Pour obtenir un vrai PDF/A-3, il faudrait :
- Utiliser **WeasyPrint** au lieu de wkhtmltopdf (nécessite refonte des templates)
- Ou utiliser un service externe de conversion PDF/A

## Fichiers du module

```
is_facturx18/
├── __init__.py
├── __manifest__.py
├── README.md                    # Cette documentation
├── data/
│   └── cii_templates.xml        # Template héritant du module standard
├── models/
│   ├── __init__.py
│   ├── account_move.py          # Génération XML SuperPDP et PDF Factur-X
│   └── res_partner.py           # Champs Peppol sur les partenaires
└── views/
    ├── account_move_view.xml    # Boutons de génération
    └── res_partner_views.xml    # Vues pour les champs Peppol
```

## Dépendances Python

```bash
# Obligatoire pour la génération PDF Factur-X
pip install facturx

# Optionnel (non utilisé actuellement)
pip install pikepdf
```

## Changelog

### Version 18.0.2.0.0
- Ajout des boutons SuperPDP pour génération conforme aux PDP françaises
- Génération XML profil EN16931 (au lieu de Extended)
- Conformité CII-SR-312/CII-SR-313 : ShipToTradeParty simplifié
- Conformité BR-FR-05 : Mentions légales PMT, PMD, AAB avec SubjectCode
- Conformité BR-57 : CountryID toujours présent dans PostalTradeAddress
- Génération PDF Factur-X avec XML intégré
- Documentation des limitations PDF/A-3

### Version 18.0.1.0.0
- Correction de l'ordre des éléments XML pour conformité XSD Factur-X Extended
- `URIUniversalCommunication` placé après `PostalTradeAddress`

## Auteur

**InfoSaône**  
https://www.infosaone.com  
contact@infosaone.com

## Licence

AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html)
