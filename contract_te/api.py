"""Endpoints whitelisted du portail contractuel (Phase 7).

Écriture uniquement via ces points d'entrée contrôlés : garde de rôle explicite (les rôles de
pilotage due_diligence en lecture n'y ont pas accès), puis insertion. Le moteur de criticité /
déclenchement DD se joue automatiquement dans le validate() de Contract Request — rien à recopier ici.
"""

import json

import frappe
from frappe import _
from frappe.utils import cint, escape_html, flt, format_datetime

from contract_te.contract_te import (
	clients,
	composition_engine,
	contract_lifecycle_engine,
	document_engine,
	document_import,
	signature_engine,
)
from contract_te.portal_common import CT_ROLES

# Rôles habilités à FAIRE UNE DEMANDE contractuelle. Le besoin naît du métier, et de lui seul : un
# juriste n'exprime pas un besoin qu'il devra ensuite instruire, sous peine d'être à la fois le
# demandeur et l'arbitre de sa propre demande (arbitrage validé en Phase 17). `Administrator` et
# `System Manager` restent là au titre de l'exploitation, pas du métier.
ROLES_DEMANDE = {"CT Demandeur Métier", "Administrator", "System Manager"}

# Rôles habilités à SIGNALER — déclarer un incident d'exécution, matérialiser un tiers. Volontairement
# plus large que ROLES_DEMANDE et distinct d'elle : constater qu'un cocontractant manque à ses
# obligations n'est pas exprimer un besoin de contrat. Restreindre les deux d'un même mouvement
# aurait retiré la déclaration d'incident à ceux qui suivent l'exécution au quotidien.
_ROLES_SIGNALEMENT = set(CT_ROLES + ["Administrator", "System Manager"])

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

# Rôles habilités à prendre une demande en charge — donc à faire naître le contrat (Phase 12).
# Aligné sur la transition « Prendre en charge » du Contract Request Workflow.
_ROLES_PRISE_EN_CHARGE = {"CT Juriste Senior", "Administrator", "System Manager"}

# Rôles habilités à composer le contrat tant qu'il est en cours d'instruction / de rédaction
# (docstatus 0). Depuis la Phase 12 la rédaction est le cœur du travail du juridique : le Contract
# Manager y reste, il reprend la main à la signature et pendant l'exécution.
_ROLES_REDACTION = {"CT Juriste Senior", "CT Manager Juridique", "CT Contract Manager",
					"Administrator", "System Manager"}

# Rôles autorisés à reprendre le contrat AU-DELÀ de la fenêtre de rédaction — pendant la validation,
# à l'attente de signature, après la signature (Phase 17). C'est une dérogation assumée au gel : la
# négociation ne s'arrête pas quand le circuit démarre, et le cocontractant qui fait des remarques
# sur le projet reçu oblige à rouvrir un texte déjà transmis. Ces deux rôles-là seulement, parce que
# ce sont eux qui répondent du contrat une fois qu'il a quitté la rédaction ; le Juriste Senior, lui,
# reste tenu par le gel — sa main s'arrête où commence la validation qu'il a lui-même déclenchée.
# Toute modification ainsi ouverte laisse une trace au dossier (cf. `_tracer_modification_hors_gel`).
ROLES_MODIFICATION_ETENDUE = {"CT Contract Manager", "CT Manager Juridique",
							  "Administrator", "System Manager"}


def peut_creer_demande(user=None):
	"""Vrai si `user` peut faire une demande contractuelle — porteurs de `CT Demandeur Métier`."""
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(ROLES_DEMANDE))


def _assert_demandeur():
	if not peut_creer_demande():
		frappe.throw(_("Seul un demandeur métier peut faire une demande contractuelle."),
					 frappe.PermissionError)


def _assert_signaleur():
	if not set(frappe.get_roles(frappe.session.user)).intersection(_ROLES_SIGNALEMENT):
		frappe.throw(_("Vous n'êtes pas autorisé à effectuer ce signalement."),
					 frappe.PermissionError)


@frappe.whitelist()
def creer_demande(data):
	"""Crée une Contract Request (Brouillon) depuis le portail web. `data` : JSON du formulaire.
	Retourne {name}. Le demandeur est toujours l'utilisateur connecté (jamais usurpable via le payload)."""
	_assert_demandeur()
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
	cr.tiers_nouveau = _tiers_nouveau(cr.tiers, d.get("tiers_nouveau"))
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
# Reprise de la demande après soumission (Phase 17)
# ------------------------------------------------------------------
# La demande n'était jusqu'ici modifiable que par son auteur, et seulement en brouillon. Le terrain
# dit autre chose : le besoin se précise pendant l'instruction, souvent au contact du cocontractant,
# et c'est le juridique qui recueille la correction. Le contract manager et le manager juridique
# peuvent donc reprendre une demande déjà soumise — tout, SAUF la catégorie de contrat.
#
# Pourquoi la catégorie reste hors d'atteinte : elle est le socle du dossier. Elle a déterminé la
# trame appliquée, les clauses obligatoires, les Contract Rule déclenchées et le circuit de
# validation. En changer après coup ne corrigerait pas la demande, cela en ferait une autre sous le
# même numéro, adossée à un contrat rédigé pour la précédente. Ce cas-là est une nouvelle demande.

# Cases à cocher de la demande : reprises en bloc, car une case décochée ne remonte pas du
# formulaire comme une valeur vide mais comme une absence. Le `demandeur` n'est modifiable nulle
# part : il dit QUI a exprimé le besoin, c'est un fait daté, pas une donnée à corriger.
# `tiers_nouveau` n'y figure plus : il ne se saisit pas, il se constate (cf. _tiers_nouveau).
_CHAMPS_CASES_DEMANDE = ("transferts_internationaux",)


# Renvoi de la demande au métier pour complément (correctif 2026-09-23). Le juriste qui instruit
# n'avait le choix qu'entre prendre en charge et rejeter : une demande incomplète n'avait pas de
# troisième issue, et se faisait rejeter faute de mieux. Cet aller-retour existait déjà côté
# contrat (Contract Lifecycle Workflow) ; c'est le même geste, un cran plus tôt — mêmes libellés
# d'état et d'action, pour que le dossier se lise pareil des deux côtés.
ETAT_DEMANDE_INFOS = "Informations complémentaires demandées"
ACTION_DEMANDE_INFOS = "Demander des informations complémentaires"

# Le motif est porté par un commentaire du dossier plutôt que par un champ : il y en a un par
# aller-retour et ils s'empilent, là où un champ n'aurait gardé que le dernier. Le préfixe est ce
# qui permet de les retrouver parmi les autres commentaires (cf. www/demande.py).
PREFIXE_MOTIF_INFOS = "Informations complémentaires demandées — "


def peut_repondre_infos(cr, user=None):
	"""Vrai si `user` est le demandeur de `cr` et que le juridique lui a justement rendu la main.

	C'est la seule brèche ouverte dans le gel de la fiche de besoin après soumission : on ne peut
	pas demander un complément à quelqu'un et lui refuser d'écrire. Elle se referme d'elle-même dès
	que la demande repart au juridique, l'état n'étant plus le bon."""
	user = user or frappe.session.user
	return (cr.get("workflow_state") == ETAT_DEMANDE_INFOS
			and user in (cr.get("demandeur"), cr.get("owner")))


def peut_modifier_demande(user=None, cr=None):
	"""Vrai si `user` peut reprendre une demande déjà déposée — contract manager, manager juridique.

	Avec `cr`, s'y ajoute le demandeur à qui le juridique a réclamé un complément (voir
	peut_repondre_infos). Sans `cr`, la question posée est générale (« cet utilisateur reprend-il
	des demandes ? ») et la réponse reste celle des rôles seuls."""
	if bool(set(frappe.get_roles(user or frappe.session.user)).intersection(ROLES_MODIFICATION_ETENDUE)):
		return True
	return bool(cr is not None and peut_repondre_infos(cr, user))


