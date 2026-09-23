"""Import d'un modèle contractuel depuis un document existant (Phase 17).

La bibliothèque ne se remplissait que par composition : on ne créait une trame qu'à partir de
clauses déjà saisies une à une. Or un service juridique n'arrive jamais vierge — il arrive avec ses
contrats-types, en Word ou en PDF, et retaper vingt articles pour les faire entrer dans l'outil est
exactement le travail que l'outil devait éviter.

Ce module fait la moitié mécanique du travail : lire le document, retrouver ses articles, proposer
un découpage. Il ne fait **pas** l'autre moitié. Aucune clause n'est créée par l'analyse : le
découpage est proposé à l'écran, le juriste corrige les titres, écarte les articles qui n'en sont
pas, choisit les catégories, et c'est son geste à lui qui crée le corpus (cf.
api.importer_modele_document). Un corpus juridique qui se remplit tout seul depuis un PDF est un
corpus dont personne ne répond.

Deux limites à connaître, et à dire à l'utilisateur plutôt qu'à masquer :

- le `.doc` (Word antérieur à 2007) est un format binaire propriétaire qu'aucune bibliothèque
  installée ici ne sait ouvrir — il n'y a ni LibreOffice ni pandoc sur ce serveur. Le fichier doit
  être réenregistré en `.docx` ou imprimé en PDF ;
- un PDF **scanné** ne contient aucun texte, seulement une image de page. Sans OCR (non installé),
  il n'y a rien à découper : l'analyse le détecte et le dit, au lieu de rendre un modèle vide.
"""

import io
import re
import unicodedata

import frappe
from frappe import _

# Formats réellement lisibles ici. `.doc` est volontairement absent : cf. l'en-tête du module.
EXTENSIONS_ACCEPTEES = (".pdf", ".docx")
TAILLE_MAX_OCTETS = 15 * 1024 * 1024

# En deçà, un bloc n'est pas un article : c'est un intitulé resté seul, un pied de page ou un
# fragment de tableau. Les garder polluerait la bibliothèque de clauses vides.
LONGUEUR_MIN_ARTICLE = 60
# Un titre d'article est court par nature. Au-delà, la ligne détectée est une phrase du corps.
LONGUEUR_MAX_TITRE = 120

# ------------------------------------------------------------------
# Reconnaissance des intitulés
# ------------------------------------------------------------------
# Trois familles suffisent à couvrir l'essentiel des contrats-types français : l'article nommé
# (« ARTICLE 7 — RESPONSABILITÉ »), le paragraphe numéroté (« 7.1 Limitation »), et les grandes
# divisions (préambule, titre, chapitre, annexe). Le reste est rattrapé par la casse : dans un
# contrat, une ligne courte tout en majuscules et sans point final est un intitulé.

_RE_ARTICLE = re.compile(
	r"^\s*(?:ARTICLE|Article|ART\.?)\s*(?:n\s*°\s*)?([0-9]+|[IVXLC]+)\s*[°]?\s*[-–—:.)]*\s*(.*)$")
_RE_NUMEROTE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+){0,3})\s*[.)-]?\s+(\S.*)$")
_RE_DIVISION = re.compile(
	r"^\s*(PR[EÉ]AMBULE|EXPOS[EÉ]\s+PR[EÉ]ALABLE|ANNEXE\s*[0-9A-Z]*|TITRE\s+[0-9IVXLC]+"
	r"|CHAPITRE\s+[0-9IVXLC]+|SECTION\s+[0-9IVXLC]+)\b\s*[-–—:.)]*\s*(.*)$", re.I)

# Lignes de mise en page à jeter avant tout découpage : numéros de page, « Page 3/12 », traits.
_RE_PAGINATION = re.compile(r"^\s*(?:page\s*)?[-–—\s]*\d+\s*(?:/\s*\d+)?\s*[-–—\s]*$", re.I)
_RE_FILET = re.compile(r"^[\s._·•\-–—=*]+$")

