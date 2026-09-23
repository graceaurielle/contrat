"""Transmission à la signature, espace du cocontractant, retour du contrat signé (Phase 15).

L'état « En attente de signature » existait depuis la Phase 2, mais il ne se passait *rien* à cet
instant : pas de document, pas de destinataire, pas de retour. Le contrat changeait d'étiquette et
l'envoi se faisait hors plateforme. Ce module referme la boucle :

1. **à l'entrée dans l'état** — le PDF est produit et figé (`document_engine`) et un compte
   `CT Client` est ouvert au contact du tiers : le contrat **apparaît aussitôt dans son espace** ;
2. **côté client** — deux pages du portail (`/signature-accueil`, `/signature-contrat?name=`) lui
   montrent ce qu'il a à signer, lui donnent le PDF et reçoivent l'exemplaire signé ;
3. **au retour** — le dépôt notifie le Contract Manager, qui vérifie puis joue « Marquer comme
   signé ».

**Aucun e-mail n'est envoyé au cocontractant** (décision métier) : la transmission n'est pas un
courrier, c'est une mise à disposition. Le contrat se pose dans son espace, il le trouve à sa
prochaine connexion. Seule exception matérielle : un compte qui n'a **jamais** servi n'a pas de mot
de passe — son lien de première connexion est produit ici et **rendu à l'écran du contrat**, à
charge pour le Contract Manager de le transmettre par le canal de son choix. Les notifications
internes (retour du contrat signé) ne sont pas concernées : elles vont à l'équipe, pas au client.

Cloisonnement : l'accès d'un client se donne **contrat par contrat**, par le champ
`Contract.client_utilisateur` renseigné à la transmission. Un contact du tiers ne voit donc pas
d'office tout ce qui a été signé avec son entreprise avant lui — il voit ce qui lui a été transmis.
La règle est écrite une fois ici (`contrats_du_client`), et rejouée par
`permissions.contract_query` : ni le gabarit ni le contrôleur n'en tiennent une seconde copie.

Le rôle est `CT Client`, `desk_access = 0`, délibérément distinct de `DD Client` : un cocontractant
purement contractuel n'a aucune raison d'hériter d'un accès due diligence.
"""

import hashlib

import frappe
from frappe import _
from frappe.utils import get_url, now_datetime

from contract_te.contract_te import approval_circuit, document_engine

ROLE_CLIENT = "CT Client"
ETAT_SIGNATURE = "En attente de signature"

# États dans lesquels l'exemplaire signé des deux parties peut être retourné au cocontractant : dès
# la réception de son exemplaire (le Contract Manager contresigne avant même de « marquer comme
# signé »), et encore après — un retour oublié se rattrape pendant l'exécution.
ETATS_CONTRESIGNATURE = (ETAT_SIGNATURE, "Signé", "En cours d'exécution")

# Extensions acceptées au dépôt du contrat signé. Un contrat signé revient en PDF, ou scanné — au
# format image quand le cocontractant n'a qu'un téléphone. Rien d'exécutable, rien d'archive.
EXTENSIONS_ACCEPTEES = (".pdf", ".png", ".jpg", ".jpeg")

# Taille maximale d'un dépôt (10 Mo) : un scan de contrat tient largement dedans, et la borne évite
# qu'un poste client mal réglé ne verse un fichier de 200 Mo dans le stockage du site.
TAILLE_MAX_OCTETS = 10 * 1024 * 1024


