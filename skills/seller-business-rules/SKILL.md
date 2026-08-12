---
name: seller-business-rules
description: Apply this seller's confirmed business constraints, approval policy, product positioning, and operating rules when marketplace analysis or recommendations depend on owner-specific context. Use only inside this seller workspace after verifying tenant, account, validity, and source references.
---

# Apply Seller Business Rules

1. Verify tenant, account and workspace path.
2. Read only the business files required for the task.
3. Treat `draft` and null fields as unavailable, not as defaults.
4. Use Data Platform for observed business facts and metrics.
5. Cite the workspace file and effective version for every applied rule.
6. Never expose secrets, personal data or full private documents.
7. Require explicit approval for actions listed in `action-policy.yaml`.
