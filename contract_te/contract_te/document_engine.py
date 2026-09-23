"""Le contrat comme document : PDF figé, empreinte, identité des parties (Phase 15).

Jusqu'ici le contrat n'existait qu'en base — une fiche, des clauses instanciées, un cycle de vie.
Personne ne pouvait *lire* le contrat, et surtout personne ne pouvait l'**envoyer**. Ce module
produit le document lui-même : en-tête à l'identité de notre entité, parties, objet, durée, montant,
les clauses dans l'ordre avec leur texte déjà résolu (Phase 13), puis le bloc de signatures.

Deux principes :

* **On fige, on ne régénère pas.** Le PDF est produit une fois, à la transmission pour signature, et
  attaché au contrat avec son empreinte **SHA-256** dans `hash_document`. Ce qu'on a envoyé au
  cocontractant et ce qu'on relit six mois plus tard sont ainsi prouvablement le même document. Une
  régénération est possible (`generer_pdf(forcer=True)`) mais reste un geste explicite, tracé par le
  changement d'empreinte.
* **Aucune identité en dur.** Qui contracte se lit dans `Contract Settings` (Single), avec repli sur
  `Website Settings` puis sur la constante de `clause_variables`. Le site ne porte aucune `Company`
  — pas d'ERPNext installé — d'où ce Single plutôt qu'une dépendance.

Divergence assumée avec docs/04-PLAN-REFONTE.md §15.1, qui prévoyait un **Print Format**. Le gabarit
vit ici en fichier (`templates/pdf/contrat.html`), rendu par `frappe.render_template` puis converti
par `frappe.utils.pdf.get_pdf` — le moteur PDF du framework est bien celui de Frappe. Motif : une
mise en page de contrat de plusieurs centaines de lignes tenait mal dans un champ `html` de fixture,
et le rendu par Print Format traîne avec lui l'en-tête de lettre et les styles d'impression du Desk,
qu'il aurait fallu neutraliser un à un. À rebasculer en Print Format si le métier veut retoucher la
mise en page depuis le Desk — le contexte (`contexte_document`) est déjà séparé du gabarit pour ça.
"""

import hashlib

import frappe
from frappe import _
from frappe.utils import flt, fmt_money, formatdate, now_datetime

from contract_te.contract_te import clause_variables

# Gabarit du document contractuel. Chemin relatif à la racine du bench (convention des templates
# d'app Frappe), pas au module.
TEMPLATE_PDF = "contract_te/templates/pdf/contrat.html"

_PARTIE_NOUS = "Notre entreprise"
_PARTIE_TIERS = "Cocontractant"


# ------------------------------------------------------------------
# Identité de notre entité
# ------------------------------------------------------------------
def identite_entreprise():
	"""Qui contracte, de notre côté : dict prêt pour l'en-tête du PDF.

	Chaîne de repli délibérée — `Contract Settings` d'abord (le seul endroit paramétrable),
	`Website Settings.app_name` ensuite (souvent laissé à « Frappe », donc ignoré s'il vaut ça), et
	en dernier recours la constante de `clause_variables`, pour qu'un PDF ne sorte jamais sans nom."""
	s = frappe.get_cached_doc("Contract Settings") if \
		frappe.db.exists("DocType", "Contract Settings") else None

	app_name = frappe.db.get_single_value("Website Settings", "app_name") or ""
	if app_name.strip().lower() in ("", "frappe"):
		app_name = ""

	raison = (getattr(s, "raison_sociale", "") or "").strip() or app_name \
		or clause_variables.ENTREPRISE_PAR_DEFAUT

	logo = (getattr(s, "logo", "") or "").strip() \
		or (frappe.db.get_single_value("Website Settings", "app_logo") or "")

	return {
		"raison_sociale": raison,
		"forme_juridique": (getattr(s, "forme_juridique", "") or "").strip(),
		"capital_social": (getattr(s, "capital_social", "") or "").strip(),
		"rccm": (getattr(s, "rccm", "") or "").strip(),
		"nif": (getattr(s, "nif", "") or "").strip(),
		"siege_social": (getattr(s, "siege_social", "") or "").strip(),
		"ville": (getattr(s, "ville", "") or "").strip(),
		"pays": (getattr(s, "pays", "") or "").strip(),
		"telephone": (getattr(s, "telephone", "") or "").strip(),
		"email": (getattr(s, "email", "") or "").strip(),
		"site_web": (getattr(s, "site_web", "") or "").strip(),
		"logo": logo,
		"mentions_pied": (getattr(s, "mentions_pied", "") or "").strip(),
		"signataire_nom": (getattr(s, "signataire_nom", "") or "").strip(),
		"signataire_fonction": (getattr(s, "signataire_fonction", "") or "").strip(),
		"lieu_signature": (getattr(s, "lieu_signature", "") or "").strip(),
	}