@frappe.whitelist()
def modifier_demande(data):
	"""Modifie une Contract Request existante. `data` : même forme que `creer_demande`, plus {name}.
	Retourne {name}.

	La catégorie de contrat est refusée : si le payload en porte une autre que celle enregistrée,
	l'appel échoue plutôt que de l'ignorer en silence — mieux vaut dire non que laisser croire oui."""
	d = json.loads(data) if isinstance(data, str) else (data or {})
	name = (d.get("name") or "").strip()
	if not name or not frappe.db.exists("Contract Request", name):
		frappe.throw(_("Demande introuvable."))

	cr = frappe.get_doc("Contract Request", name)

	# Le droit se juge sur la demande, pas seulement sur les rôles : le demandeur à qui on a
	# réclamé un complément peut reprendre la sienne, et elle seule (cf. peut_modifier_demande).
	if not peut_modifier_demande(cr=cr):
		frappe.throw(_("Vous n'êtes pas autorisé à modifier cette demande."), frappe.PermissionError)

	categorie = (d.get("categorie_contrat") or "").strip()
	if categorie and categorie != cr.categorie_contrat:
		frappe.throw(
			_("La catégorie de contrat ne se modifie pas : elle a déterminé la trame, les clauses "
			  "obligatoires et le circuit de validation du dossier. Un besoin d'une autre catégorie "
			  "fait l'objet d'une nouvelle demande."),
			title=_("Catégorie figée"),
		)

	objet = (d.get("objet") or "").strip()
	if not objet:
		frappe.throw(_("L'objet de la demande est obligatoire."))

	criticite_avant = (cr.score_criticite, cr.categorie_criticite)

	cr.objet = objet
	cr.description_besoin = d.get("description_besoin")
	cr.tiers = d.get("tiers") or None
	cr.montant_estime = flt(d.get("montant_estime")) or 0
	cr.devise = d.get("devise") or "XOF"
	cr.duree_mois = cint(d.get("duree_mois")) or 0
	cr.date_debut_souhaitee = d.get("date_debut_souhaitee") or None
	cr.date_fin_souhaitee = d.get("date_fin_souhaitee") or None
	cr.niveau_urgence = d.get("niveau_urgence") or None
	cr.criticite_metier = d.get("criticite_metier") or None
	cr.impact_operationnel = d.get("impact_operationnel") or None
	cr.pays_hebergement = d.get("pays_hebergement") or None
	for champ in _CHAMPS_CASES_DEMANDE:
		cr.set(champ, 1 if d.get(champ) else 0)
	# La reprise peut changer le tiers : la réponse change avec lui.
	cr.tiers_nouveau = _tiers_nouveau(cr.tiers, d.get("tiers_nouveau"), sauf_demande=cr.name)

	# Les deux tables de qualification sont remplacées : l'écran en donne la vue complète, une
	# absence y vaut retrait. Le verrou de qualification (contrôleur) reste seul juge du résultat.
	if isinstance(d.get("categories_donnees"), list):
		cr.set("categories_donnees", [])
		for c in d["categories_donnees"]:
			if frappe.db.exists("Contract Data Category", c):
				cr.append("categories_donnees", {"categorie": c})
	if isinstance(d.get("reglementations"), list):
		cr.set("reglementations", [])
		for r in d["reglementations"]:
			if frappe.db.exists("Contract Regulation", r):
				cr.append("reglementations", {"reglementation": r})

	cr.save(ignore_permissions=True)
	_repercuter_criticite_sur_contrat(cr, criticite_avant)
	return {"name": cr.name}


def _repercuter_criticite_sur_contrat(cr, criticite_avant):
	"""Reporte sur le contrat la criticité recalculée — ou, s'il est trop tard, le signale.

	Le contrat reçoit la criticité de sa demande à sa naissance et ne la réinterroge plus (cf.
	contract_lifecycle_engine._CHAMPS_REPORTES). Tant qu'il est en rédaction, la corriger est sans
	conséquence : rien ne s'y est encore adossé. Une fois le circuit de validation lancé, non — le
	circuit a été construit sur la criticité d'alors, et le recalculer sous les pieds des validateurs
	changerait les règles en cours de partie. On laisse alors une trace au dossier, et un humain
	décide."""
	if (cr.score_criticite, cr.categorie_criticite) == criticite_avant:
		return

	nom = frappe.db.get_value("Contract", {"contract_request": cr.name}, "name")
	if not nom:
		return

	ctr = frappe.get_doc("Contract", nom)
	if ctr.statut in _STATUTS_REDACTION:
		ctr.db_set({
			"score_criticite": cr.score_criticite,
			"categorie_criticite": cr.categorie_criticite,
			"detail_criticite": cr.detail_criticite,
		}, update_modified=False)
		return

	frappe.get_doc({
		"doctype": "Comment",
		"comment_type": "Info",
		"reference_doctype": "Contract",
		"reference_name": ctr.name,
		"content": _("La demande {0} a été modifiée : sa criticité passe de « {1} » à « {2} ». "
					 "Le contrat conserve la criticité sur laquelle son circuit de validation a été "
					 "construit.").format(cr.name, criticite_avant[1] or "—",
										  cr.categorie_criticite or "—"),
	}).insert(ignore_permissions=True)


# ------------------------------------------------------------------
# Avancement du workflow depuis le portail
# ------------------------------------------------------------------
# Le portail n'a longtemps servi qu'à *déposer* une demande, l'avancement se faisant au Desk. Ces
# deux fonctions rendent le cycle complet utilisable depuis le site, sans dupliquer une seule règle :
# tout passe par frappe.model.workflow, seule source de vérité des transitions autorisées.


def transitions_disponibles(cr):
	"""Transitions réellement ouvertes à l'utilisateur courant sur `cr` — indifféremment une Contract
	Request (Contract Request Workflow) ou un Contract (Contract Lifecycle Workflow).

	Délègue à frappe.model.workflow.get_transitions, qui filtre sur l'état courant, sur le rôle
	(Workflow Transition.allowed) et sur la condition éventuelle. Renvoie [] si le workflow est
	inactif ou l'état non positionné, plutôt que de faire échouer l'affichage de la page.

	Dédoublonnage par (action, état cible) : certaines transitions existent en plusieurs lignes, une
	par rôle autorisé (« Soumettre au juridique » l'est pour le demandeur métier et pour
	l'administration). Un utilisateur portant deux de ces rôles verrait sinon deux fois le même
	bouton."""
	from frappe.model.workflow import get_transitions

	try:
		transitions = get_transitions(cr)
	except Exception:
		return []

	vues = set()
	resultat = []
	for t in transitions:
		cle = (t.action, t.next_state)
		if cle in vues:
			continue
		vues.add(cle)
		resultat.append({
			"action": t.action,
			"next_state": t.next_state,
			# Une transition de rejet ne doit pas s'offrir avec la même emphase qu'une progression.
			# « Rejetée » côté demande, « Rejeté » côté contrat — cette fonction sert les deux workflows.
			"danger": t.next_state in ("Rejetée", "Rejeté"),
		})
	return resultat


