app_name = "contract_te"
app_title = "Contract Te"
app_publisher = "grace "
app_description = "appli de gestion des contrats en rapport avec la due_diligence"
app_email = "gatse@amoaman.com"
app_license = "mit"

# Fixtures — exportées/importées via bench migrate
# Phase 1 : référentiels (catégories, données, réglementations, questionnaire,
#           types d'incident, règle d'exemple)
# Phase 2 : rôles applicatifs CT, workflows natifs, notifications par rôle
# Phase 3 : intégration due_diligence — Custom Field sur DD Request (due_diligence reste en
#           lecture seule, cf. CLAUDE.md), mapping catégorie -> DD Type, bibliothèque de clauses
# Phase 4 : moteur de criticité — barème paramétrable (Contract Criticality Rule) + seuils/UEMOA
#           (Contract Criticality Settings, Single)
# NB : les rôles DD ne sont JAMAIS réexportés ni modifiés (filtre limité aux rôles CT).
fixtures = [
	{"dt": "Role", "filters": [["name", "in", [
		"CT Demandeur Métier", "CT Juriste Senior", "CT Manager Juridique", "CT Contract Manager",
	]]]},
	{"dt": "Contract Category", "filters": []},
	{"dt": "Contract Data Category", "filters": []},
	{"dt": "Contract Regulation", "filters": []},
	{"dt": "Contract Qualification Field", "filters": []},
	{"dt": "Contract Incident Type", "filters": []},
	{"dt": "Contract Rule", "filters": []},
	{"dt": "Contract Criticality Rule", "filters": []},
	{"dt": "Contract Criticality Settings"},
	{"dt": "Contract Clause", "filters": []},
	{"dt": "Contract DD Mapping", "filters": []},
	# Workflow State / Workflow Action Master AVANT Workflow : les lignes d'un Workflow pointent
	# vers ces deux DocTypes par Link (Workflow Document State.state, Workflow Transition.action).
	# Sans les enregistrements cibles, le Desk affiche « Workflow State ... not found » sur la fiche.
	{"dt": "Workflow State", "filters": [["workflow_state_name", "in", [
		"Brouillon", "Soumise au Juridique", "En cours d'analyse",
		"Informations complémentaires demandées", "En Due Diligence", "En rédaction",
		"En validation", "À signer", "Signée", "Clôturée", "Rejetée",
		"En préparation", "En cours d'exécution", "Suspendu", "En renouvellement",
		"Résilié", "Expiré", "Archivé",
	]]]},
	{"dt": "Workflow Action Master", "filters": [["workflow_action_name", "in", [
		"Soumettre au juridique", "Prendre en charge",
		"Demander des informations complémentaires", "Compléter et renvoyer au juriste",
		"Déclencher la Due Diligence", "Due Diligence clôturée — passer en rédaction",
		"Passer en rédaction", "Rejeter la demande", "Transmettre pour validation",
		"Transmettre à la signature", "Marquer comme signée", "Clôturer la demande",
		"Activer le contrat", "Suspendre", "Reprendre", "Mettre en renouvellement",
		"Reconduire", "Résilier", "Constater l'expiration", "Archiver",
	]]]},
	{"dt": "Workflow", "filters": [["name", "in", [
		"Contract Request Workflow", "Contract Lifecycle Workflow",
	]]]},
	{"dt": "Notification", "filters": [["name", "like", "CT -%"]]},
	{"dt": "Custom Field", "filters": [["name", "in", [
		"DD Request-sb_contract_te", "DD Request-contrat_lie", "DD Request-source_module",
		"DD Request-cb_contract_te", "DD Request-tiers", "DD Request-contexte_contractuel",
	]]]},
]

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# Tuile d'application sur l'écran /apps : au clic, redirige vers le workspace « Contract Te »
# (route Desk /app/contract-te dérivée du nom du Workspace). La visibilité est filtrée par rôle.
add_to_apps_screen = [
	{
		"name": "contract_te",
		"logo": "/assets/contract_te/images/logo.svg",
		"title": "Gestion Contractuelle",
		"route": "/app/contract-te",
		"has_permission": "contract_te.apps_screen.has_app_permission",
	}
]