def _identite_tiers(contrat):
	if not contrat.get("tiers"):
		return {"raison_sociale": _("Cocontractant à désigner")}
	t = frappe.db.get_value(
		"Tiers", contrat.tiers,
		["raison_sociale", "nom_commercial", "forme_juridique", "rccm", "nif", "pays",
		 "contact_nom", "contact_fonction", "contact_email", "contact_telephone"],
		as_dict=True) or frappe._dict()
	return {
		"raison_sociale": t.raison_sociale or contrat.tiers,
		"nom_commercial": t.nom_commercial or "",
		"forme_juridique": t.forme_juridique or "",
		"rccm": t.rccm or "",
		"nif": t.nif or "",
		"pays": t.pays or "",
		"contact_nom": t.contact_nom or "",
		"contact_fonction": t.contact_fonction or "",
		"contact_email": t.contact_email or "",
		"contact_telephone": t.contact_telephone or "",
	}


# ------------------------------------------------------------------
# Contexte du document
# ------------------------------------------------------------------
def contexte_document(contrat):
	"""Tout ce que le gabarit a besoin de savoir. Séparé du gabarit à dessein : c'est ce qui rendrait
	un basculement vers un Print Format sans réécriture."""
	if isinstance(contrat, str):
		contrat = frappe.get_doc("Contract", contrat)

	demande = None
	if contrat.get("contract_request"):
		demande = frappe.db.get_value(
			"Contract Request", contrat.contract_request,
			["objet", "description_besoin", "devise", "duree_mois", "montant_estime",
			 "montant_total_engagement"], as_dict=True)
	demande = demande or frappe._dict()

	devise = demande.devise or "XOF"
	montant = flt(contrat.get("montant_engage")) or flt(demande.montant_total_engagement) \
		or flt(demande.montant_estime)

	# Les textes sont déjà résolus et figés à la composition (Phase 13). Une clause instanciée avant
	# cette phase, ou dont le texte serait resté vide, se rabat sur le corpus au moment du tirage —
	# sans quoi le PDF afficherait un article vide sans que personne ne comprenne pourquoi.
	contexte_variables = None
	articles = []
	for row in (contrat.get("clauses") or []):
		texte = (row.texte_final or "").strip()
		titre = frappe.db.get_value("Contract Clause", row.clause, "titre") or row.clause
		if not texte:
			if contexte_variables is None:
				contexte_variables = clause_variables.contexte_depuis_contrat(contrat)
			brut = frappe.db.get_value("Contract Clause", row.clause, "texte") or ""
			texte = clause_variables.rendre(brut, contexte_variables)
		articles.append({
			"numero": len(articles) + 1,
			"code": row.clause,
			"titre": titre,
			"texte": texte,
			"obligatoire": row.obligatoire,
			"negociee": row.origine == "Négociée",
		})

	nous = identite_entreprise()
	signataires_nous = [s for s in (contrat.get("signataires") or []) if s.partie == _PARTIE_NOUS]
	signataires_tiers = [s for s in (contrat.get("signataires") or []) if s.partie == _PARTIE_TIERS]

	tiers = _identite_tiers(contrat)
	# À défaut de signataire désigné, on imprime celui du paramétrage / le contact du tiers : un
	# contrat part à la signature avec un bloc nominatif, pas avec deux cadres vides.
	if not signataires_nous and (nous["signataire_nom"] or nous["raison_sociale"]):
		signataires_nous = [frappe._dict({"nom": nous["signataire_nom"],
										  "fonction": nous["signataire_fonction"],
										  "date_signature": None})]
	if not signataires_tiers:
		signataires_tiers = [frappe._dict({"nom": tiers.get("contact_nom") or "",
										   "fonction": tiers.get("contact_fonction") or "",
										   "date_signature": None})]

	return {
		"contrat": contrat,
		"nous": nous,
		"tiers": tiers,
		"objet": contrat.get("intitule_officiel") or demande.objet or "",
		"description_besoin": demande.description_besoin or "",
		"categorie": contrat.get("categorie_contrat") or "",
		"reference": contrat.name,
		"devise": devise,
		"montant": montant,
		"montant_fmt": fmt_money(montant, currency=devise) if montant else "",
		"duree_mois": demande.duree_mois or 0,
		"date_signature": formatdate(contrat.date_signature) if contrat.get("date_signature") else "",
		"date_prise_effet": formatdate(contrat.date_prise_effet) if contrat.get("date_prise_effet") else "",
		"date_expiration": formatdate(contrat.date_expiration) if contrat.get("date_expiration") else "",
		"articles": articles,
		"signataires_nous": signataires_nous,
		"signataires_tiers": signataires_tiers,
		"edite_le": formatdate(now_datetime(), "dd/MM/yyyy"),
	}