# Mots-clés de rattachement à une famille de clauses. L'ordre compte : la première famille dont un
# mot-clé apparaît dans le titre l'emporte, les plus spécifiques d'abord. Ce n'est qu'une
# proposition — l'écran laisse changer la catégorie article par article.
_INDICES_CATEGORIE = [
	("Données", ("donnée", "données", "rgpd", "personnel", "sous-traitant", "dpo", "privacy",
				 "traitement des données")),
	("Cyber", ("sécurité", "cyber", "incident de sécurité", "vulnérabil", "sauvegarde",
			   "continuité", "disponibilité", "sla", "niveau de service")),
	("PI", ("propriété intellectuelle", "propriete intellectuelle", "licence", "droits d'auteur",
			"marque", "brevet", "code source")),
	("Résiliation", ("résiliation", "resiliation", "terme", "durée", "duree", "renouvellement",
					 "préavis", "preavis", "réversibilité", "reversibilite")),
	("Litiges", ("litige", "différend", "differend", "juridiction", "droit applicable",
				 "arbitrage", "tribunal", "compétence")),
	("Financière", ("prix", "tarif", "facturation", "paiement", "règlement", "reglement",
					"pénalité", "penalite", "révision", "indexation", "rémunération")),
	("Responsabilité", ("responsabilité", "responsabilite", "garantie", "assurance",
						"indemnisation", "force majeure", "préjudice")),
	("Conformité", ("conformité", "conformite", "anticorruption", "anti-corruption", "éthique",
					"sanction", "embargo", "lutte contre", "audit", "confidentialité",
					"confidentialite")),
]


def _sans_accent(texte):
	return "".join(c for c in unicodedata.normalize("NFD", texte or "")
				   if unicodedata.category(c) != "Mn").lower()


def categorie_probable(titre):
	"""Famille de clauses proposée pour un intitulé. Chaîne vide si rien ne ressort."""
	reference = _sans_accent(titre)
	for categorie, indices in _INDICES_CATEGORIE:
		for mot in indices:
			if _sans_accent(mot) in reference:
				return categorie
	return "Générale"


def _est_intitule_majuscules(ligne):
	"""Une ligne courte, tout en capitales et sans point final : dans un contrat, c'est un titre."""
	texte = ligne.strip()
	if not (3 <= len(texte) <= LONGUEUR_MAX_TITRE) or texte.endswith((".", ";", ",")):
		return False
	lettres = [c for c in texte if c.isalpha()]
	if len(lettres) < 3:
		return False
	return sum(1 for c in lettres if c.isupper()) / len(lettres) >= 0.85


def _intitule(ligne, force=False):
	"""Retourne le titre normalisé si `ligne` ouvre un article, None sinon.

	`force` : le format d'origine a déjà dit que c'était un titre (style « Titre 1 » d'un .docx).
	La ligne est alors reprise telle quelle, sans avoir à convaincre les heuristiques."""
	texte = (ligne or "").strip()
	if not texte or len(texte) > LONGUEUR_MAX_TITRE * 3:
		return None if not force else texte[:LONGUEUR_MAX_TITRE]
	if force:
		return texte[:LONGUEUR_MAX_TITRE]

	m = _RE_ARTICLE.match(texte)
	if m:
		suite = m.group(2).strip(" -–—:.")
		return f"Article {m.group(1)}" + (f" — {suite}" if suite else "")

	m = _RE_DIVISION.match(texte)
	if m:
		suite = m.group(2).strip(" -–—:.")
		tete = m.group(1).strip().capitalize()
		return f"{tete}" + (f" — {suite}" if suite else "")

	m = _RE_NUMEROTE.match(texte)
	if m and len(texte) <= LONGUEUR_MAX_TITRE and not texte.endswith((".", ";")):
		return f"{m.group(1)} — {m.group(2).strip()}"

	if _est_intitule_majuscules(texte):
		return texte.capitalize() if texte.isupper() else texte

	return None