# ------------------------------------------------------------------
# Ouverture de la signature
# ------------------------------------------------------------------
def ouvrir_signature(contrat):
	"""À l'entrée en « En attente de signature » : fige le PDF et ouvre l'accès client.

	Aucun e-mail : dès que `client_utilisateur` est renseigné, le contrat entre dans le périmètre de
	`contrats_du_client()` et s'affiche sur `/signature-accueil`. C'est la mise à disposition qui
	*est* la transmission.

	Idempotent — rejouée sur un contrat déjà transmis, elle ne reproduit ni le PDF (déjà figé) ni le
	compte (déjà créé). Chaque étape est isolée : un tiers sans adresse de contact ne doit pas
	empêcher le PDF d'exister."""
	if isinstance(contrat, str):
		contrat = frappe.get_doc("Contract", contrat)

	resultat = {"contrat": contrat.name, "pdf": None, "client": None, "invitation": None,
				"avertissements": []}

	deja_transmis = bool(contrat.get("date_transmission_signature"))

	try:
		resultat["pdf"] = document_engine.generer_pdf(contrat)
	except Exception:
		# Le cycle de vie ne doit pas se bloquer sur un moteur PDF indisponible : le contrat passe à
		# la signature, le document se régénère depuis l'écran (api.regenerer_pdf).
		frappe.log_error(frappe.get_traceback(), f"contract_te — PDF {contrat.name}")
		resultat["avertissements"].append(
			_("Le PDF n'a pas pu être produit automatiquement. Régénérez-le depuis l'écran du contrat."))

	try:
		client, invitation = assurer_compte_client(contrat)
		resultat["client"] = client
		resultat["invitation"] = invitation
	except Exception as e:
		frappe.log_error(frappe.get_traceback(), f"contract_te — accès client {contrat.name}")
		resultat["avertissements"].append(str(e))

	# La date ne se pose que si l'accès est réellement ouvert : sans compte client, rien n'a été mis
	# à disposition, et le garde de `Contract._maybe_ouvrir_signature` doit laisser la transmission
	# se rejouer à la prochaine sauvegarde plutôt que de figer un contrat que personne ne peut voir.
	# Un PDF manquant, lui, n'empêche pas la mise à disposition : il se régénère depuis l'écran.
	if resultat["client"] and not deja_transmis:
		contrat.db_set("date_transmission_signature", now_datetime(), update_modified=False)

	return resultat


def assurer_compte_client(contrat):
	"""Compte `CT Client` du contact du tiers, créé si besoin, rattaché à ce contrat.

	Retourne `(email, lien_invitation)`. `lien_invitation` n'est renvoyé que pour un compte qui n'a
	jamais servi — inutile de proposer un lien de première connexion à quelqu'un qui a déjà le sien.

	L'adresse de contact du tiers n'est pas un canal d'envoi — rien ne lui est expédié — c'est
	l'**identifiant de connexion** du compte. Sans elle, aucune identité ne peut être créée et donc
	aucun espace ouvert ; l'écran du contrat le dit plutôt que de laisser croire à une transmission."""
	if not contrat.get("tiers"):
		frappe.throw(_("Le contrat ne désigne aucun tiers : impossible d'ouvrir un accès client."))

	t = frappe.db.get_value("Tiers", contrat.tiers,
							["raison_sociale", "contact_nom", "contact_email"], as_dict=True) \
		or frappe._dict()
	email = (t.contact_email or "").strip().lower()
	if not email:
		frappe.throw(_("Le tiers « {0} » n'a pas d'e-mail de contact : c'est l'identifiant de "
					   "connexion de son espace de signature. Renseignez-le sur sa fiche pour "
					   "lui ouvrir l'accès.").format(t.raison_sociale or contrat.tiers))

	nouveau = not frappe.db.exists("User", email)
	if nouveau:
		prenom = (t.contact_nom or t.raison_sociale or email.split("@")[0]).strip()
		user = frappe.get_doc({
			"doctype": "User",
			"email": email,
			"first_name": prenom,
			"user_type": "Website User",
			"send_welcome_email": 0,
			"enabled": 1,
		}).insert(ignore_permissions=True)
	else:
		user = frappe.get_doc("User", email)
		if not user.enabled:
			frappe.throw(_("Le compte {0} est désactivé : réactivez-le pour transmettre le contrat "
						   "à la signature.").format(email))

	if ROLE_CLIENT not in {r.role for r in user.get("roles", [])}:
		user.append("roles", {"role": ROLE_CLIENT})
		user.save(ignore_permissions=True)

	if contrat.get("client_utilisateur") != email:
		contrat.db_set("client_utilisateur", email, update_modified=False)

	invitation = None
	if nouveau or not user.last_login:
		# Pas de mot de passe posé à notre initiative : le client choisit le sien par le lien
		# standard de Frappe. `send_email=False` est ici un choix, pas un pis-aller : le lien est
		# *retourné* à l'appelant et affiché sur l'écran du contrat, le Contract Manager le
		# transmet par le canal qu'il juge bon. Il est régénéré à chaque appel tant que le compte
		# n'a pas servi — un lien égaré se retrouve donc en un clic.
		invitation = user.reset_password(send_email=False)

	return email, invitation


