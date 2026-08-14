"""Endpoints whitelisted du portail contractuel (Phase 7).

Écriture uniquement via ces points d'entrée contrôlés : garde de rôle explicite (les rôles de
pilotage due_diligence en lecture n'y ont pas accès), puis insertion. Le moteur de criticité /
déclenchement DD se joue automatiquement dans le validate() de Contract Request — rien à recopier ici.
"""

import json

import frappe
from frappe import _
from frappe.utils import cint, flt

from contract_te.contract_te import contract_lifecycle_engine
from contract_te.integrations import due_diligence as dd
from contract_te.portal_common import CT_ROLES

_ROLES_CREATION = set(CT_ROLES + ["Administrator", "System Manager"])

# Rôles habilités à agir sur l'exécution d'un contrat signé (obligations, échéances). Aligné sur les
# DocPerm en écriture de Contract Obligation / Contract Deadline : le demandeur métier consulte,
# il ne clôt pas une obligation.
_ROLES_EXECUTION = {"CT Contract Manager", "CT Juriste Senior", "CT Manager Juridique",
					"Administrator", "System Manager"}

# Rôles portant le contrat côté Contract Manager : génération depuis la demande, complétion
# (dates/montant/signataires/clauses) et création d'obligation. Aligné sur le DocPerm `create` de
# Contract et de Contract Obligation (le Juriste Senior et le Manager Juridique n'ont là que
# lecture/écriture, jamais création) — un seul jeu de rôles pour les trois, la source d'autorité
# ne change pas d'une action à l'autre.
_ROLES_CONTRACT_MANAGER = {"CT Contract Manager", "Administrator", "System Manager"}


def _assert_createur():
	if not set(frappe.get_roles(frappe.session.user)).intersection(_ROLES_CREATION):
		frappe.throw(_("Vous n'êtes pas autorisé à créer une demande contractuelle."),
					 frappe.PermissionError)


@frappe.whitelist()
def creer_demande(data):
	"""Crée une Contract Request (Brouillon) depuis le portail web. `data` : JSON du formulaire.
	Retourne {name}. Le demandeur est toujours l'utilisateur connecté (jamais usurpable via le payload)."""
	_assert_createur()
	d = json.loads(data) if isinstance(data, str) else (data or {})

	objet = (d.get("objet") or "").strip()
	categorie = d.get("categorie_contrat")
	if not objet or not categorie:
		frappe.throw(_("L'objet et la catégorie de contrat sont obligatoires."))
	if not frappe.db.exists("Contract Category", categorie):
		frappe.throw(_("Catégorie de contrat inconnue."))

	cr = frappe.new_doc("Contract Request")
	cr.demandeur = frappe.session.user
	cr.objet = objet
	cr.description_besoin = d.get("description_besoin")
	cr.categorie_contrat = categorie
	cr.tiers = d.get("tiers") or None
	cr.tiers_nouveau = 1 if d.get("tiers_nouveau") else 0
	cr.montant_estime = flt(d.get("montant_estime")) or 0
	cr.devise = d.get("devise") or "XOF"
	cr.duree_mois = cint(d.get("duree_mois")) or 0
	cr.date_debut_souhaitee = d.get("date_debut_souhaitee") or None
	cr.date_fin_souhaitee = d.get("date_fin_souhaitee") or None
	cr.niveau_urgence = d.get("niveau_urgence") or None
	cr.criticite_metier = d.get("criticite_metier") or None
	cr.impact_operationnel = d.get("impact_operationnel") or None
	cr.pays_hebergement = d.get("pays_hebergement") or None
	cr.transferts_internationaux = 1 if d.get("transferts_internationaux") else 0

	for c in (d.get("categories_donnees") or []):
		if frappe.db.exists("Contract Data Category", c):
			cr.append("categories_donnees", {"categorie": c})
	for r in (d.get("reglementations") or []):
		if frappe.db.exists("Contract Regulation", r):
			cr.append("reglementations", {"reglementation": r})

	cr.insert(ignore_permissions=True)
	return {"name": cr.name}


