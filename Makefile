.PHONY: status skills verify validate-imports

DEPLOY_ROOT ?= ../marketplace-deploy
PLATFORM_ROOT ?= ../wb_assistant

status:
	python3 scripts/platform_status.py

skills:
	python3 "$(DEPLOY_ROOT)/scripts/build_skill_registry.py" --platform-root "$(PLATFORM_ROOT)" --workspace .

verify:
	python3 "$(DEPLOY_ROOT)/scripts/verify_workspace.py" --platform-root "$(PLATFORM_ROOT)" --seller-workspace .

validate-imports:
	python3 scripts/validate_import_csv.py business/import-contracts/cost-versions.example.csv
	python3 scripts/validate_import_csv.py business/import-contracts/supplier-constraints.example.csv
