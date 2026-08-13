.PHONY: status skills verify onboarding-status validate-imports chat-check chat-turn chat-feedback tools-list tools-check tools-smoke tool-run

DEPLOY_ROOT ?= ../marketplace-deploy
PLATFORM_ROOT ?= ../wb_assistant

status:
	python3 scripts/platform_status.py

onboarding-status:
	python3 scripts/onboarding_status.py

skills:
	python3 "$(DEPLOY_ROOT)/scripts/build_skill_registry.py" --platform-root "$(PLATFORM_ROOT)" --workspace .

verify: tools-check chat-check
	python3 "$(DEPLOY_ROOT)/scripts/verify_workspace.py" --platform-root "$(PLATFORM_ROOT)" --seller-workspace .

validate-imports:
	python3 scripts/validate_import_csv.py business/import-contracts/cost-versions.example.csv
	python3 scripts/validate_import_csv.py business/import-contracts/supplier-constraints.example.csv

chat-check:
	PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_*.py'

chat-turn:
	@test -n "$(SUBJECT)" -a -n "$(REQUEST)" -a -n "$(ANSWER)" -a -n "$(SOURCE_REF)" || (echo "Usage: make chat-turn SUBJECT='...' REQUEST=request.txt ANSWER=answer.txt SOURCE_REF=<stable-id>" >&2; exit 2)
	python3 scripts/business_chat.py turn --subject "$(SUBJECT)" --request-file "$(REQUEST)" --answer-file "$(ANSWER)" --source-ref "$(SOURCE_REF)"

chat-feedback:
	@test -n "$(THREAD)" -a -n "$(FEEDBACK)" -a -n "$(VERDICT)" -a -n "$(SOURCE_REF)" || (echo "Usage: make chat-feedback THREAD=<id> FEEDBACK=feedback.txt VERDICT=helpful|partly_helpful|not_helpful|incorrect SOURCE_REF=<stable-id> [TARGET_MESSAGE=<id>]" >&2; exit 2)
	python3 scripts/business_chat.py feedback --thread-id "$(THREAD)" --feedback-file "$(FEEDBACK)" --verdict "$(VERDICT)" --target-message-id "$(TARGET_MESSAGE)" --source-ref "$(SOURCE_REF)"

tools-list:
	python3 scripts/manage_tools.py list

tools-check:
	python3 scripts/manage_tools.py check

tool-run:
	@test -n "$(TOOL)" -a -n "$(INPUT)" || (echo "Usage: make tool-run TOOL=<tool-id> INPUT=<input.json>" >&2; exit 2)
	python3 scripts/manage_tools.py run "$(TOOL)" --input "$(INPUT)"

tools-smoke:
	python3 scripts/manage_tools.py smoke