@frappe.whitelist()
def avancer_demande(data):
	"""Applique une transition de workflow à une Contract Request. `data` : {name, action}.

	Retourne {name, workflow_state, transitions} — l'état obtenu et les actions suivantes, pour que
	le portail se remette à jour sans rechargement complet.

	Aucune règle n'est réimplémentée ici : apply_workflow rejoue get_transitions() côté serveur et
	refuse toute action qui ne serait pas ouverte au rôle de l'appelant dans l'état courant. Aucun
	ignore_permissions : contrairement à la création, l'avancement doit respecter les DocPerm
	(notamment le `if_owner` du Demandeur métier).

	Les verrous métier — Due Diligence non clôturée, circuit de validation incomplet — ont suivi le
	cycle sur le contrat (cf. avancer_contrat). Le seul contrôle propre à cette fonction est le
	motif du renvoi pour complément : renvoyer une demande sans dire ce qui manque n'est pas une
	instruction, c'est un aller-retour de plus."""
	from frappe.model.workflow import apply_workflow

	d = json.loads(data) if isinstance(data, str) else (data or {})
	name = (d.get("name") or "").strip()
	action = (d.get("action") or "").strip()
	motif = (d.get("motif") or "").strip()
	if not name or not action:
		frappe.throw(_("La demande et l'action sont obligatoires."))
	if not frappe.db.exists("Contract Request", name):
		frappe.throw(_("Demande introuvable."))
	if action == ACTION_DEMANDE_INFOS and not motif:
		frappe.throw(_("Précisez les informations que le demandeur doit compléter."))

	apply_workflow({"doctype": "Contract Request", "name": name}, action)

	# Après la transition, jamais avant : un motif consigné sur un renvoi qui aurait été refusé
	# laisserait au dossier la trace d'une demande qui n'a pas eu lieu.
	if action == ACTION_DEMANDE_INFOS:
		_consigner_motif_infos(name, motif)

	cr = frappe.get_doc("Contract Request", name)
	return {
		"name": cr.name,
		"workflow_state": cr.workflow_state,
		"transitions": transitions_disponibles(cr),
		# La prise en charge fait naître le contrat : le portail y emmène directement le juriste,
		# c'est désormais là que le dossier se travaille.
		"contrat": contract_lifecycle_engine.contrat_lie(cr.name),
	}


def _consigner_motif_infos(name, motif):
	"""Écrit le motif du renvoi au dossier, sous forme de commentaire préfixé.

	`escape_html` parce que le contenu d'un Comment est rendu tel quel : le texte saisi par le
	juriste est une donnée, pas du balisage."""
	frappe.get_doc({
		"doctype": "Comment",
		"comment_type": "Comment",
		"reference_doctype": "Contract Request",
		"reference_name": name,
		"content": PREFIXE_MOTIF_INFOS + escape_html(motif),
	}).insert(ignore_permissions=True)


def dernier_motif_infos(name):
	"""Dernier motif de renvoi consigné sur la demande, ou None. Retourne {motif, auteur, date}.

	La date est mise en forme ici : le template n'a pas à connaître le fuseau ni le format."""
	lignes = frappe.get_all(
		"Comment",
		filters={"reference_doctype": "Contract Request", "reference_name": name,
				 "content": ["like", PREFIXE_MOTIF_INFOS + "%"]},
		fields=["content", "owner", "creation"], order_by="creation desc", limit=1,
		ignore_permissions=True,
	)
	if not lignes:
		return None
	return {
		"motif": lignes[0].content[len(PREFIXE_MOTIF_INFOS):],
		"auteur": frappe.db.get_value("User", lignes[0].owner, "full_name") or lignes[0].owner,
		"date": format_datetime(lignes[0].creation, "dd/MM/yyyy HH:mm"),
	}


# ------------------------------------------------------------------
# Bascule vers le contrat depuis le portail (Phase 9, re-câblée Phase 12)
# ------------------------------------------------------------------
# Le contrat naît automatiquement à l'entrée de la demande en « Prise en charge » (cf.
# ContractRequest._maybe_generer_contrat). Ce point d'entrée ne sert plus qu'au rattrapage : une
# demande déjà prise en charge dont le contrat n'aurait pas été créé.


def peut_generer_contrat(user=None):
	"""Vrai si `user` peut générer un Contract depuis le portail. Exposé pour que demande.py n'ait
	pas à connaître la liste de rôles.

	Aligné sur la transition « Prendre en charge » (fixtures/workflow.json), qui est ce qui crée
	normalement le contrat : c'est le juridique qui prend un dossier en charge, pas le Contract
	Manager, dont le rôle commence à la signature."""
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(_ROLES_PRISE_EN_CHARGE))


@frappe.whitelist()
def generer_contrat(data):
	"""Génère (ou retourne, idempotent) le Contract d'une demande prise en charge. `data` :
	{name}. Retourne {name} du contrat.

	Aucune règle n'est dupliquée : l'état requis (« Prise en charge ») et l'idempotence sont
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
# Prise en charge : composer le contrat depuis la bibliothèque (Phase 13)
# ------------------------------------------------------------------
# La Phase 12 faisait naître le contrat **vide** à la prise en charge, le juriste devant ensuite
# repêcher ses clauses une à une. La prise en charge demande désormais d'abord de quoi le contrat
# est fait : une trame de la bibliothèque, une trame adaptée, ou une composition libre.

_ETAT_DEMANDE_A_PRENDRE = "Soumise au Juridique"
_ACTION_PRISE_EN_CHARGE = "Prendre en charge"


def _lire_selection(d):
	"""Sélection de clauses transmise par l'écran : [{clause, obligatoire}] ou [code].

	Retourne `None` quand l'appel ne dit rien des clauses : avec un modèle, c'est « applique la
	trame telle quelle » (composer s'en charge). Une liste vide, elle, est un choix explicite."""
	selection = d.get("clauses")
	if not isinstance(selection, list):
		return None
	propres = []
	for item in selection:
		if isinstance(item, str):
			propres.append({"clause": item.strip(), "obligatoire": 0})
		elif isinstance(item, dict) and (item.get("clause") or "").strip():
			propres.append({
				"clause": item["clause"].strip(),
				"obligatoire": 1 if item.get("obligatoire") else 0,
			})
	return propres


def _appliquer_composition(ctr, d):
	"""Compose le corps de `ctr`, ajoute les clauses imposées par les règles, et enregistre
	éventuellement la composition comme nouvelle trame de bibliothèque.

	Les clauses imposées passent par le mécanisme existant du contrat
	(`append_clauses_imposees_depuis_regles`) : le moteur de règles reste seul juge de ce qu'il
	impose, cette couche ne rejoue aucune condition."""
	modele = (d.get("modele") or "").strip() or None
	if modele and not frappe.db.exists("Contract Template", modele):
		frappe.throw(_("Modèle de contrat introuvable."))

	selection = _lire_selection(d)
	resultat = composition_engine.composer(ctr, selection, modele=modele)

	# Ce que les Contract Rule imposent s'ajoute à ce que le juriste a retenu — l'écran de
	# préparation l'annonce, le contrat l'enregistre.
	resultat["imposees"] = ctr.append_clauses_imposees_depuis_regles()

	nouveau = d.get("nouveau_modele") or {}
	if nouveau.get("nom"):
		# La trame enregistre la composition **telle qu'elle est au contrat** — clauses imposées
		# par les règles comprises, dans l'ordre retenu — et non le seul souhait de l'écran.
		composee = [{"clause": r.clause, "obligatoire": r.obligatoire} for r in (ctr.get("clauses") or [])]
		trame = composition_engine.enregistrer_comme_trame(
			nouveau.get("nom"), ctr.categorie_contrat, composee, nouveau.get("description"))
		frappe.db.set_value("Contract", ctr.name, "modele_source", trame.name)
		resultat["nouveau_modele"] = trame.name

	resultat["contrat"] = ctr.name
	return resultat


@frappe.whitelist()
def prendre_en_charge(data):
	"""Prend une demande en charge ET compose le contrat qui en naît. `data` :
	{demande, modele?, clauses?: [{clause, obligatoire}], nouveau_modele?: {nom, description}}.

	Retourne {contrat, ajoutees, retirees, conservees, imposees, nouveau_modele?}.

	L'ordre importe : c'est la transition « Prendre en charge » qui crée le contrat (cf.
	ContractRequest._maybe_generer_contrat) ; la composition s'applique ensuite, dans la même
	transaction. Rien n'est dupliqué — ni la règle de transition (apply_workflow la rejoue), ni
	l'idempotence (contract_lifecycle_engine).

	Rejouable sur une demande **déjà** prise en charge : la transition est alors sautée et le
	contrat existant est recomposé. C'est ce qui permet de rattraper les contrats nés vides avant
	la Phase 13."""
	from frappe.model.workflow import apply_workflow

	if not peut_generer_contrat():
		frappe.throw(_("Vous n'êtes pas autorisé à prendre une demande en charge."),
					 frappe.PermissionError)

	d = json.loads(data) if isinstance(data, str) else (data or {})
	name = (d.get("demande") or "").strip()
	if not name:
		frappe.throw(_("La demande est obligatoire."))
	if not frappe.db.exists("Contract Request", name):
		frappe.throw(_("Demande introuvable."))

	demande = frappe.get_doc("Contract Request", name)
	if demande.workflow_state == _ETAT_DEMANDE_A_PRENDRE:
		apply_workflow({"doctype": "Contract Request", "name": name}, _ACTION_PRISE_EN_CHARGE)
	elif demande.workflow_state != contract_lifecycle_engine.ETAT_PRISE_EN_CHARGE:
		frappe.throw(
			_("Seule une demande soumise au juridique peut être prise en charge "
			  "(état actuel : « {0} »).").format(demande.workflow_state or "—"),
			title=_("Demande non soumise"),
		)

	contrat = contract_lifecycle_engine.contrat_lie(name)
	if not contrat:
		# Filet : la transition crée normalement le contrat. S'il manque, on ne laisse pas la
		# demande prise en charge sans dossier à travailler.
		contrat = contract_lifecycle_engine.creer_contrat_depuis_demande(
			frappe.get_doc("Contract Request", name)).name

	return _appliquer_composition(frappe.get_doc("Contract", contrat), d)


@frappe.whitelist()
def composer_contrat(data):
	"""Recompose le corps d'un contrat encore en instruction / rédaction. `data` :
	{contrat, modele?, clauses?, nouveau_modele?}. Retourne le même résultat que prendre_en_charge.

	Même écran, autre porte d'entrée : appliquer une trame à un contrat qui existe déjà, ou revoir
	sa composition tant qu'il n'est pas transmis pour validation. Le contrôle d'état est celui de la
	complétion (`_assert_completion`) — un contrat figé pour validation ne se recompose pas."""
	d = json.loads(data) if isinstance(data, str) else (data or {})
	name = (d.get("contrat") or "").strip()
	if not name:
		frappe.throw(_("Le contrat est obligatoire."))
	if not frappe.db.exists("Contract", name):
		frappe.throw(_("Contrat introuvable."))

	ctr = frappe.get_doc("Contract", name)
	hors_gel = _assert_completion(ctr)
	res = _appliquer_composition(ctr, d)
	if hors_gel:
		_tracer_modification_hors_gel(ctr)
	return res


# ------------------------------------------------------------------
# Complétion du contrat — dates, montant, signataires, clauses (Phase 9b)
# ------------------------------------------------------------------
# Le contrat naît volontairement incomplet (cf. contract_lifecycle_engine : ni clauses ni
# signataires ne sont repris de la demande, ils se composent pendant l'instruction). Cet écran
# referme cette étape. Depuis la Phase 12 elle couvre les quatre états d'avant-validation, et non
# plus le seul « En préparation » : le contrat se compose de sa prise en charge jusqu'à sa
# transmission pour validation. Au-delà, il est figé — c'est le sens même du circuit de validation,
# qui ne validerait rien si le texte pouvait encore bouger derrière lui.

_STATUTS_REDACTION = ("En instruction", "Informations complémentaires demandées",
					  "En rédaction")

# Statuts où le contrat est SORTI de la vie contractuelle : il n'y a plus rien à négocier, seulement
# une archive à conserver intacte. Personne n'y touche, pas même les rôles de modification étendue —
# rouvrir un contrat résilié ou expiré ne modifierait pas un engagement, cela falsifierait une
# archive. Repartir d'un tel contrat, c'est en faire un nouveau, pas réécrire l'ancien.
_STATUTS_CLOS = ("Résilié", "Expiré", "Archivé", "Rejeté")


def peut_completer_contrat(user=None):
	"""Vrai si `user` peut composer un contrat encore en instruction / rédaction depuis le portail."""
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(_ROLES_REDACTION))