# ------------------------------------------------------------------
# Avancement du workflow depuis le portail
# ------------------------------------------------------------------
# Le portail n'a longtemps servi qu'à *déposer* une demande, l'avancement se faisant au Desk. Ces
# deux fonctions rendent le cycle complet utilisable depuis le site, sans dupliquer une seule règle :
# tout passe par frappe.model.workflow, seule source de vérité des transitions autorisées.


def transitions_disponibles(cr):
	"""Transitions du Contract Request Workflow réellement ouvertes à l'utilisateur courant.

	Délègue à frappe.model.workflow.get_transitions, qui filtre sur l'état courant, sur le rôle
	(Workflow Transition.allowed) et sur la condition éventuelle. Renvoie [] si le workflow est
	inactif ou l'état non positionné, plutôt que de faire échouer l'affichage de la page."""
	from frappe.model.workflow import get_transitions

	try:
		transitions = get_transitions(cr)
	except Exception:
		return []

	return [
		{
			"action": t.action,
			"next_state": t.next_state,
			# Une transition de rejet ne doit pas s'offrir avec la même emphase qu'une progression.
			"danger": t.next_state == "Rejetée",
		}
		for t in transitions
	]


@frappe.whitelist()
def avancer_demande(data):
	"""Applique une transition de workflow à une Contract Request. `data` : {name, action}.

	Retourne {name, workflow_state, transitions} — l'état obtenu et les actions suivantes, pour que
	le portail se remette à jour sans rechargement complet.

	Aucune règle n'est réimplémentée ici : apply_workflow rejoue get_transitions() côté serveur et
	refuse toute action qui ne serait pas ouverte au rôle de l'appelant dans l'état courant. Les
	verrous métier de contract_te (Due Diligence non clôturée, circuit de validation incomplet)
	s'appliquent d'eux-mêmes, puisqu'ils vivent dans le cycle de sauvegarde du document. Aucun
	ignore_permissions : contrairement à la création, l'avancement doit respecter les DocPerm
	(notamment le `if_owner` du Demandeur métier)."""
	from frappe.model.workflow import apply_workflow

	d = json.loads(data) if isinstance(data, str) else (data or {})
	name = (d.get("name") or "").strip()
	action = (d.get("action") or "").strip()
	if not name or not action:
		frappe.throw(_("La demande et l'action sont obligatoires."))
	if not frappe.db.exists("Contract Request", name):
		frappe.throw(_("Demande introuvable."))

	apply_workflow({"doctype": "Contract Request", "name": name}, action)

	cr = frappe.get_doc("Contract Request", name)
	return {
		"name": cr.name,
		"workflow_state": cr.workflow_state,
		"transitions": transitions_disponibles(cr),
	}


# ------------------------------------------------------------------
# Bascule vers le contrat depuis le portail (Phase 9)
# ------------------------------------------------------------------
# Le contrat naît automatiquement à l'entrée de la demande en « Signée » (cf.
# ContractRequest._maybe_generer_contrat). Ce point d'entrée couvre les demandes déjà au-delà de
# cet état sans contrat lié — notamment celles closes avant l'existence de ce moteur.


def peut_generer_contrat(user=None):
	"""Vrai si `user` peut générer un Contract depuis le portail. Exposé pour que demande.py n'ait
	pas à connaître la liste de rôles."""
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(_ROLES_CONTRACT_MANAGER))


