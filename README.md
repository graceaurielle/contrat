### Contract Te

Application de gestion du cycle de vie contractuel (CLM). Elle s'installe **seule** ou aux côtés de
`due_diligence` : dans ce second cas elle en lit les dossiers clôturés pour éclairer le juriste,
sans jamais en dépendre ni modifier un seul de ses fichiers.

Documentation fonctionnelle : [`docs/`](docs/) — cycles de vie détaillés dans [`WORKFLOW.md`](WORKFLOW.md),
journal de livraison dans [`PROGRESS.md`](PROGRESS.md).

### Installation

You can install this app using the [bench](https://github.com/frappe/bench) CLI:

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch version-16
bench install-app contract_te
```

### Contributing

This app uses `pre-commit` for code formatting and linting. Please [install pre-commit](https://pre-commit.com/#installation) and enable it for this repository:

```bash
cd apps/contract_te
pre-commit install
```

Pre-commit is configured to use the following tools for checking and formatting your code:

- ruff
- eslint
- prettier
- pyupgrade

### License

mit