def peut_modifier_hors_gel(user=None):
	"""Vrai si `user` peut rouvrir un contrat déjà transmis pour validation, voire signé."""
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(ROLES_MODIFICATION_ETENDUE))


def contrat_modifiable(contract, user=None):
	"""Vrai si `user` peut modifier ce contrat *maintenant*, dans son statut actuel.

	Une seule fonction pour l'écran et pour le serveur : les pages s'en servent pour afficher (ou
	non) les commandes d'édition, `_assert_completion` pour refuser l'appel. Un bouton absent n'est
	jamais une protection ; c'est ici que se décide la protection, et l'écran ne fait que la lire."""
	statut = contract.statut if hasattr(contract, "statut") else (contract or {}).get("statut")
	if statut in _STATUTS_CLOS:
		return False
	if statut in _STATUTS_REDACTION:
		return peut_completer_contrat(user)
	return peut_modifier_hors_gel(user)


def _tracer_modification_hors_gel(contract):
	"""Consigne au dossier qu'un contrat a été rouvert hors de sa fenêtre de rédaction.

	Le gel n'est pas décoratif : ce que la Phase 17 ouvre, elle doit le rendre lisible. Un contrat en
	validation dont le texte bouge sans trace, ce sont des validateurs qui approuvent un document
	qu'ils n'ont pas lu. Le commentaire reste dans le fil du document (Frappe le date et le signe),
	là où le juriste et l'auditeur le chercheront."""
	frappe.get_doc({
		"doctype": "Comment",
		"comment_type": "Info",
		"reference_doctype": "Contract",
		"reference_name": contract.name,
		"content": _("Contrat modifié hors de la fenêtre de rédaction (statut : « {0} »).").format(
			contract.statut),
	}).insert(ignore_permissions=True)


def _assert_completion(contract):
	"""Vérifie que le contrat peut être modifié maintenant. Retourne True si la modification a lieu
	hors du gel — l'appelant doit alors appeler `_tracer_modification_hors_gel` après sa sauvegarde."""
	if not peut_completer_contrat():
		frappe.throw(_("Vous n'êtes pas autorisé à compléter ce contrat."), frappe.PermissionError)
	if contract.statut in _STATUTS_REDACTION:
		return False
	if contract.statut in _STATUTS_CLOS:
		frappe.throw(
			_("Ce contrat est clos (statut : « {0} ») : il ne se modifie plus. "
			  "Repartir de ce texte suppose une nouvelle demande.").format(contract.statut),
			title=_("Contrat clos"),
		)
	if not peut_modifier_hors_gel():
		frappe.throw(
			_("Le contrat ne peut plus être modifié une fois transmis pour validation "
			  "(statut actuel : « {0} »). Seuls le contract manager et le manager juridique "
			  "peuvent encore le reprendre.").format(contract.statut),
			title=_("Contrat figé"),
		)
	return True