# ------------------------------------------------------------------
# Lecture des deux formats
# ------------------------------------------------------------------
# Chaque lecteur rend la même chose : une liste de (texte, est_un_titre). Le découpage qui suit ne
# sait plus de quel format vient le document — c'est ce qui permet d'en ajouter un troisième sans
# retoucher la suite.

def _lire_docx(contenu):
	try:
		import docx
	except ImportError:
		frappe.throw(_("La lecture des fichiers Word n'est pas disponible sur ce serveur."))

	try:
		document = docx.Document(io.BytesIO(contenu))
	except Exception:
		frappe.throw(_("Ce fichier Word n'a pas pu être ouvert. S'il vient d'une version ancienne "
					   "de Word (.doc), réenregistrez-le au format .docx."))

	lignes = []
	for para in document.paragraphs:
		texte = (para.text or "").strip()
		if not texte or _RE_FILET.match(texte) or _RE_PAGINATION.match(texte):
			continue
		# Word dit lui-même ce qui est un titre : le style prime sur toute heuristique. Le nom du
		# style suit la langue de l'installation d'origine — « Heading 1 » ou « Titre 1 ».
		style = (getattr(para.style, "name", "") or "")
		titre = style.lower().startswith(("heading", "titre", "title")) and not style.lower().startswith("titre du")
		lignes.append((texte, bool(titre)))
	return lignes, {"pages": None}


def _lire_pdf(contenu):
	try:
		from pypdf import PdfReader
	except ImportError:
		frappe.throw(_("La lecture des fichiers PDF n'est pas disponible sur ce serveur."))

	try:
		lecteur = PdfReader(io.BytesIO(contenu))
	except Exception:
		frappe.throw(_("Ce PDF n'a pas pu être ouvert : il est peut-être incomplet ou protégé."))

	if getattr(lecteur, "is_encrypted", False):
		try:
			lecteur.decrypt("")
		except Exception:
			frappe.throw(_("Ce PDF est protégé par mot de passe. Fournissez une version non "
						   "protégée."))

	pages = []
	for page in lecteur.pages:
		try:
			pages.append(page.extract_text() or "")
		except Exception:
			pages.append("")

	# En-têtes et pieds de page : la même ligne revient sur presque toutes les pages. Les laisser
	# reviendrait à ouvrir un faux article à chaque saut de page.
	recurrentes = _lignes_recurrentes(pages)

	lignes = []
	for texte_page in pages:
		for brute in texte_page.splitlines():
			texte = brute.strip()
			if not texte or texte in recurrentes:
				continue
			if _RE_FILET.match(texte) or _RE_PAGINATION.match(texte):
				continue
			lignes.append((texte, False))
	return lignes, {"pages": len(pages)}


def _lignes_recurrentes(pages, seuil=0.6):
	"""Lignes présentes sur au moins `seuil` des pages : en-têtes et pieds de page.

	Dès deux pages : un en-tête récurrent est presque toujours en capitales, donc pris pour un
	intitulé par le découpage — un contrat-type de deux pages ouvrirait alors un article fantôme au
	saut de page. Le seuil plancher de deux occurrences le rend exact sur un document de deux pages
	(la ligne doit être sur les deux) sans devenir hasardeux sur un document long."""
	if len(pages) < 2:
		return set()
	compte = {}
	for texte_page in pages:
		for ligne in {l.strip() for l in texte_page.splitlines() if l.strip()}:
			if len(ligne) <= 90:
				compte[ligne] = compte.get(ligne, 0) + 1
	minimum = max(2, int(len(pages) * seuil))
	return {ligne for ligne, n in compte.items() if n >= minimum}


# ------------------------------------------------------------------
# Découpage en articles
# ------------------------------------------------------------------