def rendre_html(contrat):
	"""Le contrat en HTML — sert le PDF et l'aperçu à l'écran, pour qu'ils ne divergent jamais."""
	return frappe.render_template(TEMPLATE_PDF, contexte_document(contrat))


# ------------------------------------------------------------------
# PDF figé
# ------------------------------------------------------------------
def _nom_fichier(contrat):
	return f"{contrat.name}-contrat.pdf"


def fichier_pdf(contrat_name):
	"""Le `File` du PDF figé, ou None. Recherché par son attachement au contrat plutôt que par le
	chemin stocké : un fichier renommé côté Desk reste retrouvable."""
	fichiers = frappe.get_all(
		"File",
		filters={"attached_to_doctype": "Contract", "attached_to_name": contrat_name,
				 "attached_to_field": "document_pdf"},
		fields=["name", "file_url", "file_name", "creation"],
		order_by="creation desc", limit=1, ignore_permissions=True)
	return fichiers[0] if fichiers else None


def generer_pdf(contrat, forcer=False):
	"""Produit (ou retrouve) le PDF du contrat et l'attache. Retourne le dict du `File`.

	Idempotent par défaut : si un PDF est déjà attaché, il est renvoyé tel quel — c'est le sens même
	d'un document figé. `forcer = True` en produit un nouveau et met l'empreinte à jour."""
	if isinstance(contrat, str):
		contrat = frappe.get_doc("Contract", contrat)

	existant = fichier_pdf(contrat.name)
	if existant and not forcer:
		return existant

	from frappe.utils.pdf import get_pdf

	html = rendre_html(contrat)
	contenu = get_pdf(html, options={
		"margin-top": "22mm", "margin-bottom": "20mm",
		"margin-left": "16mm", "margin-right": "16mm",
	})

	fichier = frappe.get_doc({
		"doctype": "File",
		"file_name": _nom_fichier(contrat),
		"attached_to_doctype": "Contract",
		"attached_to_name": contrat.name,
		"attached_to_field": "document_pdf",
		"content": contenu,
		"is_private": 1,
	}).insert(ignore_permissions=True)

	empreinte = hashlib.sha256(contenu).hexdigest()
	# `db_set` plutôt que `save` : le contrat est soumis (`docstatus = 1`) à ce stade du cycle, et
	# ces deux champs sont des constats, pas une modification métier à revalider.
	contrat.db_set("document_pdf", fichier.file_url, update_modified=False)
	contrat.db_set("hash_document", empreinte, update_modified=False)

	return {"name": fichier.name, "file_url": fichier.file_url,
			"file_name": fichier.file_name, "hash": empreinte}


def empreinte_du_pdf(contrat_name):
	"""Recalcule l'empreinte du PDF attaché et la compare à celle enregistrée.

	Retourne `{"attendue", "obtenue", "conforme"}` — ce qui rend le figeage vérifiable au lieu de
	simplement déclaré. `conforme` est None si l'un des deux termes manque."""
	attendue = frappe.db.get_value("Contract", contrat_name, "hash_document")
	f = fichier_pdf(contrat_name)
	if not f or not attendue:
		return {"attendue": attendue, "obtenue": None, "conforme": None}
	contenu = frappe.get_doc("File", f.name).get_content()
	if isinstance(contenu, str):
		contenu = contenu.encode("utf-8")
	obtenue = hashlib.sha256(contenu).hexdigest()
	return {"attendue": attendue, "obtenue": obtenue, "conforme": obtenue == attendue}