@frappe.whitelist()
def completer_contrat(data):
	"""Complète un contrat encore en instruction / rédaction. `data` : {name, date_signature?, date_prise_effet?,
	date_expiration?, montant_engage?, signataires?: [{nom, fonction, partie, date_signature}],
	clauses?: [code de Contract Clause]}. Retourne {name}.

	Les signataires transmis remplacent la table existante, et les clauses aussi : l'écran donne
	la vue complète du contrat à chaque sauvegarde, une clause décochée en sort. La liste passe par
	`composition_engine.composer`, seule à savoir ce qu'une recomposition doit préserver — le texte
	figé et la négociation d'une clause conservée, et les clauses « Négociée » que la sélection
	abandonne, qui restent au contrat plutôt que d'effacer un travail. L'ordre des articles est
	celui du contrat pour ce qui reste, les nouveautés venant à la suite. Sans clé `clauses`, le
	corps n'est pas touché."""
	d = json.loads(data) if isinstance(data, str) else (data or {})
	name = (d.get("name") or "").strip()
	if not name:
		frappe.throw(_("Le contrat est obligatoire."))
	if not frappe.db.exists("Contract", name):
		frappe.throw(_("Contrat introuvable."))

	ctr = frappe.get_doc("Contract", name)
	hors_gel = _assert_completion(ctr)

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

	if isinstance(d.get("clauses"), list):
		voulues = [c.strip() for c in d["clauses"] if isinstance(c, str) and c.strip()]
		existantes = [row.clause for row in (ctr.get("clauses") or [])]
		ordre = [c for c in existantes if c in set(voulues)] + [c for c in voulues if c not in set(existantes)]
		# Une clause ajoutée à la main est tenue pour obligatoire (comportement d'origine de cet
		# écran) ; une clause conservée garde ce qu'elle avait — composer ne l'écrase pas à 0.
		selection = [{"clause": c, "obligatoire": 0 if c in set(existantes) else 1} for c in ordre]
		composition_engine.composer(ctr, selection, save=False)

	ctr.save()
	if hors_gel:
		_tracer_modification_hors_gel(ctr)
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
	côté serveur et refuse toute action non ouverte au rôle de l'appelant dans l'état courant, et les
	verrous métier de contract_te (Due Diligence non clôturée, circuit de validation incomplet)
	s'appliquent d'eux-mêmes, puisqu'ils vivent dans le cycle de sauvegarde du Contract."""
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
		fields=["name", "contrat", "contract_request", "ordre", "etape", "role", "valideur", "statut"],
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

	Retourne {name, statut, contrat, circuit_complet}.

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
		"contrat": appr.contrat,
		"circuit_complet": approval_circuit.circuit_is_complete(appr.contrat),
	}


# ------------------------------------------------------------------
# Exécution du contrat signé : obligations, échéances, incidents
# ------------------------------------------------------------------
def peut_suivre_execution(user=None):
	"""Vrai si `user` peut agir sur le suivi d'exécution (clore une obligation, traiter une
	échéance). Exposé pour que les pages www n'aient pas à connaître la liste de rôles."""
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(_ROLES_EXECUTION))


def peut_declarer_incident(user=None):
	"""Vrai si `user` peut déclarer un incident — tous les rôles CT, cf. _ROLES_SIGNALEMENT."""
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(_ROLES_SIGNALEMENT))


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
	_assert_signaleur()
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
	"""Le tiers (= le cocontractant) est créable depuis le portail par tous les rôles CT, et par eux
	seuls — les rôles de pilotage due_diligence restent en lecture.

	Volontairement PLUS large que `ROLES_DEMANDE` : alimenter le référentiel des tiers n'est pas
	exprimer un besoin de contrat. Le juridique retouche la fiche du cocontractant d'un dossier qu'il
	instruit (cf. `modifier_demande`, Phase 17) sans avoir à repasser par un demandeur métier."""
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(_ROLES_SIGNALEMENT))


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
def importer_tiers_client(data):
	"""Matérialise en Tiers un cocontractant déjà connu du portail. Retourne {name, raison_sociale}.

	« Déjà connu » = porteur du rôle CT Client, donc quelqu'un à qui un contrat a déjà été transmis
	à la signature. La liste ne vient plus des due diligences : contract_te doit connaître ses
	cocontractants même installée seule (cf. contract_te.contract_te.clients).

	L'appelant n'envoie que l'e-mail : le nom est relu côté serveur (clients.fiche_client), jamais
	repris du navigateur. Idempotent : si un Tiers porte déjà ce nom, on renvoie l'existant.

	L'adresse est reportée sur la fiche du tiers, et ce n'est pas un confort : c'est elle qui, à la
	transmission, identifie le compte à qui ouvrir l'espace de signature (cf.
	`signature_engine.assurer_compte_client`). L'oublier ferait boucler le portail sur lui-même —
	un cocontractant qu'il connaît par son e-mail se verrait refuser l'accès à son propre contrat
	faute d'e-mail."""
	if not peut_creer_tiers():
		frappe.throw(_("Vous n'êtes pas autorisé à créer un tiers."), frappe.PermissionError)

	d = json.loads(data) if isinstance(data, str) else (data or {})
	fiche = clients.fiche_client(d.get("email"))
	if not fiche:
		frappe.throw(_("Ce cocontractant n'est pas identifié au portail contractuel."))

	nom, email = fiche["nom"], fiche["email"]
	if frappe.db.exists("Tiers", nom):
		# Tiers saisi à la main, ou importé avant que l'adresse ne soit reportée : on complète le
		# creux sans jamais écraser une adresse déjà renseignée — la fiche du tiers reste maîtresse
		# de son contact, le portail ne fait que combler ce qui manque.
		if not frappe.db.get_value("Tiers", nom, "contact_email"):
			frappe.db.set_value("Tiers", nom, "contact_email", email)
		return {"name": nom, "raison_sociale": nom}

	t = frappe.new_doc("Tiers")
	t.raison_sociale = nom
	t.contact_email = email
	t.contact_nom = nom
	t.insert(ignore_permissions=True)

	return {"name": t.name, "raison_sociale": t.raison_sociale}


# ------------------------------------------------------------------
# « Tiers nouveau » : un constat, pas une déclaration
# ------------------------------------------------------------------
# La case « Tiers nouveau (jamais contractualisé) » était cochée à la main par le demandeur. Elle
# pèse pourtant sur le risque du dossier (cf. risk_engine : « Tiers nouveau (pas d'historique) »), et
# c'est une question à laquelle la base répond mieux qu'un humain : soit ce tiers a déjà un contrat
# chez nous, soit il n'en a pas. On la calcule donc, côté serveur, et le formulaire ne fait plus que
# montrer le résultat — d'où le fait que la case n'apparaisse qu'une fois un tiers choisi.
#
# Ce qui compte, c'est le **contrat**, pas la demande : une demande en cours d'instruction, ou
# rejetée, ne fait pas de quelqu'un un partenaire connu. Tant qu'aucun contrat n'a été établi avec
# lui, il reste un tiers nouveau.


def historique_tiers(tiers, sauf_demande=None):
	"""{tiers, contrats, nouveau} — état contractuel d'un tiers.

	`sauf_demande` écarte le contrat né de cette demande-là. Sans lui, reprendre une demande déjà
	prise en charge retournerait « tiers connu » à cause du contrat que cette demande vient
	elle-même de produire : la demande se rendrait ancienne toute seule.

	Le filtrage se fait en Python et non en SQL parce qu'un `contract_request != X` écarterait aussi
	les contrats sans demande d'origine (NULL n'est jamais différent de quoi que ce soit en SQL) —
	or ceux-là comptent, ils prouvent une relation contractuelle antérieure."""
	if not tiers or not frappe.db.exists("Tiers", tiers):
		return {"tiers": tiers or None, "contrats": 0, "nouveau": True}

	contrats = frappe.get_all("Contract", filters={"tiers": tiers},
							  fields=["name", "contract_request"], ignore_permissions=True)
	n = sum(1 for c in contrats if not sauf_demande or c.contract_request != sauf_demande)
	return {"tiers": tiers, "contrats": n, "nouveau": not n}


def _tiers_nouveau(tiers, declare, sauf_demande=None):
	"""Valeur à enregistrer pour `tiers_nouveau` : constatée dès qu'un tiers est désigné.

	Sans tiers désigné, il n'y a rien à constater — on retient alors ce que le formulaire déclare,
	comme avant. C'est le seul cas où la case reste une saisie, et c'est aussi le seul où elle reste
	invisible à l'écran : un demandeur qui n'a pas nommé son cocontractant ne se la voit pas
	proposer, la valeur vaut donc 0 en pratique."""
	if not tiers:
		return 1 if declare else 0
	return 1 if historique_tiers(tiers, sauf_demande)["nouveau"] else 0


