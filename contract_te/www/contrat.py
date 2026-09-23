"""Écran de travail du contrat — /contrat?name=…

Depuis la Phase 12 c'est ici que tout le dossier se joue : instruction, Due Diligence, rédaction,
circuit de validation, signature, puis exécution. La demande d'origine (/demande?name=…) n'est plus
qu'une fiche de besoin en lecture. Cette page a donc récupéré ce qui vivait là-bas — le stepper du
cycle complet, le circuit de validation et sa décision, la criticité, le suivi de Due Diligence —
en plus de ce qu'elle portait déjà : risque, échéances, obligations, clauses.
"""

import json

import frappe
from frappe.utils import flt, fmt_money

from contract_te.api import (
	CRITICITES_OBLIGATION,
	_STATUTS_REDACTION,
	FREQUENCES_OBLIGATION,
	PARTIES_OBLIGATION,
	contrat_modifiable,
	peut_agir_sur_document,
	peut_ajouter_obligation,
	peut_decider,
	peut_repondre_remarque,
	transitions_disponibles,
)
from contract_te.contract_te import composition_engine, document_engine, signature_engine
from contract_te.portal_common import base_context, responsables_ct

login_required = True
no_cache = 1

# Ligne de vie principale du contrat (Contract Lifecycle Workflow, champ statut). Les états qui ne
# sont pas une progression — informations demandées, suspension, résiliation, rejet — n'y figurent
# pas : ce sont des parenthèses ou des sorties, signalées en bandeau.
_ORDRE_STATUT = [
	"En instruction", "En rédaction", "En validation",
	"En attente de signature", "Signé", "En cours d'exécution", "En renouvellement",
	"Expiré", "Archivé",
]
# Parenthèse dans l'instruction : le contrat y revient, le stepper reste donc positionné en amont.
_ETAT_INFOS = "Informations complémentaires demandées"
_STATUTS_EXCEPTIONNELS = {"Suspendu", "Résilié", "Rejeté"}

_COULEUR_NIVEAU = {
	"Très faible": "#16a34a", "Faible": "#65a30d", "Modéré": "#d97706",
	"Élevé": "#ea580c", "Critique": "#dc2626",
}
_COULEUR_CRITICITE = {
	"Faible": "#16a34a", "Modérée": "#d97706", "Élevée": "#ea580c", "Critique": "#dc2626",
}
_PILL_STATUT = {
	"Validé": "ok", "Validé sous réserves": "ok", "Refusé": "ko",
	"En cours": "cur", "En attente": "wait", "Ignoré": "skip",
}


def _construire_stepper(statut):
	"""Étapes affichées et position courante."""
	libelles = list(_ORDRE_STATUT)

	reference = "En instruction" if statut == _ETAT_INFOS else statut
	idx = libelles.index(reference) if reference in libelles else 0

	return [
		{"label": lib, "etat": "done" if i < idx else ("current" if i == idx else "todo")}
		for i, lib in enumerate(libelles)
	]