@frappe.whitelist()
def generer_contrat(data):
	"""Génère (ou retourne, idempotent) le Contract d'une Contract Request instruite. `data` :
	{name}. Retourne {name} du contrat.

	Aucune règle n'est dupliquée : l'état requis (« Signée » ou « Clôturée ») et l'idempotence sont
	contrôlés dans contract_lifecycle_engine.creer_contrat_depuis_demande, seule source de vérité
	pour cette bascule, qu'elle soit déclenchée ici ou automatiquement par le workflow."""
	if not peut_generer_contrat():
		frappe.throw(_("Vous n'êtes pas autorisé à générer un contrat."), frappe.PermissionError)

	d = json.loads(data) if isinstance(data, str) else (data or {})
	name = (d.get("name") or "").strip()
	if not name:
		frappe.throw(_("La demande est obligatoire."))
	if not frappe.db.exists("Contract Request", name):
		frappe.throw(_("Demande introuvable."))

	demande = frappe.get_doc("Contract Request", name)
	ctr = contract_lifecycle_engine.creer_contrat_depuis_demande(demande)
	return {"name": ctr.name}


# ------------------------------------------------------------------
# Complétion du contrat — dates, montant, signataires, clauses (Phase 9b)
# ------------------------------------------------------------------
# Le contrat naît volontairement incomplet (cf. contract_lifecycle_engine : ni clauses ni
# signataires ne sont repris de la demande, ils se négocient à la préparation du contrat). Cet
# écran referme cette étape, réservée au Contract Manager tant que le contrat est « En préparation »
# (Contract Lifecycle Workflow, allow_edit) : une fois activé, ces champs ne sont plus modifiables
# depuis ce formulaire — seule l'exécution (obligations, échéances) continue de bouger.

_STATUT_PREPARATION = "En préparation"


def peut_completer_contrat(user=None):
	"""Vrai si `user` peut compléter un contrat « En préparation » depuis le portail."""
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(_ROLES_CONTRACT_MANAGER))


def _assert_completion(contract):
	if not peut_completer_contrat():
		frappe.throw(_("Vous n'êtes pas autorisé à compléter ce contrat."), frappe.PermissionError)
	if contract.statut != _STATUT_PREPARATION:
		frappe.throw(
			_("Le contrat ne peut plus être complété une fois activé (statut actuel : « {0} »)."
			  ).format(contract.statut),
			title=_("Contrat déjà activé"),
		)


@frappe.whitelist()
def completer_contrat(data):
	"""Complète un contrat « En préparation ». `data` : {name, date_signature?, date_prise_effet?,
	date_expiration?, montant_engage?, signataires?: [{nom, fonction, partie, date_signature}],
	clauses?: [code de Contract Clause]}. Retourne {name}.

	Les signataires transmis remplacent la table existante (l'écran en donne la vue complète à
	chaque sauvegarde) ; les clauses, elles, s'AJOUTENT à celles déjà présentes — jamais retirées
	ici, pour ne pas effacer une négociation déjà engagée sur une clause reprise plus tôt."""
	d = json.loads(data) if isinstance(data, str) else (data or {})
	name = (d.get("name") or "").strip()
	if not name:
		frappe.throw(_("Le contrat est obligatoire."))
	if not frappe.db.exists("Contract", name):
		frappe.throw(_("Contrat introuvable."))

	ctr = frappe.get_doc("Contract", name)
	_assert_completion(ctr)

	for champ in ("date_signature", "date_prise_effet", "date_expiration"):
		if d.get(champ):
			ctr.set(champ, d[champ])
	if d.get("montant_engage") not in (None, ""):
		ctr.montant_engage = flt(d["montant_engage"])

	if isinstance(d.get("signataires"), list):
		ctr.set("signataires", [])
		for s in d["signataires"]:
			nom = (s.get("nom") or "").strip()
			if not nom:
				continue
			ctr.append("signataires", {
				"nom": nom,
				"fonction": (s.get("fonction") or "").strip(),
				"partie": s.get("partie") if s.get("partie") in ("Notre entreprise", "Cocontractant") else "Cocontractant",
				"date_signature": s.get("date_signature") or None,
			})

	deja = {row.clause for row in (ctr.get("clauses") or [])}
	for code in (d.get("clauses") or []):
		if not code or code in deja or not frappe.db.exists("Contract Clause", code):
			continue
		ctr.append("clauses", {
			"clause": code,
			"version_clause": frappe.db.get_value("Contract Clause", code, "version"),
			"origine": "Manuelle",
			"obligatoire": 1,
			"statut_negociation": "Ouverte",
		})
		deja.add(code)

	ctr.save()
	return {"name": ctr.name}