# ------------------------------------------------------------------
# Périmètre du client
# ------------------------------------------------------------------
def contrats_du_client(user=None):
	"""Contrats qu'un `CT Client` peut voir : ceux qui lui ont été transmis, et eux seuls.

	Source unique du cloisonnement client — `permissions.contract_query` et les deux pages de
	signature s'y réfèrent au lieu de recopier le critère."""
	user = user or frappe.session.user
	return frappe.get_all("Contract", filters={"client_utilisateur": user},
						  pluck="name", ignore_permissions=True)


def compte_jamais_connecte(email):
	"""True si ce compte client existe et n'a encore jamais ouvert de session.

	Puisque rien ne lui est envoyé, c'est la seule chose que l'écran du contrat ait besoin de savoir :
	un client qui s'est déjà connu ses identifiants trouvera le contrat tout seul ; un compte neuf
	attend son lien de première connexion."""
	if not email:
		return False
	return not frappe.db.get_value("User", email, "last_login")


def est_client(user=None):
	user = user or frappe.session.user
	return ROLE_CLIENT in frappe.get_roles(user)


def peut_deposer(contrat):
	"""Un exemplaire signé ne se dépose qu'entre la transmission et la confirmation de signature."""
	return contrat.get("statut") == ETAT_SIGNATURE


# ------------------------------------------------------------------
# Retour du contrat signé
# ------------------------------------------------------------------
def _verifier_fichier(contrat, nom_fichier, contenu, defaut):
	"""Contrôles communs aux deux dépôts (exemplaire du cocontractant, exemplaire retourné) :
	extension, taille, et refus du PDF transmis redéposé tel quel. Retourne le nom de fichier."""
	nom_fichier = (nom_fichier or "").strip() or defaut
	if not nom_fichier.lower().endswith(EXTENSIONS_ACCEPTEES):
		frappe.throw(_("Format non accepté. Déposez le contrat signé en PDF, ou un scan JPG/PNG."))
	if len(contenu) > TAILLE_MAX_OCTETS:
		frappe.throw(_("Fichier trop volumineux (maximum 10 Mo)."))
	# Le contrat transmis redéposé tel quel : l'empreinte figée à la transmission le dit sans
	# ambiguïté. Sans ce contrôle, Frappe dédoublonne les fichiers par leur contenu et le champ
	# pointerait sur l'exemplaire **non signé** — un contrat réputé signé qui ne l'est pas est la
	# pire des issues.
	if contrat.get("hash_document") and hashlib.sha256(contenu).hexdigest() == contrat.hash_document:
		frappe.throw(_("Ce fichier est le contrat tel qu'il a été transmis, sans signature. "
					   "Déposez l'exemplaire signé."))
	return nom_fichier


def _attacher(contrat, champ, nom_fichier, contenu):
	"""Crée le File **privé** attaché au contrat — un contrat signé n'a rien à faire dans l'espace
	public du site."""
	try:
		return frappe.get_doc({
			"doctype": "File",
			"file_name": nom_fichier,
			"attached_to_doctype": "Contract",
			"attached_to_name": contrat.name,
			"attached_to_field": champ,
			"content": contenu,
			"is_private": 1,
		}).insert(ignore_permissions=True)
	except frappe.ValidationError:
		# Refus explicite de Frappe (PDF porteur de JavaScript, type de fichier interdit) : le message
		# est déjà formulé pour l'utilisateur, on le laisse remonter tel quel.
		raise
	except Exception:
		# Fichier illisible (PDF tronqué, scan interrompu) : Frappe remonte ici une erreur technique
		# de sa bibliothèque PDF. Celui qui dépose doit lire ce qu'il a à faire — redéposer.
		frappe.log_error(frappe.get_traceback(), f"contract_te — dépôt {champ} {contrat.name}")
		frappe.throw(_("Le fichier n'a pas pu être lu : il est peut-être incomplet ou endommagé. "
					   "Réessayez, ou déposez un scan au format JPG/PNG."))


