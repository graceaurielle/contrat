"""Reprise des données existantes après la bascule du cycle de vie sur le contrat (Phase 12).

Avant la Phase 12, la demande portait tout le parcours (analyse, Due Diligence, rédaction,
validation, signature) et le contrat ne naissait qu'à la fin, en « En préparation ». Désormais la
demande s'arrête à « Prise en charge » et c'est le contrat qui porte le cycle complet.

Les documents déjà en base sont donc dans des états qui n'existent plus. Ce patch les ramène dans
le nouveau modèle sans rien perdre :

* toute demande engagée au-delà de la soumission passe en « Prise en charge » — son travail se
  poursuit sur le contrat ;
* si elle n'avait pas encore de contrat (l'ancien modèle ne le créait qu'à la signature), il est
  créé ici et reprend l'état où la demande en était ;
* les `Contract Approval` orphelins — le circuit était rattaché à la demande — sont rattachés au
  contrat, qui est ce qu'on valide désormais ;
* idem pour les dérogations.

Les écritures se font en `db.set_value` : les transitions de workflow correspondantes n'existent
plus, et rejouer un parcours n'aurait ici aucun sens — on décrit un état atteint, on ne le
franchit pas.

Les `Workflow State` / `Workflow Action Master` devenus inutiles (« En cours d'analyse », « À
signer », « Signée », « Clôturée », « En préparation »…) ne sont volontairement pas supprimés :
au moment où ce patch s'exécute, les lignes de workflow qui les référencent encore n'ont pas
encore été réécrites par la synchronisation des fixtures. Ce sont des enregistrements de
référence inertes une fois les workflows à jour.
"""

import os

import frappe

from contract_te.contract_te import contract_lifecycle_engine

_ETAT_REPRIS = "Prise en charge"

# États de demande qui ne franchissaient rien (le parcours n'avait pas commencé) : on n'y touche pas.
_ETATS_CONSERVES = {"Brouillon", "Soumise au Juridique", "Rejetée", _ETAT_REPRIS}

# Où le contrat reprend le dossier, selon l'état où la demande s'était arrêtée. Seul « En
# validation » se transpose tel quel : un circuit y est déjà ouvert, et ses décisions sont des
# actes signés qu'on ne rejoue pas. Tous les autres états reprennent à l'instruction — dans
# l'ancien modèle le contrat, quand il existait, n'était de toute façon qu'« En préparation », et
# la Due Diligence comme la rédaction se refont désormais depuis le contrat.
_ETAT_CONTRAT_REPRIS = {"En validation": "En validation"}
_ETAT_CONTRAT_DEFAUT = contract_lifecycle_engine.ETAT_INITIAL_CONTRAT

# États du Contract Lifecycle Workflow soumis (docstatus 1). En deçà, le contrat reste modifiable.
_ETATS_SOUMIS = {
	"En validation", "En attente de signature", "Signé", "En cours d'exécution", "Suspendu",
	"En renouvellement", "Résilié", "Expiré", "Archivé", "Rejeté",
}

# Notifications de la Phase 11 : toutes écoutaient des états de demande qui n'existent plus. Les
# trois premières sont remplacées par des notifications de contrat portant un autre nom ; les deux
# dernières gardent leur nom mais changent de DocType, ce qu'une simple réimportation de fixture ne
# ferait pas proprement. On les supprime donc avant que les fixtures ne recréent les nouvelles (la
# synchronisation des fixtures s'exécute après les patches, cf. frappe/migrate.py).
_NOTIFICATIONS_OBSOLETES = [
	"CT - Demande en rédaction", "CT - Demande à signer", "CT - Demande signée",
	"CT - Passage en Due Diligence", "CT - Informations complémentaires demandées",
]


def execute():
	_retirer_anciens_workflows()
	_normaliser_demandes()
	_reporter_qualification_sur_contrats()
	_rattacher_enfants_au_contrat()
	_supprimer_notifications_obsoletes()
	_reinstaller_workflows()


def _retirer_anciens_workflows():
	"""Supprime les deux workflows de la Phase 11 avant de toucher aux données.

	Ils décrivent un modèle qui n'existe plus, et tant qu'ils sont en base ils s'opposent à la
	reprise : créer un contrat en « En instruction » lèverait « transition non autorisée depuis
	En préparation », puisque `Document.validate_workflow` compare tout état de départ au premier
	état du workflow actif. Les fixtures réinstallent les nouveaux juste après ce patch
	(post_schema_updates → sync_fixtures, cf. frappe/migrate.py).

	Les `Workflow Action` en attente sont supprimées dans la foulée : ce sont des invitations à
	franchir des transitions qui n'existent plus.

	Les nouveaux workflows sont réinstallés à la fin du patch (`_reinstaller_workflows`) : la
	synchronisation des fixtures le referait de toute façon, mais s'en remettre à elle laisserait
	le site sans workflow entre les deux — et sans rattrapage possible si ce patch est rejoué
	seul."""
	for nom in ("Contract Request Workflow", "Contract Lifecycle Workflow"):
		if frappe.db.exists("Workflow", nom):
			frappe.delete_doc("Workflow", nom, force=True, ignore_permissions=True,
							  delete_permanently=True)

	frappe.db.delete("Workflow Action", {"reference_doctype": ["in", ("Contract Request", "Contract")]})
	frappe.clear_cache(doctype="Contract Request")
	frappe.clear_cache(doctype="Contract")