# ------------------------------------------------------------------
# Obligations — création depuis le portail (Phase 9b)
# ------------------------------------------------------------------
# Le suivi (statut_obligation, plus haut) existait déjà ; la création, elle, n'avait aucun point
# d'entrée hors Desk — un contrat activé sans obligation créée depuis le site restait un contrat
# dont personne ne peut surveiller l'exécution depuis le portail.

# Non préfixées (contrairement aux autres constantes de ce module) : reprises telles quelles par
# www/contrat.py pour peupler les listes déroulantes du formulaire — une seule source de vérité
# pour les options admises côté validation et pour celles proposées côté portail.
PARTIES_OBLIGATION = ["Notre entreprise", "Cocontractant"]
FREQUENCES_OBLIGATION = ["Ponctuelle", "Mensuelle", "Trimestrielle", "Semestrielle", "Annuelle"]
CRITICITES_OBLIGATION = ["Faible", "Modérée", "Élevée", "Critique"]


def peut_ajouter_obligation(user=None):
	"""Vrai si `user` peut créer une obligation depuis le portail. Aligné sur le DocPerm `create`
	de Contract Obligation : Contract Manager seul — Juriste Senior et Manager Juridique n'ont que
	lecture/écriture sur des obligations déjà créées."""
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(_ROLES_CONTRACT_MANAGER))


@frappe.whitelist()
def ajouter_obligation(data):
	"""Crée une Contract Obligation. `data` : {contrat, libelle, clause_source?, partie?,
	responsable?, date_execution?, frequence?, criticite?, preuves_attendues?,
	consequences_non_respect?}. Retourne {name}."""
	if not peut_ajouter_obligation():
		frappe.throw(_("Vous n'êtes pas autorisé à ajouter une obligation."), frappe.PermissionError)

	d = json.loads(data) if isinstance(data, str) else (data or {})
	contrat = (d.get("contrat") or "").strip()
	libelle = (d.get("libelle") or "").strip()
	if not contrat or not libelle:
		frappe.throw(_("Le contrat et le libellé de l'obligation sont obligatoires."))
	if not frappe.db.exists("Contract", contrat):
		frappe.throw(_("Contrat introuvable."))

	partie = d.get("partie") or "Notre entreprise"
	frequence = d.get("frequence") or "Ponctuelle"
	criticite = d.get("criticite") or "Faible"
	if partie not in PARTIES_OBLIGATION or frequence not in FREQUENCES_OBLIGATION \
			or criticite not in CRITICITES_OBLIGATION:
		frappe.throw(_("Valeur non autorisée pour la partie, la fréquence ou la criticité."))

	clause_source = d.get("clause_source") or None
	if clause_source and not frappe.db.exists("Contract Clause", clause_source):
		frappe.throw(_("Clause source introuvable."))
	responsable = d.get("responsable") or None
	if responsable and not frappe.db.exists("User", responsable):
		frappe.throw(_("Responsable introuvable."))

	obl = frappe.get_doc({
		"doctype": "Contract Obligation",
		"contrat": contrat,
		"libelle": libelle,
		"clause_source": clause_source,
		"partie": partie,
		"responsable": responsable,
		"date_execution": d.get("date_execution") or None,
		"frequence": frequence,
		"criticite": criticite,
		"preuves_attendues": (d.get("preuves_attendues") or "").strip(),
		"consequences_non_respect": (d.get("consequences_non_respect") or "").strip(),
		"statut": "À faire",
	}).insert()
	return {"name": obl.name}


# ------------------------------------------------------------------
# Activation et suite du cycle de vie du contrat (Phase 9b)
# ------------------------------------------------------------------