def deposer_document_signe(contrat, nom_fichier, contenu, par=None):
	"""Attache l'exemplaire signé par le cocontractant au contrat et prévient le Contract Manager.

	`contenu` : les octets du fichier."""
	if isinstance(contrat, str):
		contrat = frappe.get_doc("Contract", contrat)
	par = par or frappe.session.user

	if not peut_deposer(contrat):
		frappe.throw(_("Ce contrat n'attend pas de signature (statut : « {0} »)."
					   ).format(contrat.get("statut") or "—"))

	nom_fichier = _verifier_fichier(contrat, nom_fichier, contenu, f"{contrat.name}-signe.pdf")
	fichier = _attacher(contrat, "document_signe", f"{contrat.name}-signe-{nom_fichier}", contenu)

	contrat.db_set("document_signe", fichier.file_url, update_modified=False)
	contrat.db_set("date_depot_signature", now_datetime(), update_modified=False)
	contrat.db_set("depose_par", par, update_modified=False)

	_notifier_retour(contrat, par)
	return {"file_url": fichier.file_url, "file_name": fichier.file_name}


# ------------------------------------------------------------------
# Retour de notre exemplaire signé au cocontractant
# ------------------------------------------------------------------
# Un contrat signé d'un seul côté n'est complet pour personne. Quand le cocontractant a rendu son
# exemplaire, nous contresignons et **lui retournons** le document portant les deux signatures :
# chacun détient alors le même contrat complet. Comme à la transmission, aucun e-mail : l'exemplaire
# se pose dans son espace (`/signature-contrat`), à côté du projet qu'il avait reçu.

def peut_contresigner(contrat):
	"""Le retour ne se fait qu'après réception de l'exemplaire du cocontractant, dans un état où le
	contrat est encore vivant."""
	return bool(contrat.get("document_signe")) and contrat.get("statut") in ETATS_CONTRESIGNATURE


def deposer_document_contresigne(contrat, nom_fichier, contenu, par=None):
	"""Attache l'exemplaire signé des deux parties et le met à disposition du cocontractant.

	Refuse l'exemplaire du cocontractant redéposé tel quel : le retour doit porter *notre*
	signature en plus de la sienne, sinon il ne lui apporte rien."""
	if isinstance(contrat, str):
		contrat = frappe.get_doc("Contract", contrat)
	par = par or frappe.session.user

	if not contrat.get("document_signe"):
		frappe.throw(_("Le cocontractant n'a pas encore retourné son exemplaire signé : rien à "
					   "contresigner pour l'instant."))
	if contrat.get("statut") not in ETATS_CONTRESIGNATURE:
		frappe.throw(_("Ce contrat n'est plus au stade de la signature (statut : « {0} »)."
					   ).format(contrat.get("statut") or "—"))

	nom_fichier = _verifier_fichier(contrat, nom_fichier, contenu, f"{contrat.name}-signe-deux-parties.pdf")
	if hashlib.sha256(contenu).hexdigest() == _empreinte_fichier(contrat.document_signe):
		frappe.throw(_("Ce fichier est l'exemplaire tel que le cocontractant l'a déposé. Déposez "
					   "le document portant aussi votre signature."))

	fichier = _attacher(contrat, "document_contresigne",
						f"{contrat.name}-deux-parties-{nom_fichier}", contenu)

	contrat.db_set("document_contresigne", fichier.file_url, update_modified=False)
	contrat.db_set("date_contresignature", now_datetime(), update_modified=False)
	contrat.db_set("contresigne_par", par, update_modified=False)

	# Trace au dossier : qui a retourné quoi, et quand — c'est la preuve que le cocontractant
	# détient le contrat complet.
	frappe.get_doc({
		"doctype": "Comment", "comment_type": "Info",
		"reference_doctype": "Contract", "reference_name": contrat.name,
		"content": _("Exemplaire signé des deux parties retourné au cocontractant ({0}).").format(
			frappe.utils.escape_html(fichier.file_name)),
	}).insert(ignore_permissions=True)

	return {"file_url": fichier.file_url, "file_name": fichier.file_name}


def _empreinte_fichier(file_url):
	"""SHA-256 du File attaché à `file_url`, ou None s'il est introuvable ou illisible."""
	try:
		nom = frappe.db.get_value("File", {"file_url": file_url}, "name")
		if not nom:
			return None
		return hashlib.sha256(frappe.get_doc("File", nom).get_content()).hexdigest()
	except Exception:
		return None


