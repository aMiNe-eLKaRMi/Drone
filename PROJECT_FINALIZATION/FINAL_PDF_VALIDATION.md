# Rapport PDF des inspections — 8 déc. 2026

Générateur : `backend/app/hub/pdf.py` (reportlab).
- L'**instantané** (`freeze`) fige les données au moment de la publication.
- Le **rendu** (`render`) produit la version complète (administrateur) ou personnelle (client).

| Exigence (§9) | Statut | Preuve |
|---|---|---|
| Identité, référence, titre, date | VALIDÉ | Section « Identification » |
| Bâtiments, appartements, périmètre réellement inspecté | VALIDÉ | Exemple : « 1 sortie(s) du drone · 3 point(s) photographié(s) sur 3 prévus » |
| Nombres de photos, validées, sans anomalie, anomalies confirmées, non validées | VALIDÉ | Section « Synthèse » |
| Répartition par type | VALIDÉ | Tableau Fissure, Fuite, Décollement, Corrosion, Gonflement |
| Photos d'anomalies confirmées avec nom métier, localisation, type et validation | VALIDÉ | Bloc par anomalie : image ≤ 8,6 cm, `BL_A13_I001.jpg`, « Bâtiment L · appartement A13 · étage 3 », « Fissure, Fuite », « Validée par Lina Benali le … » |
| Date de génération | VALIDÉ | En-tête « Identification » |
| Mention provisoire si l'inspection n'est pas entièrement validée | VALIDÉ | Bandeau « RAPPORT PROVISOIRE » et filigrane PROVISOIRE (aperçu de l'inspection 372 : 2 photos validées sur 112) |
| Publication bloquée tant que tout n'est pas validé | VALIDÉ | 409 (test `test_report_is_provisional_until_validated_then_versioned_and_client_scoped`) ; bouton désactivé |
| Aperçu, génération, téléchargement | VALIDÉ | Aperçu intégré à la page (iframe `blob:`, CSP `frame-src 'self' blob:`) et bouton Télécharger |
| Publication versionnée, historique conservé | VALIDÉ | V1, V2… ; une nouvelle version n'est publiée que si les validations ont changé (sinon 409) ; toutes les versions restent téléchargeables |
| Copie client limitée à ses logements | VALIDÉ | Copie de Yasmine : « Version personnelle : seuls vos logements… » ; elle contient `BL_A13_I001.jpg`, pas l'anomalie de façade `BL_F04_E03_I001.jpg` présente dans la version administrateur |
| Plus de « Zone » dans le PDF | VALIDÉ | Ligne « Bâtiment : … — Zone » remplacée par le bâtiment et la localisation, y compris pour l'ancien format |

Correction faite pendant la recette : la ligne « Résidence » répétait le nom de la résidence contenu dans l'adresse. Elle affiche désormais « Résidence Saada ».

Limite : dans Chromium en mode sans interface, l'iframe d'aperçu apparaît grise faute de visionneuse PDF. Les PDF ont été vérifiés par extraction du texte et rendu des pages (PyMuPDF, environnement temporaire). Ils sont copiés dans `evidence/web_redesign_20261208/scenario*/`.