def get_context(context):
	base_context(context, active_page="contrats-liste", title="Contrat")

	name = frappe.form_dict.get("name")
	if not name or not frappe.db.exists("Contract", name):
		frappe.local.flags.redirect_location = "/contrats"
		raise frappe.Redirect

	contract = frappe.get_doc("Contract", name)
	context.title = f"{contract.name} — Contrat"

	cr = frappe.get_doc("Contract Request", contract.contract_request) if contract.contract_request else None
	devise = (cr.devise if cr else None) or "XOF"

	# --- Avancement (stepper) ---
	statut = contract.statut or "En instruction"
	exceptionnel = statut if statut in _STATUTS_EXCEPTIONNELS else (
		_ETAT_INFOS if statut == _ETAT_INFOS else None)
	etapes = _construire_stepper(statut)

	# --- Circuit de validation (Contract Approval) ---
	approvals = frappe.get_all(
		"Contract Approval", filters={"contrat": name},
		fields=["name", "ordre", "etape", "role", "valideur", "statut", "avis", "argumentaire",
				"decideur", "date_decision"],
		order_by="ordre asc",
	)
	for a in approvals:
		a["pill"] = _PILL_STATUT.get(a["statut"], "wait")

	# Étape que l'utilisateur courant peut trancher depuis cette page : le valideur décide là où il
	# consulte le dossier, sans passer par le Desk ni repasser par /contrats-validations.
	ma_validation = next((a for a in approvals if peut_decider(a)), None)

	# --- Criticité (détail explicable) — calculée sur la demande, portée par le contrat ---
	criteres_appliques = []
	try:
		for d in json.loads(contract.detail_criticite or "[]"):
			if d.get("applique"):
				criteres_appliques.append(d)
	except Exception:
		pass

	# --- Risque : dernière évaluation + détail des 9 dimensions ---
	dimensions = []
	tendance = None
	if contract.derniere_evaluation_risque and frappe.db.exists(
		"Contract Risk Assessment", contract.derniere_evaluation_risque):
		assess = frappe.get_doc("Contract Risk Assessment", contract.derniere_evaluation_risque)
		tendance = assess.tendance
		try:
			detail = json.loads(assess.detail_scoring or "{}")
			dimensions = detail.get("dimensions", [])
		except Exception:
			dimensions = []

	niveau = contract.niveau_risque_courant or ""

	# --- Échéances / obligations / clauses ---
	echeances = frappe.get_all(
		"Contract Deadline", filters={"contrat": name},
		fields=["name", "type_echeance", "date_echeance", "statut"], order_by="date_echeance asc",
	)
	obligations = frappe.get_all(
		"Contract Obligation", filters={"contrat": name},
		fields=["name", "libelle", "responsable", "date_execution", "statut", "criticite"],
		order_by="date_execution asc",
	)
	clauses = [
		{"clause": c.clause, "origine": c.origine, "obligatoire": c.obligatoire,
		 "statut_negociation": c.statut_negociation}
		for c in (contract.get("clauses") or [])
	]
	clauses_imposees = [
		{"clause": c.clause, "origine": c.origine, "obligatoire": c.obligatoire,
		 "regle_source": c.regle_source}
		for c in (contract.get("clauses_imposees") or [])
	]

	# --- Composition du contrat : dates/montant/signataires/clauses. Ouverte à tous les rédacteurs
	# tant que le contrat n'est pas transmis pour validation ; au-delà, elle ne reste ouverte qu'au
	# contract manager et au manager juridique (Phase 17), et se referme pour tout le monde une fois
	# le contrat clos. La règle vient de contract_te.api, qui la refera respecter côté serveur
	# (_assert_completion) — une seule source de vérité.
	peut_completer = contrat_modifiable(contract)
	# Modification hors gel : la signaler à l'écran, pour que celui qui rouvre un contrat en cours
	# de validation ou déjà signé sache qu'il ne fait pas un geste ordinaire.
	modification_hors_gel = peut_completer and statut not in _STATUTS_REDACTION
	# La liste de clauses est la vue complète du corps : ce qui est coché à l'enregistrement est ce
	# qui reste au contrat, le reste en sort (api.completer_contrat). Trois précisions à l'écran :
	# — une clause déjà au contrat est cochée, et se décoche pour être retranchée ;
	# — une clause « Négociée » (texte discuté avec le cocontractant) reste verrouillée : la
	#   recomposition la conserverait de toute façon, autant ne pas laisser croire l'inverse ;
	# — une clause imposée par une règle est signalée comme telle, pré-cochée si elle manque.
	# Le catalogue ne propose que les clauses validées, mais une clause présente sur le contrat s'y
	# affiche quel que soit son statut : une ligne absente de la liste serait retirée sans qu'on
	# l'ait décochée.
	deja_presentes = {c.clause: c for c in (contract.get("clauses") or [])}
	suggerees = {c.clause for c in (contract.get("clauses_imposees") or [])}
	filtre_catalogue = [["statut", "=", "Validée"]]
	if deja_presentes:
		filtre_catalogue.append(["name", "in", list(deja_presentes)])
	catalogue_clauses = [
		{
			"name": c.name, "titre": c.titre, "categorie": c.categorie,
			"deja_presente": c.name in deja_presentes,
			"negociee": c.name in deja_presentes
				and deja_presentes[c.name].origine == composition_engine.ORIGINE_NEGOCIEE,
			"imposee": c.name in suggerees,
			"suggeree": c.name in suggerees and c.name not in deja_presentes,
		}
		for c in frappe.get_all(
			"Contract Clause", or_filters=filtre_catalogue,
			fields=["name", "titre", "categorie"], order_by="categorie asc, titre asc",
		)
	]

	# --- Document contractuel et signature (Phase 15). Le PDF est figé à la transmission ; cette
	# carte dit ce qui existe, à qui l'espace de signature a été ouvert, et permet de reprendre la
	# main quand l'automatisme a échoué (moteur PDF indisponible, tiers sans e-mail de contact).
	# Aucun e-mail ne part vers le cocontractant : la carte doit donc dire *où en est l'accès*, la
	# seule chose qui conditionne encore qu'il voie son contrat.
	pdf = document_engine.fichier_pdf(contract.name)
	client_email = contract.get("client_utilisateur")
	context.update({
		"doc_pdf": contract.get("document_pdf"),
		"doc_pdf_nom": pdf.file_name if pdf else None,
		"doc_signe": contract.get("document_signe"),
		"doc_transmis_le": contract.get("date_transmission_signature"),
		"doc_depose_le": contract.get("date_depot_signature"),
		"doc_depose_par": contract.get("depose_par"),
		# Le nom lisible est résolu ICI et pas dans le gabarit : le bac à sable Jinja de Frappe
		# n'expose `get_fullname` que sous `frappe.get_fullname` — `frappe.utils.get_fullname` y
		# vaut None, et l'appeler faisait tomber la page en 500 dès qu'un contrat signé était déposé.
		"doc_depose_par_nom": frappe.utils.get_fullname(contract.get("depose_par"))
			if contract.get("depose_par") else None,
		# --- Retour de notre exemplaire signé au cocontractant : le contrat n'est complet chez lui
		# que lorsqu'il détient le document portant les deux signatures.
		"doc_contresigne": contract.get("document_contresigne"),
		"doc_contresigne_le": contract.get("date_contresignature"),
		"doc_contresigne_par_nom": frappe.utils.get_fullname(contract.get("contresigne_par"))
			if contract.get("contresigne_par") else None,
		"peut_contresigner": signature_engine.peut_contresigner(contract),
		"extensions_depot": ",".join(signature_engine.EXTENSIONS_ACCEPTEES),
		"taille_max_mo": signature_engine.TAILLE_MAX_OCTETS // (1024 * 1024),
		"doc_client": client_email,
		"doc_client_nom": frappe.utils.get_fullname(client_email) if client_email else None,
		# Un compte neuf n'a pas de mot de passe et rien ne lui est envoyé : tant qu'il ne s'est
		# jamais connecté, son lien de première connexion reste à transmettre à la main.
		"doc_client_jamais_connecte": signature_engine.compte_jamais_connecte(client_email),
		"doc_hash": contract.get("hash_document"),
		# Le contact du tiers conditionne l'ouverture de l'espace client : c'est l'identifiant de
		# connexion, pas une adresse d'expédition. Sans lui, aucun compte n'est créé et l'écran doit
		# le dire plutôt que de laisser croire à une transmission.
		"doc_contact_tiers": frappe.db.get_value("Tiers", contract.tiers, "contact_email")
			if contract.get("tiers") else None,
		"peut_document": peut_agir_sur_document(),
		"etat_signature": statut == signature_engine.ETAT_SIGNATURE,
		# --- Remarques du cocontractant (Phase 17). Elles se lisent sur le contrat, à côté du
		# document qu'elles commentent : c'est là qu'on décide de reprendre le texte ou non.
		"remarques": signature_engine.remarques_du_contrat(contract),
		"remarques_ouvertes": signature_engine.remarques_ouvertes(contract),
		"peut_repondre_remarque": peut_repondre_remarque(),
		"statuts_remarque": list(signature_engine.STATUTS_REMARQUE),
		"contract": contract,
		"cr": cr,
		"statut": statut,
		"exceptionnel": exceptionnel,
		"etapes": etapes,
		"approvals": approvals,
		"ma_validation": ma_validation,
		"niveau": niveau,
		"niveau_color": _COULEUR_NIVEAU.get(niveau, "#64748b"),
		"score_risque": contract.score_risque_courant or 0,
		"tendance": tendance,
		"dimensions": dimensions,
		"criticite": contract.categorie_criticite,
		"criticite_color": _COULEUR_CRITICITE.get(contract.categorie_criticite, "#64748b"),
		"score_criticite": contract.score_criticite or 0,
		"criteres_appliques": criteres_appliques,
		# Report en lecture seule d'un dossier explicitement rattaché : il n'y a plus d'étape de due
		# diligence dans le contrat (cf. integrations.due_diligence).
		"dd_request": contract.dd_request,
		"dd_decision": contract.dd_decision,
		"dd_score": contract.dd_score,
		"dd_categorie_risque": contract.dd_categorie_risque,
		"dd_reserves": contract.dd_reserves,
		"dd_date_cloture": contract.dd_date_cloture,
		"montant_fmt": fmt_money(flt(contract.montant_engage), currency=devise) if contract.montant_engage else "—",
		"echeances": echeances,
		"obligations": obligations,
		"clauses": clauses,
		"clauses_imposees": clauses_imposees,
		# Transitions du Contract Lifecycle Workflow réellement ouvertes au rôle de l'utilisateur
		# dans l'état courant — même fonction générique que sur /demande.
		"transitions": transitions_disponibles(contract),
		"peut_completer": peut_completer,
		"modification_hors_gel": modification_hors_gel,
		"catalogue_clauses": catalogue_clauses,
		"peut_ajouter_obligation": statut != "Archivé" and peut_ajouter_obligation(),
		"responsables": responsables_ct(),
		"parties_obligation": PARTIES_OBLIGATION,
		"frequences_obligation": FREQUENCES_OBLIGATION,
		"criticites_obligation": CRITICITES_OBLIGATION,
	})
