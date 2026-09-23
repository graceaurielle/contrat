"""Vocabulaire des variables Jinja utilisables dans le `texte` d'une `Contract Clause`.

Posé en Phase 11 (bibliothèque contractuelle) ; consommé en Phase 13 (matérialisation des clauses
sur le contrat) et en Phase 15 (PDF). Un seul endroit décide de ce qu'une clause peut nommer, pour
qu'une variable écrite dans une trame ne se retrouve jamais sans résolveur en face.

**Règle de conception** : toute variable listée ici doit se résoudre depuis un champ qui existe
réellement (`Contract`, la `Contract Request` liée, le `Tiers`). On n'invente pas de champ ; quand
une donnée n'existe pas au modèle (délai de paiement, lieu du siège…), la clause l'écrit en toutes
lettres dans son texte plutôt que d'ouvrir une variable qui rendrait « None ».

Le vocabulaire natif ci-dessous n'est plus le seul : les juristes peuvent en ajouter depuis la
bibliothèque contractuelle (DocType `Contract Clause Variable`), qui applique exactement la même
règle — soit une valeur fixe, soit un champ vérifié comme existant. `vocabulaire()` fond les deux,
le natif ayant toujours le dernier mot pour qu'un ajout ne puisse pas redéfinir une variable dont
dépendent les clauses livrées.
"""

import frappe
from frappe import _
from frappe.utils import flt, formatdate

# Repli sur la raison sociale du cabinet : le site ne porte aucune entité juridique paramétrée
# (pas d'ERPNext, donc pas de `Company`, et `Website Settings.app_name` vaut « Frappe » par défaut).
# À remplacer par un vrai paramétrage en Phase 15, qui a besoin du même bloc pour l'en-tête du PDF.
ENTREPRISE_PAR_DEFAUT = "AMOAMAN & ASSOCIÉS"

# name -> (libellé affiché, exemple servant l'aperçu de la bibliothèque)
VARIABLES = {
	"entreprise": ("Notre entité", "AMOAMAN & ASSOCIÉS"),
	"reference": ("Référence du contrat", "CTR-2026-00001"),
	"objet": ("Objet du contrat", "Fourniture d'une solution de gestion documentaire"),
	"categorie": ("Catégorie de contrat", "SaaS"),
	"tiers": ("Cocontractant", "SOCIÉTÉ EXEMPLE SA"),
	"tiers_forme_juridique": ("Forme juridique du cocontractant", "SA"),
	"tiers_rccm": ("RCCM du cocontractant", "CI-ABJ-2019-B-12345"),
	"tiers_nif": ("NIF du cocontractant", "1912345 A"),
	"tiers_pays": ("Pays du cocontractant", "Côte d'Ivoire"),
	"montant": ("Montant engagé", "25 000 000"),
	"devise": ("Devise", "XOF"),
	"duree_mois": ("Durée en mois", "24"),
	"date_signature": ("Date de signature", "01-03-2026"),
	"date_prise_effet": ("Date de prise d'effet", "01-04-2026"),
	"date_expiration": ("Date d'expiration", "31-03-2028"),
	"preavis_jours": ("Préavis de dénonciation (jours)", "90"),
	"pays_hebergement": ("Pays d'hébergement des données", "France"),
}


# Clé de cache du vocabulaire fondu. Invalidée par ContractClauseVariable.on_update / on_trash :
# le vocabulaire est relu à chaque rendu de clause, on ne va pas interroger la base à chaque fois.
_CLE_CACHE = "contract_te:vocabulaire_clauses"


def variables_personnalisees():
	"""Variables ajoutées par les juristes : {nom: (libellé, exemple)}. Toujours {} si le DocType
	n'est pas encore migré — l'app doit rester rendable pendant un `bench migrate`."""
	if not frappe.db.table_exists("Contract Clause Variable"):
		return {}
	lignes = frappe.get_all(
		"Contract Clause Variable", filters={"actif": 1},
		fields=["name", "libelle", "exemple"], order_by="libelle asc",
		ignore_permissions=True)
	return {l.name: (l.libelle or l.name, l.exemple or "") for l in lignes}


def vocabulaire():
	"""Vocabulaire complet : le natif, augmenté des variables déclarées par les juristes.

	Le natif est appliqué en dernier : une variable personnalisée ne peut pas se substituer à une
	variable dont dépendent les clauses livrées avec l'app (le DocType le refuse déjà à la saisie,
	cette ligne le garantit même pour des données créées autrement)."""
	fusion = frappe.cache().get_value(_CLE_CACHE)
	if fusion is None:
		fusion = dict(variables_personnalisees())
		fusion.update(VARIABLES)
		frappe.cache().set_value(_CLE_CACHE, fusion, expires_in_sec=3600)
	return fusion


def contexte_exemple():
	"""Jeu de valeurs fictives — sert l'aperçu « rendu » de l'écran de bibliothèque, où aucun contrat
	réel n'est en jeu."""
	return {nom: exemple for nom, (_libelle, exemple) in vocabulaire().items()}