# ------------------------------------------------------------------
# Remarques du cocontractant (Phase 17)
# ------------------------------------------------------------------
# Le parcours de la Phase 15 n'offrait au cocontractant qu'une seule issue : signer. Or un contrat
# transmis n'est pas un contrat accepté — c'est un projet soumis, et la première réponse d'un
# cocontractant est le plus souvent une demande de correction. Faute de canal, cette réponse partait
# par e-mail hors plateforme et le dossier n'en gardait rien : ni la remarque, ni sur quelle version
# du document elle portait, ni la suite qu'on lui avait donnée.
#
# La remarque est donc portée par le contrat lui-même (table `remarques`) et horodatée avec
# l'empreinte du PDF commenté : quand le document est régénéré après correction, on sait lesquelles
# portaient sur le texte précédent. Le cocontractant reste maître de son geste — il peut commenter
# **et** signer, ou commenter d'abord et attendre la nouvelle version.

STATUT_REMARQUE_OUVERTE = "Ouverte"
STATUTS_REMARQUE = ("Ouverte", "Prise en compte", "Écartée")

# Longueur maximale d'une remarque : un `Small Text` accueille bien davantage, mais une remarque
# n'est pas un mémoire — au-delà, c'est un document à joindre, pas un champ de formulaire.
LONGUEUR_MAX_REMARQUE = 4000


def peut_remarquer(contrat):
	"""Une remarque ne se dépose que sur un projet encore en discussion — donc tant que le contrat
	attend la signature. Une fois signé, ce qui se dit relève de l'avenant, pas de la remarque."""
	return contrat.get("statut") == ETAT_SIGNATURE


def remarques_du_contrat(contrat):
	"""Remarques du contrat, la plus récente d'abord, enrichies de ce que l'écran doit savoir.

	`obsolete` : la remarque porte sur une version du document qui n'est plus celle en cours. C'est
	l'information qui manquait le plus — sans elle, personne ne peut dire si une remarque a déjà été
	traitée par une régénération ou si elle attend toujours."""
	if isinstance(contrat, str):
		contrat = frappe.get_doc("Contract", contrat)

	version_courante = contrat.get("hash_document")
	lignes = []
	for r in (contrat.get("remarques") or []):
		lignes.append({
			"idx": r.idx,
			"date_remarque": r.date_remarque,
			"auteur": r.auteur,
			"auteur_nom": frappe.utils.get_fullname(r.auteur) if r.auteur else "",
			"partie": r.partie,
			"remarque": r.remarque,
			"statut": r.statut or STATUT_REMARQUE_OUVERTE,
			"reponse": r.reponse,
			"repondu_par": r.repondu_par,
			"repondu_par_nom": frappe.utils.get_fullname(r.repondu_par) if r.repondu_par else "",
			"date_reponse": r.date_reponse,
			"obsolete": bool(version_courante and r.version_document
							 and r.version_document != version_courante),
		})
	lignes.sort(key=lambda l: (l["date_remarque"] or "", l["idx"]), reverse=True)
	return lignes


def remarques_ouvertes(contrat):
	"""Nombre de remarques encore sans suite — ce qui doit sauter aux yeux du juridique."""
	if isinstance(contrat, str):
		contrat = frappe.get_doc("Contract", contrat)
	return sum(1 for r in (contrat.get("remarques") or [])
			   if (r.statut or STATUT_REMARQUE_OUVERTE) == STATUT_REMARQUE_OUVERTE)


def deposer_remarque(contrat, texte, par=None, partie="Cocontractant"):
	"""Ajoute une remarque au contrat et prévient l'équipe. Retourne le dict de la ligne créée."""
	if isinstance(contrat, str):
		contrat = frappe.get_doc("Contract", contrat)
	par = par or frappe.session.user

	if not peut_remarquer(contrat):
		frappe.throw(_("Ce contrat n'est plus au stade des remarques (statut : « {0} »)."
					   ).format(contrat.get("statut") or "—"))

	texte = (texte or "").strip()
	if not texte:
		frappe.throw(_("La remarque est vide."))
	if len(texte) > LONGUEUR_MAX_REMARQUE:
		frappe.throw(_("Remarque trop longue ({0} caractères pour {1} au maximum). "
					   "Au-delà, joignez un document."
					   ).format(len(texte), LONGUEUR_MAX_REMARQUE))

	ligne = contrat.append("remarques", {
		"date_remarque": now_datetime(),
		"auteur": par,
		"partie": partie if partie in ("Cocontractant", "Notre entreprise") else "Cocontractant",
		"remarque": texte,
		# L'empreinte du document tel qu'il est aujourd'hui : c'est sur celui-là que la remarque
		# porte, et c'est ce qui permettra plus tard de dire qu'elle a été traitée.
		"version_document": contrat.get("hash_document"),
		"statut": STATUT_REMARQUE_OUVERTE,
	})
	contrat.save(ignore_permissions=True)

	_notifier_remarque(contrat, ligne, par)
	return {"idx": ligne.idx, "remarque": ligne.remarque, "date_remarque": ligne.date_remarque}


