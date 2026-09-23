"""Contrat vu par le cocontractant — /signature-contrat?name=…

Quatre choses sur un seul écran : **lire** le contrat (aperçu rendu par le gabarit même qui produit
le PDF — pas de second gabarit, donc pas de divergence entre ce qu'on lit et ce qu'on signe),
**télécharger** le document, **faire des remarques** avant de s'engager (Phase 17), et **déposer**
l'exemplaire signé. Les remarques d'abord, la signature ensuite : un contrat transmis est un projet
soumis, pas un contrat accepté.

Le contrôle d'accès ne se contente pas du rôle : le contrat doit figurer dans le périmètre du client
(`signature_engine.contrats_du_client`). L'endpoint de dépôt refait le même contrôle de son côté —
une page n'est pas une garde.
"""

import frappe
from frappe import _
from frappe.utils import fmt_money

from contract_te.contract_te import document_engine, signature_engine
from contract_te.portal_common import client_context

login_required = True
no_cache = 1


def get_context(context):
	user = client_context(context, active_page="signature-accueil", title="Contrat à signer")

	name = (frappe.form_dict.get("name") or "").strip()
	if not name or name not in signature_engine.contrats_du_client(user):
		# Ni 404 ni message d'erreur détaillé : un contrat hors périmètre ne doit pas se laisser
		# deviner par la différence entre « inexistant » et « pas à vous ».
		frappe.local.flags.redirect_location = "/signature-accueil"
		raise frappe.Redirect

	ctr = frappe.get_doc("Contract", name)
	context.contrat = ctr
	context.nous = document_engine.identite_entreprise()

	# Aperçu du contrat. S'il échoue (gabarit, données incomplètes), la page reste utilisable : le
	# client a toujours le PDF à télécharger et le dépôt à faire.
	try:
		context.apercu = document_engine.rendre_html(ctr)
	except Exception:
		frappe.log_error(frappe.get_traceback(), f"contract_te — aperçu {name}")
		context.apercu = None

	context.pdf_url = ctr.get("document_pdf")
	context.signe_url = ctr.get("document_signe")
	# Notre exemplaire, signé des deux parties, retourné au client : c'est le contrat complet qu'il
	# doit conserver — il prime sur le projet et sur son propre dépôt.
	context.contresigne_url = ctr.get("document_contresigne")
	context.contresigne_le = ctr.get("date_contresignature")
	context.peut_deposer = signature_engine.peut_deposer(ctr)
	context.deja_depose = bool(ctr.get("document_signe"))
	context.montant_fmt = fmt_money(ctr.montant_engage, currency="XOF") if ctr.get("montant_engage") else ""
	context.extensions = ",".join(signature_engine.EXTENSIONS_ACCEPTEES)
	context.taille_max_mo = signature_engine.TAILLE_MAX_OCTETS // (1024 * 1024)

	# Remarques (Phase 17). Le client voit les siennes et les réponses qui leur ont été données ; il
	# ne voit pas les remarques internes — d'où le filtre sur la partie, fait ici et non à l'écran.
	context.remarques = [r for r in signature_engine.remarques_du_contrat(ctr)
						 if r["partie"] == "Cocontractant"]
	context.peut_remarquer = signature_engine.peut_remarquer(ctr)
	context.longueur_max_remarque = signature_engine.LONGUEUR_MAX_REMARQUE
	# Une remarque « obsolète » porte sur une version antérieure du document : c'est le signe qu'elle
	# a donné lieu à une nouvelle version, et ce que le client doit comprendre en premier.
	context.document_revise = any(r["obsolete"] for r in context.remarques)

	# Message d'état : ce que le client doit comprendre en arrivant.
	if context.contresigne_url:
		context.etat = ("ok", _("Le contrat signé par les deux parties vous a été retourné : "
								"téléchargez-le et conservez-le, c'est votre exemplaire définitif."))
	elif ctr.statut != signature_engine.ETAT_SIGNATURE:
		context.etat = ("ok", _("Ce contrat est conclu. Il reste consultable ici."))
	elif context.deja_depose:
		context.etat = ("ok", _("Votre exemplaire signé a bien été reçu. Il est en cours de "
								"vérification par nos équipes."))
	elif not context.pdf_url:
		context.etat = ("warn", _("Le document n'est pas encore disponible au téléchargement. "
								  "Nos équipes en ont été informées."))
	elif context.document_revise:
		context.etat = ("info", _("Une nouvelle version du contrat a été établie à la suite de vos "
								  "remarques. Elle remplace la précédente : relisez-la avant de "
								  "signer."))
	else:
		context.etat = ("info", _("Ce contrat attend votre signature. Vous pouvez aussi nous "
								  "adresser vos remarques avant de vous engager."))
