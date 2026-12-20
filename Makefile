# Homelab control — thin wrappers around the commands we actually use.
# Run from the repo root, e.g. `make deploy`, `make check`, `make help`.

# Ansible lives in configure/. This repo sits on a WSL /mnt/c mount (world-
# writable), so Ansible ignores ansible.cfg unless we point at it explicitly.
ANSIBLE_DIR := configure
CFG         := ANSIBLE_CONFIG=$(CURDIR)/$(ANSIBLE_DIR)/ansible.cfg
PYTHON      ?= python3

# Which node(s) to act on. Override: `make deploy LIMIT=compute` or LIMIT=all
LIMIT ?= edge

# Extra ansible-playbook arguments, e.g. EXTRA="-e ansible_host=<other-address>"
EXTRA ?=

.DEFAULT_GOAL := help
.PHONY: help deps bootstrap deploy check syntax test tofu-check compose-check validate ping edit switch switch-check

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-13s\033[0m %s\n", $$1, $$2}'

deps: ## Install Ansible collections from requirements.yml
	cd $(ANSIBLE_DIR) && $(CFG) ansible-galaxy collection install -r requirements.yml

deploy: ## Converge the lab (default LIMIT=edge)
	cd $(ANSIBLE_DIR) && $(CFG) ansible-playbook site.yml --limit $(LIMIT) $(EXTRA)

bootstrap: ## First run on any new host, then make deploy. Asks the sudo password once (press Enter on the VPS)
	cd $(ANSIBLE_DIR) && $(CFG) ansible-playbook bootstrap.yml --limit $(LIMIT) -K $(EXTRA)

check: ## Dry-run: show what would change, change nothing
	cd $(ANSIBLE_DIR) && $(CFG) ansible-playbook site.yml --limit $(LIMIT) --check --diff $(EXTRA)

syntax: ## Validate the playbook/roles parse
	cd $(ANSIBLE_DIR) && $(CFG) ansible-playbook site.yml --syntax-check && $(CFG) ansible-playbook bootstrap.yml --syntax-check

test: ## Run all offline test suites
	@set -e; for dir in tests bootstrap configure/roles/*/tests; do \
		echo "==> $$dir"; \
		$(PYTHON) -m unittest discover -s "$$dir"; \
	done

tofu-check: ## Check OpenTofu formatting and validate all configurations
	tofu fmt -check -recursive provision
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	mkdir -p "$$tmp/cache"; \
	for f in $$(find provision -name main.tf | sort); do \
		d=$$(dirname "$$f"); \
		data=$$(mktemp -d "$$tmp/data.XXXXXX"); \
		echo "==> $$d"; \
		TF_PLUGIN_CACHE_DIR="$$tmp/cache" TF_DATA_DIR="$$data" \
			tofu -chdir="$$d" init -backend=false -input=false -lockfile=readonly >/dev/null; \
		TF_DATA_DIR="$$data" tofu -chdir="$$d" validate; \
	done

compose-check: ## Parse all Docker Compose files with dummy values
	@set -e; \
	export HOMELAB_DOMAIN=example.invalid PG_PASS=dummy AUTHENTIK_SECRET_KEY=dummy \
		DB_PASSWORD=dummy CF_API_TOKEN=dummy CLOUDFLARE_API_TOKEN=dummy \
		HOMEPAGE_VAR_NTFY=dummy INIT_PASSWORD=dummy OAUTH_OIDC_CLIENT_SECRET=dummy; \
	for f in apps/*/*/compose.yaml; do \
		echo "==> $$f"; \
		docker compose --env-file /dev/null -f "$$f" config -q --no-env-resolution; \
	done

validate: test syntax tofu-check compose-check ## Run the same checks as CI (needs pexpect and PyYAML for Python, tofu, docker and internet)

ping: ## Check Ansible can reach the node(s)
	cd $(ANSIBLE_DIR) && $(CFG) ansible $(LIMIT) -m ping

edit: ## Edit a SOPS secret: make edit FILE=secrets/edge-caddy.sops.env
	@test -n "$(FILE)" || { echo "Usage: make edit FILE=secrets/<name>.sops.env"; exit 1; }
	sops edit $(FILE)

switch-check: ## Show how the switch differs from configure/group_vars/switch.yml (needs SWITCH_USER, SWITCH_PASS)
	scripts/switch/apply.py --check

switch: ## Bring the switch to configure/group_vars/switch.yml (needs SWITCH_USER, SWITCH_PASS)
	scripts/switch/apply.py