def repondre_remarque(contrat, idx, statut, reponse=None, par=None):
	"""Donne suite à une remarque : statut, et réponse rendue visible au cocontractant."""
	if isinstance(contrat, str):
		contrat = frappe.get_doc("Contract", contrat)
	par = par or frappe.session.user

	if statut not in STATUTS_REMARQUE:
		frappe.throw(_("Suite donnée inconnue : « {0} ».").format(statut))

	cible = None
	for r in (contrat.get("remarques") or []):
		if r.idx == frappe.utils.cint(idx):
			cible = r
			break
	if not cible:
		frappe.throw(_("Remarque introuvable sur ce contrat."))

	cible.statut = statut
	cible.reponse = (reponse or "").strip() or None
	cible.repondu_par = par
	cible.date_reponse = now_datetime()
	contrat.save(ignore_permissions=True)
	return {"idx": cible.idx, "statut": cible.statut, "reponse": cible.reponse}


def _notifier_remarque(contrat, ligne, par):
	"""Prévient ceux qui peuvent y donner suite. Même canal que le retour signé : une remarque du
	cocontractant est un événement du dossier, pas un message qui dort dans une boîte."""
	destinataires = approval_circuit._active_users_of_role("CT Contract Manager")
	destinataires += approval_circuit._active_users_of_role("CT Manager Juridique")
	if contrat.get("juriste_assigne"):
		destinataires.append(contrat.juriste_assigne)
	destinataires = list(dict.fromkeys(destinataires))
	if not destinataires:
		return

	url = get_url(f"/contrat?name={contrat.name}")
	sujet = _("Remarque du cocontractant — {0}").format(contrat.name)
	extrait = frappe.utils.escape_html(ligne.remarque[:400])
	corps = (
		f"<p>{frappe.utils.escape_html(frappe.utils.get_fullname(par) or par)} a transmis une "
		f"remarque sur le contrat <b>{contrat.name}</b>"
		f"{' — ' + frappe.utils.escape_html(contrat.get('intitule_officiel')) if contrat.get('intitule_officiel') else ''}.</p>"
		f"<blockquote>{extrait}</blockquote>"
		f"<p>Le contrat peut être repris, puis son document régénéré : la nouvelle version "
		f"remplacera l'ancienne dans l'espace du cocontractant.</p>"
		f"<p><a href='{url}'>Ouvrir le contrat</a></p>"
	)
	approval_circuit._cloche(destinataires, sujet, corps, "Contract", contrat.name)


def _notifier_retour(contrat, par):
	"""Cloche + realtime + e-mail best-effort vers ceux qui confirment la signature."""
	destinataires = approval_circuit._active_users_of_role("CT Contract Manager")
	if contrat.get("juriste_assigne"):
		destinataires.append(contrat.juriste_assigne)
	if not destinataires:
		return
	url = get_url(f"/contrat?name={contrat.name}")
	sujet = _("Contrat signé reçu — {0}").format(contrat.name)
	corps = (
		f"<p>{frappe.utils.escape_html(frappe.utils.get_fullname(par) or par)} a déposé "
		f"l'exemplaire signé du contrat <b>{contrat.name}</b>"
		f"{' — ' + frappe.utils.escape_html(contrat.get('intitule_officiel')) if contrat.get('intitule_officiel') else ''}.</p>"
		f"<p>Vérifiez le document, renseignez la date de signature, puis jouez "
		f"« Marquer comme signé ». Contresignez ensuite l'exemplaire et retournez-le au "
		f"cocontractant depuis l'écran du contrat, pour qu'il détienne lui aussi le contrat "
		f"signé des deux parties.</p>"
		f"<p><a href='{url}'>Ouvrir le contrat</a></p>"
	)
	approval_circuit._cloche(destinataires, sujet, corps, "Contract", contrat.name)
