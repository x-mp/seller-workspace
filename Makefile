.PHONY: status skills verify validate-imports tools-list tools-check tools-smoke tool-run

DEPLOY_ROOT ?= ../marketplace-deploy
PLATFORM_ROOT ?= ../wb_assistant

status:
	python3 scripts/platform_status.py

skills:
	python3 "$(DEPLOY_ROOT)/scripts/build_skill_registry.py" --platform-root "$(PLATFORM_ROOT)" --workspace .

verify: tools-check
	python3 "$(DEPLOY_ROOT)/scripts/verify_workspace.py" --platform-root "$(PLATFORM_ROOT)" --seller-workspace .

validate-imports:
	python3 scripts/validate_import_csv.py business/import-contracts/cost-versions.example.csv
	python3 scripts/validate_import_csv.py business/import-contracts/supplier-constraints.example.csv

tools-list:
	python3 scripts/manage_tools.py list

tools-check:
	python3 scripts/manage_tools.py check

tool-run:
	@test -n "$(TOOL)" -a -n "$(INPUT)" || (echo "Usage: make tool-run TOOL=<tool-id> INPUT=<input.json>" >&2; exit 2)
	python3 scripts/manage_tools.py run "$(TOOL)" --input "$(INPUT)"

tools-smoke:
	python3 scripts/manage_tools.py smoke