@frappe.whitelist()
def statut_tiers(data):
	"""{tiers, contrats, nouveau} pour le formulaire de demande. `data` : {tiers, demande?}.

	Réservé à qui peut déposer ou reprendre une demande : le nombre de contrats passés d'un tiers
	est une information de portefeuille, elle n'a pas à être interrogeable par n'importe quel compte
	connecté au site."""
	if not (peut_creer_demande() or peut_modifier_demande()):
		frappe.throw(_("Vous n'êtes pas autorisé à consulter le référentiel des tiers."),
					 frappe.PermissionError)

	d = json.loads(data) if isinstance(data, str) else (data or {})
	return historique_tiers((d.get("tiers") or "").strip(),
							(d.get("demande") or "").strip() or None)


# ------------------------------------------------------------------
# Signature — document, accès client, retour signé (Phase 15)
# ------------------------------------------------------------------
# L'état « En attente de signature » existait sans rien produire : ni document, ni destinataire, ni
# retour. Le PDF est désormais figé à la transmission (cf. Contract._maybe_ouvrir_signature) et ces
# points d'entrée servent ce qui vient après — reprendre la main quand l'automatisme a échoué, et
# recevoir l'exemplaire signé.

# Rôles habilités à agir sur le document contractuel : régénérer le PDF, rouvrir l'accès client.
# Mêmes porteurs que la signature côté interne — le Contract Manager mène la transmission, le
# juridique reste compétent sur le document qu'il a rédigé.
_ROLES_DOCUMENT = {"CT Contract Manager", "CT Juriste Senior", "CT Manager Juridique",
				   "Administrator", "System Manager"}


def peut_agir_sur_document(user=None):
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(_ROLES_DOCUMENT))


def _contrat_pour_document(name):
	if not name:
		frappe.throw(_("Le contrat est obligatoire."))
	if not frappe.db.exists("Contract", name):
		frappe.throw(_("Contrat introuvable."))
	if not peut_agir_sur_document():
		frappe.throw(_("Vous n'êtes pas autorisé à agir sur le document contractuel."),
					 frappe.PermissionError)
	return frappe.get_doc("Contract", name)


@frappe.whitelist()
def regenerer_pdf(data):
	"""Reproduit le PDF du contrat et met son empreinte à jour. `data` : {contrat}.

	Geste explicite et tracé (l'empreinte change) : il sert à reprendre la main quand la génération
	automatique a échoué à la transmission, après correction d'une coquille avant l'envoi, et —
	depuis la Phase 17 — après la reprise du texte consécutive aux remarques du cocontractant. Le
	figeage garde son sens : ce qui a été régénéré ne prétend pas être ce qui avait été envoyé, et
	les remarques faites sur la version précédente se signalent d'elles-mêmes comme telles
	(cf. signature_engine.remarques_du_contrat, champ `obsolete`).

	Côté cocontractant, la nouvelle version prend aussitôt la place de l'ancienne : son espace lit
	`Contract.document_pdf`, que la régénération vient de repointer. Le fichier précédent reste
	attaché au contrat — il a été transmis, l'effacer réécrirait l'histoire du dossier."""
	d = json.loads(data) if isinstance(data, str) else (data or {})
	ctr = _contrat_pour_document((d.get("contrat") or "").strip())
	fichier = document_engine.generer_pdf(ctr, forcer=True)
	return {"contrat": ctr.name, "pdf": fichier,
			"remarques_ouvertes": signature_engine.remarques_ouvertes(ctr)}


# ------------------------------------------------------------------
# Remarques du cocontractant (Phase 17)
# ------------------------------------------------------------------
# Le cocontractant qui reçoit un projet de contrat a le droit de répondre autre chose que « signé ».
# Ces trois points d'entrée ferment la boucle : il envoie ses remarques, l'équipe leur donne suite et
# reprend le texte (cf. `completer_contrat`, rouvert hors gel Phase 17), puis régénère le document —
# la nouvelle version prenant la place de l'ancienne dans son espace.

# Rôles habilités à répondre à une remarque. Ceux-là mêmes qui peuvent reprendre le contrat une fois
# la rédaction close : répondre « prise en compte » sans pouvoir corriger le texte serait une
# promesse en l'air.
_ROLES_REPONSE_REMARQUE = ROLES_MODIFICATION_ETENDUE | {"CT Juriste Senior"}


def _contrat_du_cocontractant(name):
	"""Le contrat `name` s'il est bien dans le périmètre du cocontractant connecté. Sinon, refus.

	Même garde que `deposer_contrat_signe` : la page n'est pas une protection, le point d'entrée
	l'est."""
	if not name or not frappe.db.exists("Contract", name):
		frappe.throw(_("Contrat introuvable."))
	if not signature_engine.est_client() or name not in signature_engine.contrats_du_client():
		frappe.throw(_("Vous n'êtes pas autorisé à commenter ce contrat."), frappe.PermissionError)
	return frappe.get_doc("Contract", name)


@frappe.whitelist()
def deposer_remarque(data):
	"""Enregistre une remarque du cocontractant sur son contrat. `data` : {contrat, remarque}.

	Réservé au cocontractant : c'est SA lecture du projet reçu. Une remarque interne se porte au fil
	du document (commentaire Frappe), elle n'a pas à emprunter le canal de la partie adverse."""
	d = json.loads(data) if isinstance(data, str) else (data or {})
	ctr = _contrat_du_cocontractant((d.get("contrat") or "").strip())
	ligne = signature_engine.deposer_remarque(ctr, d.get("remarque"), partie="Cocontractant")
	return {"contrat": ctr.name, "remarque": ligne}


@frappe.whitelist()
def repondre_remarque(data):
	"""Donne suite à une remarque. `data` : {contrat, idx, statut, reponse?}. Retourne la ligne."""
	if not set(frappe.get_roles(frappe.session.user)).intersection(_ROLES_REPONSE_REMARQUE):
		frappe.throw(_("Vous n'êtes pas autorisé à répondre à une remarque."), frappe.PermissionError)

	d = json.loads(data) if isinstance(data, str) else (data or {})
	name = (d.get("contrat") or "").strip()
	if not name or not frappe.db.exists("Contract", name):
		frappe.throw(_("Contrat introuvable."))

	ctr = frappe.get_doc("Contract", name)
	ligne = signature_engine.repondre_remarque(ctr, d.get("idx"), d.get("statut"), d.get("reponse"))
	return {"contrat": ctr.name, "remarque": ligne}


def peut_repondre_remarque(user=None):
	"""Vrai si `user` peut donner suite à une remarque du cocontractant."""
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(_ROLES_REPONSE_REMARQUE))


@frappe.whitelist()
def ouvrir_acces_client(data):
	"""(Re)ouvre l'espace de signature du cocontractant. `data` : {contrat}.

	Aucun envoi : ce point d'entrée pose l'accès, et le contrat apparaît dans l'espace du client.
	Retourne {client, invitation} — `invitation` n'est renseigné que pour un compte qui ne s'est
	jamais connecté, et le lien est **rendu à l'écran** pour que le Contract Manager le transmette
	par le canal de son choix. Il est régénérable autant de fois qu'il le faut."""
	d = json.loads(data) if isinstance(data, str) else (data or {})
	ctr = _contrat_pour_document((d.get("contrat") or "").strip())
	client, invitation = signature_engine.assurer_compte_client(ctr)
	return {"contrat": ctr.name, "client": client, "invitation": invitation}


@frappe.whitelist()
def deposer_contrat_signe(data):
	"""Reçoit l'exemplaire signé. `data` : {contrat, nom_fichier, contenu} — `contenu` en base64
	(l'en-tête `data:…;base64,` d'un FileReader est toléré).

	Ouvert au cocontractant sur **son** contrat (cf. signature_engine.contrats_du_client) et aux
	rôles internes du document, qui versent parfois eux-mêmes un exemplaire reçu par un autre canal.
	Le contrôle de périmètre est fait ici, pas seulement dans la page : une page n'est pas une
	garde."""
	d = json.loads(data) if isinstance(data, str) else (data or {})
	name = (d.get("contrat") or "").strip()
	if not name or not frappe.db.exists("Contract", name):
		frappe.throw(_("Contrat introuvable."))

	if not peut_agir_sur_document():
		if not signature_engine.est_client() or name not in signature_engine.contrats_du_client():
			frappe.throw(_("Vous n'êtes pas autorisé à déposer un document sur ce contrat."),
						 frappe.PermissionError)

	# Même décodeur que l'import de trame : un seul endroit sait tolérer l'en-tête `data:`.
	contenu = _decoder_fichier(d.get("contenu"))
	if not contenu:
		frappe.throw(_("Aucun fichier n'a été transmis."))

	ctr = frappe.get_doc("Contract", name)
	return signature_engine.deposer_document_signe(ctr, d.get("nom_fichier"), contenu)