def decouper(lignes):
	"""Transforme les lignes lues en articles : [{titre, paragraphes}].

	Ce qui précède le premier intitulé n'est pas jeté : dans un contrat-type c'est l'en-tête et les
	« il a été convenu ce qui suit » — de la matière de préambule, qu'on présente comme telle."""
	articles = []
	courant = None

	for texte, force_titre in lignes:
		titre = _intitule(texte, force=force_titre)
		if titre:
			if courant:
				articles.append(courant)
			courant = {"titre": titre, "paragraphes": []}
			continue
		if courant is None:
			courant = {"titre": "Préambule", "paragraphes": []}
		courant["paragraphes"].append(texte)

	if courant:
		articles.append(courant)

	# Un PDF rend une ligne physique par ligne imprimée : recoller celles qui ne finissent pas une
	# phrase, sinon chaque article arrive haché en trente fragments illisibles.
	for article in articles:
		article["paragraphes"] = _recoller(article["paragraphes"])

	retenus, ecartes = [], []
	for article in articles:
		corps = "\n".join(article["paragraphes"]).strip()
		(retenus if len(corps) >= LONGUEUR_MIN_ARTICLE else ecartes).append(article)
	return retenus, ecartes


def _recoller(paragraphes):
	"""Recolle les lignes coupées par la mise en page (celles qui ne terminent pas une phrase)."""
	sortie = []
	for ligne in paragraphes:
		if sortie and not sortie[-1].endswith((".", ";", ":", "!", "?", "»")) \
				and not re.match(r"^\s*(?:[-–—•]|\(?[a-z0-9]{1,3}[.)])\s", ligne):
			sortie[-1] = f"{sortie[-1]} {ligne}".strip()
		else:
			sortie.append(ligne)
	return sortie


def en_html(paragraphes):
	"""Corps d'article en HTML : `texte` d'une Contract Clause est un Text Editor."""
	from frappe.utils import escape_html
	return "".join(f"<p>{escape_html(p)}</p>" for p in paragraphes if p.strip())


# ------------------------------------------------------------------
# Analyse complète
# ------------------------------------------------------------------