# Portail web (Phase 7)
# ------------------
# Intégration à sens unique dans le portail due_diligence (et tout portail partageant le design
# system) : injecte l'entrée « Contrats » dans nav_items, sans modifier aucun fichier due_diligence.
update_website_context = "contract_te.website.inject_contract_nav"

# Phase 8 — atterrissage après la connexion partagée /vconnexion : un porteur de rôle CT sans rôle
# due_diligence arrivait dans le Desk, faute d'être connu du routeur de due_diligence. L'enveloppe
# est posée ici plutôt que dans due_diligence, qui reste en lecture seule (cf. le module ciblé).
before_request = ["contract_te.integrations.due_diligence.install_landing_page_patch"]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/contract_te/css/contract_te.css"
# app_include_js = "/assets/contract_te/js/contract_te.js"

# include js, css files in header of web template
# web_include_css = "/assets/contract_te/css/contract_te.css"
# web_include_js = "/assets/contract_te/js/contract_te.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "contract_te/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "contract_te/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "contract_te.utils.jinja_methods",
# 	"filters": "contract_te.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "contract_te.install.before_install"
# after_install = "contract_te.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "contract_te.uninstall.before_uninstall"
# after_uninstall = "contract_te.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "contract_te.utils.before_app_install"
# after_app_install = "contract_te.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "contract_te.utils.before_app_uninstall"
# after_app_uninstall = "contract_te.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "contract_te.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

permission_query_conditions = {
	"Contract Request": "contract_te.contract_te.permissions.contract_request_query",
	"Contract": "contract_te.contract_te.permissions.contract_query",
	"Contract Approval": "contract_te.contract_te.permissions.contract_approval_query",
}
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	"DD Request": {
		"on_update_after_submit": "contract_te.integrations.due_diligence.on_dd_updated",
		"on_submit": "contract_te.integrations.due_diligence.on_dd_updated",
	},
	# Phase 5 — moteur de risques : évaluation à la création du contrat et à chaque incident.
	# (Le déclencheur « Mise à jour DD » est câblé côté intégration, cf. _relancer_moteur_risques.)
	# Phase 6 — génération automatique des échéances depuis les dates du contrat (idempotent).
	"Contract": {
		"after_insert": [
			"contract_te.contract_te.risk_engine.on_contract_created",
			"contract_te.contract_te.deadline_engine.on_contract_saved",
		],
		"on_update": "contract_te.contract_te.deadline_engine.on_contract_saved",
		"on_update_after_submit": "contract_te.contract_te.deadline_engine.on_contract_saved",
	},
	"Contract Incident": {
		"after_insert": "contract_te.contract_te.risk_engine.on_incident",
	},
	# Phase 6 — obligations récurrentes : occurrence suivante générée à l'exécution.
	"Contract Obligation": {
		"on_update": "contract_te.contract_te.deadline_engine.on_obligation_updated",
	},
}

# Scheduled Tasks
# ---------------
# Phase 6 — moteur d'échéances & obligations (alertes anticipées, retards, récurrence).
scheduler_events = {
	"daily": [
		"contract_te.contract_te.deadline_engine.run_daily",
	],
}

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"contract_te.tasks.all"
# 	],
# 	"daily": [
# 		"contract_te.tasks.daily"
# 	],
# 	"hourly": [
# 		"contract_te.tasks.hourly"
# 	],
# 	"weekly": [
# 		"contract_te.tasks.weekly"
# 	],
# 	"monthly": [
# 		"contract_te.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "contract_te.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "contract_te.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "contract_te.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "contract_te.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["contract_te.utils.before_request"]
# after_request = ["contract_te.utils.after_request"]

# Job Events
# ----------
# before_job = ["contract_te.utils.before_job"]
# after_job = ["contract_te.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"contract_te.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