def contexte_depuis_contrat(contract):
	"""Valeurs réelles pour un `Contract`, lues sur le contrat, sa `Contract Request` et son `Tiers`.

	Les champs absents rendent une chaîne vide plutôt que « None » : une clause à trou reste lisible
	et se corrige à la relecture, là où un « None » en plein milieu d'un contrat passe inaperçu."""
	cr = None
	if contract.get("contract_request"):
		cr = frappe.db.get_value(
			"Contract Request", contract.contract_request,
			["objet", "devise", "duree_mois", "preavis_jours", "pays_hebergement",
			 "montant_total_engagement", "montant_estime"],
			as_dict=True,
		)
	cr = cr or frappe._dict()

	tiers = None
	if contract.get("tiers"):
		tiers = frappe.db.get_value(
			"Tiers", contract.tiers,
			["raison_sociale", "forme_juridique", "rccm", "nif", "pays"],
			as_dict=True,
		)
	tiers = tiers or frappe._dict()

	montant = flt(contract.get("montant_engage")) or flt(cr.montant_total_engagement) \
		or flt(cr.montant_estime)

	valeurs = {
		"entreprise": frappe.db.get_single_value("Website Settings", "app_name") or "",
		"reference": contract.get("name") or "",
		"objet": contract.get("intitule_officiel") or cr.objet or "",
		"categorie": contract.get("categorie_contrat") or "",
		"tiers": tiers.raison_sociale or "",
		"tiers_forme_juridique": tiers.forme_juridique or "",
		"tiers_rccm": tiers.rccm or "",
		"tiers_nif": tiers.nif or "",
		"tiers_pays": tiers.pays or "",
		"montant": frappe.utils.fmt_money(montant, currency=cr.devise) if montant else "",
		"devise": cr.devise or "",
		"duree_mois": str(cr.duree_mois or ""),
		"date_signature": formatdate(contract.get("date_signature")) if contract.get("date_signature") else "",
		"date_prise_effet": formatdate(contract.get("date_prise_effet")) if contract.get("date_prise_effet") else "",
		"date_expiration": formatdate(contract.get("date_expiration")) if contract.get("date_expiration") else "",
		"preavis_jours": str(cr.preavis_jours or ""),
		"pays_hebergement": cr.pays_hebergement or "",
	}
	# `app_name` vaut « Frappe » tant que le site n'est pas paramétré : ce nom-là n'a rien à faire
	# dans un contrat.
	if valeurs["entreprise"] in ("", "Frappe"):
		valeurs["entreprise"] = ENTREPRISE_PAR_DEFAUT

	valeurs.update(_valeurs_personnalisees(contract))
	return valeurs


def _valeurs_personnalisees(contract):
	"""Résout les variables déclarées par les juristes pour ce contrat.

	Aucune expression n'est évaluée : chaque variable désigne soit une valeur fixe, soit un champ,
	et le champ a déjà été vérifié comme existant à la saisie (ContractClauseVariable.validate).
	La lecture se fait en base et non sur les `_dict` assemblés plus haut : ceux-ci ne portent que
	les quelques champs du vocabulaire natif, alors qu'une variable personnalisée peut désigner
	n'importe quel champ de la demande ou du tiers. Une valeur absente rend une chaîne vide, comme
	pour le vocabulaire natif — jamais « None » au milieu d'un contrat."""
	if not frappe.db.table_exists("Contract Clause Variable"):
		return {}

	definitions = frappe.get_all(
		"Contract Clause Variable", filters={"actif": 1},
		fields=["name", "source", "champ", "valeur_fixe"], ignore_permissions=True)
	if not definitions:
		return {}

	# Documents d'origine, chargés une seule fois et seulement s'ils sont réellement cités.
	from contract_te.contract_te.doctype.contract_clause_variable.contract_clause_variable import (
		DOCTYPE_PAR_SOURCE,
	)

	cles = {
		"Contrat": contract.get("name"),
		"Demande": contract.get("contract_request"),
		"Tiers": contract.get("tiers"),
	}
	documents = {"Contrat": contract}

	valeurs = {}
	for d in definitions:
		if d.source == "Valeur fixe":
			valeurs[d.name] = d.valeur_fixe or ""
			continue
		if d.source not in documents:
			doctype, cle = DOCTYPE_PAR_SOURCE.get(d.source), cles.get(d.source)
			documents[d.source] = (
				frappe.db.get_value(doctype, cle, "*", as_dict=True) if doctype and cle else None
			) or frappe._dict()
		brut = documents[d.source].get(d.champ)
		valeurs[d.name] = "" if brut is None else str(brut)
	return valeurs


def rendre(texte, contexte):
	"""Substitue les variables d'un texte de clause. Une erreur de rendu ne doit jamais faire
	disparaître la clause : on retourne alors le texte brut, variables apparentes, ce qui se voit à
	la relecture."""
	if not texte:
		return ""
	try:
		return frappe.render_template(texte, contexte)
	except Exception:
		frappe.log_error(title=_("Rendu de clause impossible"), message=frappe.get_traceback())
		return texte


def variables_utilisees(texte):
	"""Variables réellement citées par un texte, dans l'ordre du vocabulaire. Sert l'écran de
	bibliothèque (afficher ce qu'une clause attend) et le contrôle de cohérence des fixtures."""
	if not texte:
		return []
	return [nom for nom in vocabulaire() if "{{ " + nom + " }}" in texte]