def _normaliser_demandes():
	for demande in frappe.get_all("Contract Request", fields=["name", "workflow_state"]):
		etat = demande.workflow_state or "Brouillon"
		if etat in _ETATS_CONSERVES:
			continue

		frappe.db.set_value("Contract Request", demande.name, "workflow_state", _ETAT_REPRIS,
							update_modified=False)

		contrat = contract_lifecycle_engine.contrat_lie(demande.name)
		if not contrat:
			doc = frappe.get_doc("Contract Request", demande.name)
			doc.workflow_state = _ETAT_REPRIS  # le document en mémoire précède le set_value ci-dessus
			contrat = contract_lifecycle_engine.creer_contrat_depuis_demande(doc).name
			# Le juriste qui suivait le dossier, plutôt que l'utilisateur du patch.
			juriste = doc.get("juriste_assigne") or _dernier_decideur(demande.name)
			if juriste:
				frappe.db.set_value("Contract", contrat, "juriste_assigne", juriste,
									update_modified=False)

		statut = _ETAT_CONTRAT_REPRIS.get(etat, _ETAT_CONTRAT_DEFAUT)
		frappe.db.set_value("Contract", contrat, {
			"statut": statut,
			"docstatus": 1 if statut in _ETATS_SOUMIS else 0,
		}, update_modified=False)
		frappe.logger().info(
			f"[contract_te] Phase 12 — {demande.name} « {etat} » → « {_ETAT_REPRIS} », "
			f"{contrat} → « {statut} »")

	# Contrats restés dans l'état d'entrée de l'ancien modèle, sans demande à reprendre.
	for nom in frappe.get_all("Contract", filters={"statut": "En préparation"}, pluck="name"):
		frappe.db.set_value("Contract", nom, "statut", _ETAT_CONTRAT_DEFAUT, update_modified=False)


def _reporter_qualification_sur_contrats():
	"""Recopie sur les contrats existants les champs que la Phase 12 y a introduits.

	Un contrat créé sous l'ancien modèle n'a ni demandeur, ni juriste, ni criticité : ces données
	vivaient sur la demande. Or c'est désormais le contrat qui les porte — le circuit de validation
	se dimensionne sur sa criticité, la Due Diligence se déclenche sur son `dd_requise`, et le
	demandeur est celui qu'on relance quand des informations manquent. Sans ce report, ces contrats
	généreraient un circuit vide et ne notifieraient personne."""
	champs = list(contract_lifecycle_engine._CHAMPS_REPORTES)
	for contrat in frappe.get_all("Contract", filters={"contract_request": ["is", "set"]},
								  fields=["name", "contract_request", "categorie_criticite"]):
		if contrat.categorie_criticite:
			continue  # déjà qualifié : c'est un contrat né du nouveau modèle
		demande = frappe.db.get_value("Contract Request", contrat.contract_request, champs,
									  as_dict=True)
		if not demande:
			continue
		valeurs = {c: demande.get(c) for c in champs}
		if not valeurs.get("juriste_assigne"):
			valeurs["juriste_assigne"] = _dernier_decideur(contrat.contract_request)
		valeurs = {c: v for c, v in valeurs.items() if v is not None}
		if valeurs:
			frappe.db.set_value("Contract", contrat.name, valeurs, update_modified=False)


def _dernier_decideur(demande_name):
	"""Dernier valideur ayant tranché sur cette demande — meilleur candidat pour reprendre le
	dossier quand la demande n'avait pas de juriste assigné."""
	decideurs = frappe.get_all(
		"Contract Approval", filters={"contract_request": demande_name, "decideur": ["is", "set"]},
		fields=["decideur"], order_by="date_decision desc", limit=1)
	return decideurs[0].decideur if decideurs else None


def _rattacher_enfants_au_contrat():
	"""Rattache au contrat ce que l'ancien modèle rattachait à la demande."""
	for doctype in ("Contract Approval", "Contract Derogation"):
		for ligne in frappe.get_all(doctype, filters={"contrat": ["is", "not set"]},
									fields=["name", "contract_request"]):
			if not ligne.contract_request:
				continue
			contrat = contract_lifecycle_engine.contrat_lie(ligne.contract_request)
			if not contrat:
				# Rien à rattacher : la demande n'a jamais donné de contrat (rejet, brouillon).
				continue
			frappe.db.set_value(doctype, ligne.name, "contrat", contrat, update_modified=False)


def _reinstaller_workflows():
	"""Réinstalle immédiatement les workflows de la Phase 12 depuis les fixtures de l'app.

	Les trois fichiers sont importés dans l'ordre des dépendances : un `Workflow Document State`
	pointe un `Workflow State` par Link, une `Workflow Transition` un `Workflow Action Master`."""
	from frappe.core.doctype.data_import.data_import import import_doc

	for fichier in ("workflow_state.json", "workflow_action_master.json", "workflow.json"):
		import_doc(os.path.join(dossier_fixtures(), fichier), sort=True)


def dossier_fixtures():
	return frappe.get_app_path("contract_te", "fixtures")


def _supprimer_notifications_obsoletes():
	# Le filtre sur le DocType rend la suppression rejouable : deux de ces notifications gardent
	# leur nom et sont recréées sur « Contract » par les fixtures — les redemander ici ne doit pas
	# emporter les nouvelles.
	for nom in _NOTIFICATIONS_OBSOLETES:
		if frappe.db.get_value("Notification", nom, "document_type") == "Contract Request":
			frappe.delete_doc("Notification", nom, force=True, ignore_permissions=True)