def analyser(nom_fichier, contenu):
	"""Lit le document et propose un découpage. Aucune écriture en base.

	Retourne {fichier, format, pages, articles, ecartes, avertissements}."""
	nom_fichier = (nom_fichier or "").strip()
	minuscule = nom_fichier.lower()

	if minuscule.endswith(".doc"):
		frappe.throw(_("Le format .doc (Word 97-2003) ne peut pas être lu ici. Ouvrez le document "
					   "dans Word et réenregistrez-le en .docx, ou imprimez-le en PDF."))
	if not minuscule.endswith(EXTENSIONS_ACCEPTEES):
		frappe.throw(_("Format non accepté. Déposez le document en PDF ou en Word (.docx)."))
	if not contenu:
		frappe.throw(_("Aucun fichier n'a été transmis."))
	if len(contenu) > TAILLE_MAX_OCTETS:
		frappe.throw(_("Fichier trop volumineux (maximum {0} Mo).").format(
			TAILLE_MAX_OCTETS // (1024 * 1024)))

	if minuscule.endswith(".pdf"):
		lignes, meta = _lire_pdf(contenu)
		format_lu = "PDF"
	else:
		lignes, meta = _lire_docx(contenu)
		format_lu = "Word (.docx)"

	if not lignes:
		if format_lu == "PDF":
			frappe.throw(_("Ce PDF ne contient aucun texte : c'est probablement un document scanné, "
						   "c'est-à-dire une image de page. Aucune reconnaissance de caractères "
						   "n'est installée ici — fournissez le fichier d'origine (Word ou PDF non "
						   "scanné)."))
		frappe.throw(_("Ce document ne contient aucun texte exploitable."))

	articles, ecartes = decouper(lignes)
	if not articles:
		frappe.throw(_("Aucun article n'a pu être identifié dans ce document. Vérifiez qu'il "
					   "s'agit bien d'un contrat, avec des articles numérotés ou titrés."))

	avertissements = []
	if ecartes:
		avertissements.append(_("{0} intitulé(s) sans contenu ont été ignorés (titres restés seuls, "
								"pieds de page).").format(len(ecartes)))
	if format_lu == "PDF":
		avertissements.append(_("Le PDF ne conserve pas la structure du document : relisez le "
								"découpage, en particulier les tableaux et les listes."))
	if len(articles) == 1:
		avertissements.append(_("Un seul bloc a été identifié : les intitulés de ce document ne "
								"suivent pas une forme reconnue. Découpez-le à la main, ou "
								"réimportez un document dont les articles sont numérotés."))

	proposes = []
	for i, article in enumerate(articles, start=1):
		corps = article["paragraphes"]
		proposes.append({
			"rang": i,
			# `titre` est celui que portera la clause, `intitule_source` celui du document : l'écran
			# montre le second pour situer l'article, et laisse corriger le premier.
			"titre": titre_clause(article["titre"]),
			"intitule_source": article["titre"][:140],
			"categorie": categorie_probable(article["titre"]),
			"texte": en_html(corps),
			"apercu": _apercu("\n".join(corps)),
			"nb_caracteres": len("\n".join(corps)),
			# Une clause du corpus porte-t-elle déjà ce titre ? C'est le doublon le plus fréquent,
			# et le signaler évite un corpus où « Confidentialité » existe en cinq exemplaires.
			"clause_existante": _clause_de_meme_titre(article["titre"]),
		})

	return {
		"fichier": nom_fichier,
		"format": format_lu,
		"pages": meta.get("pages"),
		"articles": proposes,
		"nb_ecartes": len(ecartes),
		"avertissements": avertissements,
	}


# « ARTICLE 7 — RESPONSABILITÉ » est un intitulé de *document* : le numéro appartient au contrat-type
# d'où il sort, pas à la clause. Au corpus, la clause s'appelle « Responsabilité » — sans quoi la
# bibliothèque se peuple d'articles numérotés selon un document que personne n'a plus sous les yeux,
# et le même texte y figure deux fois sous « Article 6 » et « Article 7 » selon la trame d'origine.
_RE_PREFIXE_TITRE = re.compile(
	r"^\s*(?:article\s*(?:n\s*°\s*)?[0-9ivxlc]+|[0-9]+(?:\.[0-9]+)*)\s*[°]?\s*[-–—:.)]*\s*", re.I)


def titre_clause(titre):
	"""Intitulé de bibliothèque tiré de l'intitulé du document."""
	net = _RE_PREFIXE_TITRE.sub("", titre or "").strip(" -–—:.")
	if not net:
		net = (titre or "").strip()
	# Les contrats-types titrent en capitales ; une bibliothèque en capitales est illisible.
	if net.isupper():
		net = net.capitalize()
	return net[:140]


def _apercu(texte, limite=400):
	texte = re.sub(r"\s+", " ", texte or "").strip()
	return texte if len(texte) <= limite else texte[:limite].rsplit(" ", 1)[0] + " …"


def _clause_de_meme_titre(titre):
	"""Code d'une clause existante au titre équivalent, sinon None."""
	reference = _sans_accent(titre_clause(titre)).strip()
	if len(reference) < 4:
		return None
	for c in frappe.get_all("Contract Clause", fields=["name", "titre"], page_length=0,
							ignore_permissions=True):
		if _sans_accent(c.titre or "").strip() == reference:
			return c.name
	return None


# ------------------------------------------------------------------
# Codes de clause
# ------------------------------------------------------------------

def racine_code(nom_modele):
	"""Racine de code tirée du nom du modèle : « Contrat SaaS 2026 » -> « CONTRATSAAS »."""
	mots = re.findall(r"[A-Za-z]+", _sans_accent(nom_modele or ""))
	racine = "".join(mots)[:12].upper()
	return racine or "IMPORT"


def code_libre(racine, rang, pris=None):
	"""Code de clause unique : `racine`-01, puis un suffixe si la place est déjà occupée.

	`pris` : codes déjà attribués dans le même import, que la base ne connaît pas encore."""
	pris = pris or set()
	base = f"{racine}-{rang:02d}"
	candidat, n = base, 1
	while candidat in pris or frappe.db.exists("Contract Clause", candidat):
		n += 1
		candidat = f"{base}-{n}"
	return candidat