@frappe.whitelist()
def deposer_contrat_contresigne(data):
	"""Retourne au cocontractant l'exemplaire signé des deux parties. `data` : {contrat, nom_fichier,
	contenu} — `contenu` en base64, comme au dépôt de l'exemplaire signé.

	Réservé aux rôles internes du document : c'est nous qui contresignons. Le fichier se pose dans
	l'espace du cocontractant (cf. signature_engine.deposer_document_contresigne) — pas d'e-mail,
	comme à la transmission."""
	d = json.loads(data) if isinstance(data, str) else (data or {})
	ctr = _contrat_pour_document((d.get("contrat") or "").strip())
	contenu = _decoder_fichier(d.get("contenu"))
	if not contenu:
		frappe.throw(_("Aucun fichier n'a été transmis."))
	return signature_engine.deposer_document_contresigne(ctr, d.get("nom_fichier"), contenu)

# ======================================================================
# Bibliothèque contractuelle — création depuis le portail
# ======================================================================
# Le corpus était jusqu'ici livré par fixtures et modifiable au seul Desk. C'est un frein réel : le
# juriste qui rédige découvre le manque au moment où il compose, et rien ne sert de l'envoyer dans
# une autre interface pour ajouter une clause de trois lignes. Ces trois points d'entrée ouvrent la
# création depuis la bibliothèque elle-même.
#
# Habilitation : les juristes et le contract manager, personne d'autre. Le demandeur métier exprime
# un besoin, il n'écrit pas le corpus ; les rôles de pilotage due_diligence sont en lecture.
_ROLES_BIBLIOTHEQUE = {"CT Juriste Senior", "CT Manager Juridique", "CT Contract Manager",
					   "Administrator", "System Manager"}


def peut_editer_bibliotheque(user=None):
	"""Vrai si `user` peut enrichir le corpus (clauses, trames, variables) depuis le portail."""
	return bool(set(frappe.get_roles(user or frappe.session.user)).intersection(_ROLES_BIBLIOTHEQUE))


def _assert_bibliothecaire():
	if not peut_editer_bibliotheque():
		frappe.throw(
			_("Seuls les juristes et le contract manager peuvent enrichir la bibliothèque "
			  "contractuelle."),
			frappe.PermissionError,
		)


@frappe.whitelist()
def creer_clause(data):
	"""Crée une Contract Clause depuis la bibliothèque. Retourne {name, code, titre}.

	La clause naît en « Brouillon » et sans validateur : la bibliothèque signale déjà, clause par
	clause, celles qu'aucun juriste n'a visées. Ouvrir la création ne devait pas ouvrir en même
	temps la possibilité de se viser soi-même."""
	_assert_bibliothecaire()

	d = json.loads(data) if isinstance(data, str) else (data or {})
	code = (d.get("code") or "").strip().upper()
	titre = (d.get("titre") or "").strip()
	if not code or not titre:
		frappe.throw(_("Le code et le titre de la clause sont obligatoires."))
	# Contract Clause est nommée par `field:code` : mieux vaut le dire que laisser remonter une
	# DuplicateEntryError.
	if frappe.db.exists("Contract Clause", code):
		frappe.throw(_("Une clause porte déjà le code « {0} ».").format(code))

	clause = frappe.get_doc({
		"doctype": "Contract Clause",
		"code": code,
		"titre": titre,
		"categorie": d.get("categorie") or None,
		"sous_categorie": (d.get("sous_categorie") or "").strip() or None,
		"texte": d.get("texte") or "",
		"description_fonctionnelle": (d.get("description_fonctionnelle") or "").strip() or None,
		"negociabilite": d.get("negociabilite") or None,
		"niveau_risque": d.get("niveau_risque") or None,
		"proprietaire": frappe.session.user,
		"statut": "Brouillon",
		"version": "1.0",
	})
	clause.insert(ignore_permissions=True)
	return {"name": clause.name, "code": clause.code, "titre": clause.titre}


@frappe.whitelist()
def creer_trame(data):
	"""Crée une Contract Template et sa composition. Retourne {name, nom}.

	`clauses` est la liste ordonnée des codes de clause ; l'ordre d'envoi fait l'ordre des articles.
	Les codes sont revérifiés côté serveur : une trame citant une clause inexistante s'afficherait
	en silence amputée.

	`obligations` (facultatif) : [{libelle, partie?, clause_source?, frequence?, criticite?,
	delai_jours?, preuves_attendues?, consequences_non_respect?}] — les obligations d'exécution que
	le modèle impose, créées d'office sur chaque contrat activé depuis lui
	(cf. Contract._maybe_generer_obligations_modele). Une clause source doit faire partie de la
	trame : une obligation ne peut pas s'adosser à un article que le contrat n'aura pas."""
	_assert_bibliothecaire()

	d = json.loads(data) if isinstance(data, str) else (data or {})
	nom = (d.get("nom") or "").strip()
	if not nom:
		frappe.throw(_("Le nom du modèle est obligatoire."))
	if frappe.db.exists("Contract Template", nom):
		frappe.throw(_("Un modèle porte déjà le nom « {0} ».").format(nom))

	codes = [c for c in (d.get("clauses") or []) if c]
	obligatoires = set(d.get("obligatoires") or [])
	trame = frappe.get_doc({
		"doctype": "Contract Template",
		"nom": nom,
		"categorie_contrat": d.get("categorie_contrat") or None,
		"description": (d.get("description") or "").strip() or None,
		"proprietaire": frappe.session.user,
		"juriste_referent": frappe.session.user,
		"statut": "Brouillon",
		"version": "1.0",
	})
	for i, code in enumerate(codes, start=1):
		if not frappe.db.exists("Contract Clause", code):
			frappe.throw(_("La clause « {0} » n'existe pas.").format(code))
		trame.append("clauses", {
			"clause": code,
			"ordre": i * 10,
			"obligatoire": 1 if code in obligatoires else 0,
		})
	for o in _obligations_trame(d.get("obligations"), set(codes)):
		trame.append("obligations", o)
	trame.insert(ignore_permissions=True)
	return {"name": trame.name, "nom": trame.nom}


def _obligations_trame(brutes, codes_trame):
	"""Valide les obligations d'un modèle telles qu'envoyées par le portail. Mêmes listes de valeurs
	admises que `ajouter_obligation`, pour qu'une obligation née d'un modèle ne diffère en rien
	d'une obligation saisie contrat par contrat."""
	lignes = []
	for o in brutes or []:
		if not isinstance(o, dict):
			continue
		libelle = (o.get("libelle") or "").strip()
		if not libelle:
			frappe.throw(_("Chaque obligation du modèle doit avoir un libellé."))
		partie = o.get("partie") or "Cocontractant"
		frequence = o.get("frequence") or "Ponctuelle"
		criticite = o.get("criticite") or "Faible"
		if partie not in PARTIES_OBLIGATION or frequence not in FREQUENCES_OBLIGATION \
				or criticite not in CRITICITES_OBLIGATION:
			frappe.throw(_("Obligation « {0} » : valeur non autorisée pour la partie, la fréquence "
						   "ou la criticité.").format(libelle))
		clause_source = (o.get("clause_source") or "").strip() or None
		if clause_source and clause_source not in codes_trame:
			frappe.throw(_("Obligation « {0} » : la clause « {1} » ne fait pas partie du modèle.")
						 .format(libelle, clause_source))
		delai = o.get("delai_jours")
		delai = cint(delai) if delai not in (None, "") else 30
		if delai < 0:
			frappe.throw(_("Obligation « {0} » : le délai ne peut pas être négatif.").format(libelle))
		lignes.append({
			"libelle": libelle,
			"partie": partie,
			"clause_source": clause_source,
			"frequence": frequence,
			"criticite": criticite,
			"delai_jours": delai,
			"preuves_attendues": (o.get("preuves_attendues") or "").strip() or None,
			"consequences_non_respect": (o.get("consequences_non_respect") or "").strip() or None,
		})
	return lignes