@frappe.whitelist()
def avancer_contrat(data):
	"""Applique une transition du Contract Lifecycle Workflow. `data` : {name, action}. Retourne
	{name, statut, transitions} — même contrat que avancer_demande, pour le Contract plutôt que la
	Contract Request. Aucune règle n'est réimplémentée : apply_workflow rejoue get_transitions()
	côté serveur et refuse toute action non ouverte au rôle de l'appelant dans l'état courant."""
	from frappe.model.workflow import apply_workflow

	d = json.loads(data) if isinstance(data, str) else (data or {})
	name = (d.get("name") or "").strip()
	action = (d.get("action") or "").strip()
	if not name or not action:
		frappe.throw(_("Le contrat et l'action sont obligatoires."))
	if not frappe.db.exists("Contract", name):
		frappe.throw(_("Contrat introuvable."))

	apply_workflow({"doctype": "Contract", "name": name}, action)

	ctr = frappe.get_doc("Contract", name)
	return {
		"name": ctr.name,
		"statut": ctr.statut,
		"transitions": transitions_disponibles(ctr),
	}


# ------------------------------------------------------------------
# Circuit de validation depuis le portail
# ------------------------------------------------------------------
# Le circuit était généré, notifié et affiché sur le site, mais la décision ne se rendait qu'au Desk
# (le courriel de notification pointe vers /app/contract-approval/…). Une demande « En validation »
# ne pouvait donc pas avancer sans quitter le portail. Ce point d'entrée referme la boucle.


def mes_etapes_a_valider(user=None):
	"""Étapes de circuit actuellement « En cours » dont l'utilisateur est le décideur légitime.

	La règle d'habilitation est celle du contrôleur ContractApproval : porteur du rôle de l'étape,
	ou valideur nommément désigné. Elle n'est pas réécrite ici, seulement transposée en filtre SQL
	pour bâtir une liste — la décision, elle, reste contrôlée dans le validate() du document."""
	user = user or frappe.session.user
	roles = list(frappe.get_roles(user))
	return frappe.get_all(
		"Contract Approval",
		filters={"statut": "En cours"},
		or_filters=[["role", "in", roles], ["valideur", "=", user]],
		fields=["name", "contract_request", "ordre", "etape", "role", "valideur", "statut"],
		order_by="modified asc", ignore_permissions=True,
	)


def peut_decider(approval, user=None):
	"""Vrai si `user` peut rendre la décision de l'étape `approval` (dict ou Document)."""
	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	statut = approval.get("statut")
	if statut != "En cours" and "System Manager" not in roles:
		return False
	return bool(
		"System Manager" in roles
		or approval.get("role") in roles
		or (approval.get("valideur") and approval.get("valideur") == user)
	)


@frappe.whitelist()
def rendre_decision(data):
	"""Rend une décision sur une étape de circuit. `data` : {name, avis, argumentaire}.

	Retourne {name, statut, contract_request, circuit_complet}.

	Aucune règle n'est dupliquée : l'habilitation (porteur du rôle / valideur désigné), l'exigence
	d'argumentaire pour les réserves et les refus, l'horodatage, la signature nominative et
	l'avancement du circuit vivent tous dans ContractApproval.validate()/on_update(). On sauvegarde
	SANS ignore_permissions : les DocPerm de Contract Approval couvrent déjà les rôles valideurs."""
	from contract_te.contract_te import approval_circuit

	d = json.loads(data) if isinstance(data, str) else (data or {})
	name = (d.get("name") or "").strip()
	avis = (d.get("avis") or "").strip()
	if not name or not avis:
		frappe.throw(_("L'étape et l'avis sont obligatoires."))
	if avis not in ("Valider", "Valider sous réserves", "Refuser"):
		frappe.throw(_("Avis inconnu."))
	if not frappe.db.exists("Contract Approval", name):
		frappe.throw(_("Étape de validation introuvable."))

	appr = frappe.get_doc("Contract Approval", name)
	appr.avis = avis
	appr.argumentaire = (d.get("argumentaire") or "").strip() or None
	appr.save()

	return {
		"name": appr.name,
		"statut": appr.statut,
		"contract_request": appr.contract_request,
		"circuit_complet": approval_circuit.circuit_is_complete(appr.contract_request),
	}


# ------------------------------------------------------------------
# Exécution du contrat signé : obligations, échéances, incidents
# ------------------------------------------------------------------
def peut_suivre_execution(user=None):
	"""Vrai si `user` peut agir sur le suivi d'exécution (clore une obligation, traiter une
	échéance). Exposé pour que les pages www n'aient pas à connaître la liste de rôles."""
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(_ROLES_EXECUTION))


def peut_declarer_incident(user=None):
	"""Vrai si `user` peut déclarer un incident — mêmes rôles que la création d'une demande."""
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(_ROLES_CREATION))


def _assert_execution():
	if not peut_suivre_execution():
		frappe.throw(_("Vous n'êtes pas autorisé à agir sur le suivi d'exécution des contrats."),
					 frappe.PermissionError)


def _changer_statut(doctype, name, statut, autorises, libelle):
	"""Change le statut d'un document de suivi, en n'ouvrant que les transitions utiles au portail."""
	_assert_execution()
	if statut not in autorises:
		frappe.throw(_("Statut « {0} » non autorisé depuis le portail.").format(statut))
	if not frappe.db.exists(doctype, name):
		frappe.throw(_("{0} introuvable.").format(libelle))

	doc = frappe.get_doc(doctype, name)
	doc.statut = statut
	# Les moteurs d'échéances et de récurrence sont branchés sur on_update (cf. deadline_engine) :
	# une sauvegarde complète est donc nécessaire, un db.set_value les court-circuiterait.
	doc.save()
	return {"name": doc.name, "statut": doc.statut}


@frappe.whitelist()
def statut_obligation(data):
	"""`data` : {name, statut}. Statuts ouverts au portail : En cours / Exécutée / Non exécutée."""
	d = json.loads(data) if isinstance(data, str) else (data or {})
	return _changer_statut("Contract Obligation", (d.get("name") or "").strip(),
						   (d.get("statut") or "").strip(),
						   {"En cours", "Exécutée", "Non exécutée"}, _("Obligation"))


@frappe.whitelist()
def statut_echeance(data):
	"""`data` : {name, statut}. Statuts ouverts au portail : En traitement / Traitée / Annulée."""
	d = json.loads(data) if isinstance(data, str) else (data or {})
	return _changer_statut("Contract Deadline", (d.get("name") or "").strip(),
						   (d.get("statut") or "").strip(),
						   {"En traitement", "Traitée", "Annulée"}, _("Échéance"))


@frappe.whitelist()
def declarer_incident(data):
	"""Déclare un incident d'exécution depuis le portail. `data` : JSON du formulaire.

	Ouvert à tous les rôles CT : le demandeur métier est souvent le premier à constater un
	manquement du cocontractant. Le déclarant est toujours l'utilisateur connecté."""
	_assert_createur()
	d = json.loads(data) if isinstance(data, str) else (data or {})

	objet = (d.get("objet") or "").strip()
	contrat = (d.get("contrat") or "").strip()
	if not objet or not contrat:
		frappe.throw(_("L'objet et le contrat concerné sont obligatoires."))
	if not frappe.db.exists("Contract", contrat):
		frappe.throw(_("Contrat introuvable."))

	type_incident = (d.get("type_incident") or "").strip()
	if type_incident and not frappe.db.exists("Contract Incident Type", type_incident):
		frappe.throw(_("Type d'incident inconnu."))

	inc = frappe.new_doc("Contract Incident")
	inc.objet = objet
	inc.contrat = contrat
	inc.type_incident = type_incident or None
	inc.gravite = (d.get("gravite") or "").strip() or None
	inc.declarant = frappe.session.user
	inc.date_incident = d.get("date_incident") or frappe.utils.now_datetime()
	inc.impacts = (d.get("impacts") or "").strip() or None
	# Le moteur de risques est branché sur after_insert (cf. hooks.doc_events) : la réévaluation du
	# contrat se déclenche d'elle-même, rien à relancer ici.
	inc.insert(ignore_permissions=True)
	return {"name": inc.name}