@frappe.whitelist()
def creer_variable(data):
	"""Crée une Contract Clause Variable. Retourne {name, libelle}.

	Toute la validation métier (nom Jinja valide, champ source réellement présent au modèle, pas de
	collision avec le vocabulaire natif) vit dans le contrôleur du DocType : ce point d'entrée ne
	fait que porter les valeurs, pour que le Desk et le portail appliquent exactement les mêmes
	règles."""
	_assert_bibliothecaire()

	d = json.loads(data) if isinstance(data, str) else (data or {})
	variable = frappe.get_doc({
		"doctype": "Contract Clause Variable",
		"variable": (d.get("variable") or "").strip().lower(),
		"libelle": (d.get("libelle") or "").strip(),
		"source": d.get("source") or "Valeur fixe",
		"champ": (d.get("champ") or "").strip() or None,
		"valeur_fixe": (d.get("valeur_fixe") or "").strip() or None,
		"exemple": (d.get("exemple") or "").strip() or None,
		"actif": 1,
	})
	variable.insert(ignore_permissions=True)
	return {"name": variable.name, "libelle": variable.libelle}


# ======================================================================
# Modèle créé depuis un document existant (Phase 17)
# ======================================================================
# Composer une trame clause par clause suppose que le corpus existe déjà. Or on part presque
# toujours de l'inverse : le service juridique a ses contrats-types en Word ou en PDF, et c'est
# **eux** qu'il faut faire entrer dans l'outil. Le parcours est en deux temps, et il l'est
# volontairement : `analyser_document_modele` lit et propose sans rien écrire, `importer_modele_
# document` n'écrit que ce que le juriste a relu et validé à l'écran. Aucun raccourci en un seul
# appel n'est offert — une bibliothèque juridique remplie par une machine sans relecture humaine
# n'engage plus personne.

@frappe.whitelist()
def analyser_document_modele(data):
	"""Lit un contrat-type (PDF/.docx) et propose son découpage en articles. N'écrit rien.

	`data` : {nom_fichier, contenu} — `contenu` en base64 (l'en-tête `data:…;base64,` d'un
	FileReader est toléré), même convention que `deposer_contrat_signe`."""
	_assert_bibliothecaire()

	d = json.loads(data) if isinstance(data, str) else (data or {})
	contenu = _decoder_fichier(d.get("contenu"))
	return document_import.analyser(d.get("nom_fichier"), contenu)


@frappe.whitelist()
def importer_modele_document(data):
	"""Crée la trame et ses clauses à partir du découpage relu. Retourne {name, nom, créées, …}.

	`data` : {nom, categorie_contrat, description, articles: [{titre, texte, categorie,
	obligatoire, clause_existante}], nom_fichier?, contenu?}.

	`clause_existante` rattache l'article à une clause déjà au corpus au lieu d'en créer une
	jumelle : c'est le seul moyen d'importer un deuxième contrat-type sans dupliquer les articles
	qu'il partage avec le premier. Le document source est attaché à la trame quand il est renvoyé —
	sans lui, plus personne ne peut dire d'où venait le texte."""
	_assert_bibliothecaire()

	d = json.loads(data) if isinstance(data, str) else (data or {})
	nom = (d.get("nom") or "").strip()
	if not nom:
		frappe.throw(_("Le nom du modèle est obligatoire."))
	if frappe.db.exists("Contract Template", nom):
		frappe.throw(_("Un modèle porte déjà le nom « {0} ».").format(nom))

	articles = [a for a in (d.get("articles") or []) if (a.get("titre") or "").strip()]
	if not articles:
		frappe.throw(_("Aucun article retenu : le modèle serait vide."))

	racine = document_import.racine_code(nom)
	trame = frappe.get_doc({
		"doctype": "Contract Template",
		"nom": nom,
		"categorie_contrat": d.get("categorie_contrat") or None,
		"description": (d.get("description") or "").strip() or None,
		"proprietaire": frappe.session.user,
		"juriste_referent": frappe.session.user,
		# Importée n'est pas validée : la trame naît en brouillon et sans validateur, comme celles
		# composées à la main (cf. creer_trame). C'est le visa d'un juriste qui la met en service.
		"statut": "Brouillon",
		"version": "1.0",
	})

	creees, reutilisees, codes = [], [], set()
	for rang, article in enumerate(articles, start=1):
		existante = (article.get("clause_existante") or "").strip()
		if existante:
			if not frappe.db.exists("Contract Clause", existante):
				frappe.throw(_("La clause « {0} » n'existe plus.").format(existante))
			code = existante
			reutilisees.append(code)
		else:
			code = document_import.code_libre(racine, rang, codes)
			frappe.get_doc({
				"doctype": "Contract Clause",
				"code": code,
				"titre": (article.get("titre") or "").strip()[:140],
				"categorie": article.get("categorie") or "Générale",
				"texte": article.get("texte") or "",
				"description_fonctionnelle": _("Importée de « {0} ».").format(
					d.get("nom_fichier") or nom),
				"proprietaire": frappe.session.user,
				"statut": "Brouillon",
				"version": "1.0",
			}).insert(ignore_permissions=True)
			creees.append(code)
		codes.add(code)
		trame.append("clauses", {
			"clause": code,
			"ordre": rang * 10,
			"obligatoire": 1 if article.get("obligatoire") else 0,
		})

	trame.insert(ignore_permissions=True)

	source = None
	contenu = _decoder_fichier(d.get("contenu"), obligatoire=False)
	if contenu:
		fichier = frappe.get_doc({
			"doctype": "File",
			"file_name": f"{trame.name} — source — {d.get('nom_fichier') or 'document'}",
			"attached_to_doctype": "Contract Template",
			"attached_to_name": trame.name,
			"content": contenu,
			"is_private": 1,
		}).insert(ignore_permissions=True)
		source = fichier.file_url

	return {
		"name": trame.name, "nom": trame.nom,
		"creees": creees, "reutilisees": reutilisees, "source": source,
	}


def _decoder_fichier(brut, obligatoire=True):
	"""Décode le base64 d'un FileReader (avec ou sans en-tête `data:…;base64,`).

	L'en-tête est retiré jusqu'à la **première virgule**, sans borne de longueur : le type MIME d'un
	.docx (`application/vnd.openxmlformats-officedocument.wordprocessingml.document`) pousse cette
	virgule au-delà du 80e caractère. Une borne courte faisait échouer le décodage de tous les Word
	là où les PDF, au type MIME bref, passaient.
	"""
	import base64
	import binascii

	brut = (brut or "").strip()
	if not brut:
		if obligatoire:
			frappe.throw(_("Aucun fichier n'a été transmis."))
		return None
	if brut[:5] == "data:":
		_tete, virgule, suite = brut.partition(",")
		if not virgule:
			frappe.throw(_("Le fichier n'a pas pu être lu. Réessayez."))
		brut = suite
	# Un FileReader ne produit pas de retour à la ligne, mais un copier-coller ou un client tiers en
	# glisse : `validate=True` les refuserait.
	brut = "".join(brut.split())
	try:
		return base64.b64decode(brut, validate=True)
	except (binascii.Error, ValueError):
		frappe.throw(_("Le fichier n'a pas pu être lu. Réessayez."))