# Formes juridiques proposées au portail : reprises du DocType Tiers (jamais recopiées à la main).
def formes_juridiques():
	options = frappe.get_meta("Tiers").get_field("forme_juridique").options or ""
	return [o for o in options.split("\n") if o]


def peut_creer_tiers(user=None):
	"""Le tiers (= le client / cocontractant) n'est créable depuis le portail que par les profils
	habilités à créer une demande — les rôles de pilotage due_diligence restent en lecture."""
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(_ROLES_CREATION))


@frappe.whitelist()
def creer_tiers(data):
	"""Crée un Tiers depuis le formulaire de demande contractuelle. Retourne {name, raison_sociale}.

	Le DocType Tiers est nommé par `field:raison_sociale` : deux tiers ne peuvent pas porter la
	même raison sociale, on renvoie donc une erreur explicite plutôt qu'une DuplicateEntryError."""
	if not peut_creer_tiers():
		frappe.throw(_("Vous n'êtes pas autorisé à créer un tiers."), frappe.PermissionError)

	d = json.loads(data) if isinstance(data, str) else (data or {})
	raison_sociale = (d.get("raison_sociale") or "").strip()
	if not raison_sociale:
		frappe.throw(_("La raison sociale du tiers est obligatoire."))
	if frappe.db.exists("Tiers", raison_sociale):
		frappe.throw(_("Un tiers nommé « {0} » existe déjà : sélectionnez-le dans la liste.").format(
			raison_sociale))

	forme = (d.get("forme_juridique") or "").strip()
	if forme and forme not in formes_juridiques():
		frappe.throw(_("Forme juridique inconnue."))
	pays = (d.get("pays") or "").strip()
	if pays and not frappe.db.exists("Country", pays):
		frappe.throw(_("Pays inconnu."))

	t = frappe.new_doc("Tiers")
	t.raison_sociale = raison_sociale
	t.nom_commercial = (d.get("nom_commercial") or "").strip() or None
	t.forme_juridique = forme or None
	t.secteur = (d.get("secteur") or "").strip() or None
	t.pays = pays or None
	t.rccm = (d.get("rccm") or "").strip() or None
	t.nif = (d.get("nif") or "").strip() or None
	t.insert(ignore_permissions=True)

	return {"name": t.name, "raison_sociale": t.raison_sociale}


@frappe.whitelist()
def importer_tiers_dd(data):
	"""Matérialise en Tiers un client déjà connu des due diligences. Retourne {name, raison_sociale}.

	L'appelant n'envoie que l'e-mail du client : le nom est relu côté serveur (cf.
	integrations.due_diligence.fiche_client_dd), jamais repris du navigateur. Seul le nom est importé
	— les champs tiers_* des DD Request décrivent la contrepartie examinée, pas le client, et les
	recopier fausserait la fiche. Idempotent : si un Tiers porte déjà ce nom, on renvoie l'existant."""
	if not peut_creer_tiers():
		frappe.throw(_("Vous n'êtes pas autorisé à créer un tiers."), frappe.PermissionError)

	d = json.loads(data) if isinstance(data, str) else (data or {})
	fiche = dd.fiche_client_dd(d.get("email"))
	if not fiche:
		frappe.throw(_("Ce client n'est pas identifié dans les due diligences."))

	nom = fiche["nom"]
	if frappe.db.exists("Tiers", nom):
		return {"name": nom, "raison_sociale": nom}

	t = frappe.new_doc("Tiers")
	t.raison_sociale = nom
	t.insert(ignore_permissions=True)

	return {"name": t.name, "raison_sociale": t.raison_sociale}
