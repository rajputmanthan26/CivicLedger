from flasgger import Swagger

SWAGGER_CONFIG = {
    "headers": [],
    "specs": [
        {
            "endpoint": "openapi_spec",
            "route": "/api/openapi.json",
            "rule_filter": lambda _rule: True,
            "model_filter": lambda _tag: True,
        }
    ],
    "static_url_path": "/flasgger_static",
    "swagger_ui": True,
    "specs_route": "/api/docs/",
    "uiversion": 3,
    "openapi": "3.0.3",
}

SWAGGER_TEMPLATE = {
    "openapi": "3.0.3",
    "info": {
        "title": "CivicLedger REST API",
        "version": "2.0.0",
        "description": (
            "Blockchain-Based Smart Complaint & Public Grievance Management System "
            "(Independent Indian E-Governance Academic Prototype)."
        ),
    },
    "components": {
        "securitySchemes": {
            "BearerAuth": {
                "type": "http",
                "scheme": "bearer",
                "bearerFormat": "JWT",
            }
        }
    },
    "paths": {
        "/api/health": {
            "get": {
                "tags": ["System"],
                "summary": "System health across DB, EVM node, and AI engine",
                "responses": {"200": {"description": "Health payload"}},
            }
        },
        "/api/system/integrations": {
            "get": {
                "tags": ["System"],
                "summary": "Live setup status for MySQL, EVM, AI Provider, IPFS, and SMTP",
                "responses": {"200": {"description": "Integration statuses"}},
            }
        },
        "/api/auth/register": {
            "post": {
                "tags": ["Auth"],
                "summary": "Register a citizen account",
                "responses": {"201": {"description": "User registered"}, "409": {"description": "Email exists"}},
            }
        },
        "/api/auth/login": {
            "post": {
                "tags": ["Auth"],
                "summary": "Authenticate and obtain JWT access & refresh tokens",
                "responses": {"200": {"description": "JWT tokens issued"}, "401": {"description": "Invalid credentials"}},
            }
        },
        "/api/complaints": {
            "get": {
                "tags": ["Complaints"],
                "summary": "List and search public or user-owned grievances",
                "responses": {"200": {"description": "Paginated complaints"}},
            },
            "post": {
                "tags": ["Complaints"],
                "summary": "Submit grievance with AI triage, evidence hashing, and EVM anchoring",
                "security": [{"BearerAuth": []}],
                "responses": {"201": {"description": "Complaint anchored on-chain"}},
            },
        },
        "/api/complaints/{identifier}": {
            "get": {
                "tags": ["Complaints"],
                "summary": "Get complaint dossier by ID or tracking code",
                "parameters": [{"name": "identifier", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Complaint dossier"}},
            }
        },
        "/api/complaints/{complaint_id}/status": {
            "patch": {
                "tags": ["Complaints"],
                "summary": "Update status & resolution proof on-chain (Officer/Admin)",
                "security": [{"BearerAuth": []}],
                "parameters": [{"name": "complaint_id", "in": "path", "required": True, "schema": {"type": "integer"}}],
                "responses": {"200": {"description": "Updated on-chain"}},
            }
        },
        "/api/complaints/{complaint_id}/verify": {
            "post": {
                "tags": ["Blockchain"],
                "summary": "Recompute Keccak-256 hash and verify against CivicLedger.sol",
                "parameters": [{"name": "complaint_id", "in": "path", "required": True, "schema": {"type": "integer"}}],
                "responses": {"200": {"description": "Integrity proof"}},
            }
        },
        "/api/ai/analyze": {
            "post": {
                "tags": ["AI"],
                "summary": "Classify grievance, suggest priority, summarize, and detect geo+text duplicates",
                "responses": {"200": {"description": "AI triage analysis"}},
            }
        },
        "/api/analytics/overview": {
            "get": {
                "tags": ["Analytics"],
                "summary": "Live SQL aggregations for KPIs, departments, and trends",
                "responses": {"200": {"description": "Analytics payload"}},
            }
        },
        "/api/blockchain/verify/{tracking_code}": {
            "get": {
                "tags": ["Blockchain"],
                "summary": "Public independent smart-contract verification by tracking code",
                "parameters": [{"name": "tracking_code", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Smart contract proof"}},
            }
        },
        "/api/v1/auth/register": {"post": {"tags": ["v1 Auth"], "summary": "Register citizen account + citizen profile", "responses": {"201": {"description": "Registered"}}}},
        "/api/v1/auth/login": {"post": {"tags": ["v1 Auth"], "summary": "Login and receive JWT access + refresh tokens", "responses": {"200": {"description": "Tokens issued"}}}},
        "/api/v1/auth/logout": {"post": {"tags": ["v1 Auth"], "summary": "Revoke active JWT JTI in DB blocklist", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Revoked"}}}},
        "/api/v1/auth/me": {"get": {"tags": ["v1 Auth"], "summary": "Fetch authenticated user & normalized profile", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "User record"}}}},
        "/api/v1/auth/refresh": {"post": {"tags": ["v1 Auth"], "summary": "Refresh JWT access token", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Refreshed"}}}},
        "/api/v1/auth/forgot-password": {"post": {"tags": ["v1 Auth"], "summary": "Audit-logged password reset request (honest SMTP state)", "responses": {"200": {"description": "Request processed"}}}},
        "/api/v1/citizen/dashboard": {"get": {"tags": ["v1 Citizen"], "summary": "Citizen summary KPIs & recent complaints", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Dashboard data"}}}},
        "/api/v1/citizen/profile": {"put": {"tags": ["v1 Citizen"], "summary": "Update citizen profile & preferences", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Updated"}}}},
        "/api/v1/citizen/complaints": {
            "get": {"tags": ["v1 Citizen"], "summary": "List citizen-owned complaints", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Paginated list"}}},
            "post": {"tags": ["v1 Citizen"], "summary": "File new complaint", "security": [{"BearerAuth": []}], "responses": {"201": {"description": "Created"}}},
        },
        "/api/v1/citizen/complaints/{id}": {"get": {"tags": ["v1 Citizen"], "summary": "Fetch owned complaint dossier", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Dossier"}}}},
        "/api/v1/citizen/complaints/{id}/feedback": {"post": {"tags": ["v1 Citizen"], "summary": "Submit resolution rating & feedback", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Feedback saved"}}}},
        "/api/v1/citizen/complaints/{id}/reopen": {"post": {"tags": ["v1 Citizen"], "summary": "Reopen complaint on-chain", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Reopened"}}}},
        "/api/v1/public/track/{complaint_id}": {"get": {"tags": ["v1 Public QR"], "summary": "Read-only public status tracking (no PII)", "responses": {"200": {"description": "Public status"}}}},
        "/api/v1/public/verify/{complaint_id}": {"get": {"tags": ["v1 Public QR"], "summary": "Read-only public QR hash & blockchain verification (no PII)", "responses": {"200": {"description": "Integrity result"}}}},
        "/api/v1/public/qr/{tracking_code}.svg": {"get": {"tags": ["v1 Public QR"], "summary": "Generate SVG QR code pointing to /public/verify", "responses": {"200": {"description": "SVG image"}}}},
        "/api/v1/officer/dashboard": {"get": {"tags": ["v1 Officer"], "summary": "Officer KPIs & assigned cases", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Dashboard"}}}},
        "/api/v1/officer/complaints": {"get": {"tags": ["v1 Officer"], "summary": "Officer assigned & department cases", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Cases"}}}},
        "/api/v1/officer/complaints/{id}/accept": {"post": {"tags": ["v1 Officer"], "summary": "Accept assignment on-chain", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Accepted"}}}},
        "/api/v1/officer/complaints/{id}/reject": {"post": {"tags": ["v1 Officer"], "summary": "Reject assignment on-chain", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Rejected"}}}},
        "/api/v1/officer/complaints/{id}/status": {"put": {"tags": ["v1 Officer"], "summary": "Update workflow status on-chain", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Updated"}}}},
        "/api/v1/officer/complaints/{id}/evidence": {"post": {"tags": ["v1 Officer"], "summary": "Upload before/after/resolution evidence", "security": [{"BearerAuth": []}], "responses": {"201": {"description": "Uploaded"}}}},
        "/api/v1/admin/dashboard": {"get": {"tags": ["v1 Admin"], "summary": "Admin KPI overview", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Dashboard"}}}},
        "/api/v1/admin/users": {"get": {"tags": ["v1 Admin"], "summary": "List users", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Users"}}}},
        "/api/v1/admin/officers": {"post": {"tags": ["v1 Admin"], "summary": "Create department officer account", "security": [{"BearerAuth": []}], "responses": {"201": {"description": "Officer created"}}}},
        "/api/v1/admin/users/{id}": {"put": {"tags": ["v1 Admin"], "summary": "Update user role/status/dept", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Updated"}}}},
        "/api/v1/admin/departments": {
            "get": {"tags": ["v1 Admin"], "summary": "List departments", "responses": {"200": {"description": "Departments"}}},
            "post": {"tags": ["v1 Admin"], "summary": "Create department", "security": [{"BearerAuth": []}], "responses": {"201": {"description": "Created"}}},
        },
        "/api/v1/admin/departments/{id}": {"put": {"tags": ["v1 Admin"], "summary": "Update department", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Updated"}}}},
        "/api/v1/admin/complaints": {"get": {"tags": ["v1 Admin"], "summary": "Admin complaint monitor list", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Complaints"}}}},
        "/api/v1/admin/complaints/{id}/assign": {"post": {"tags": ["v1 Admin"], "summary": "Assign complaint to dept/officer", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Assigned"}}}},
        "/api/v1/admin/analytics": {"get": {"tags": ["v1 Admin"], "summary": "Filtered Recharts analytics payload", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Analytics"}}}},
        "/api/v1/admin/analytics/report.pdf": {"get": {"tags": ["v1 Admin"], "summary": "Download filtered PDF analytics report", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "PDF file"}}}},
        "/api/v1/admin/audit-logs": {"get": {"tags": ["v1 Admin"], "summary": "Security audit logs", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Logs"}}}},
        "/api/v1/admin/escalations": {"get": {"tags": ["v1 Admin"], "summary": "SLA escalation records", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Escalations"}}}},
        "/api/v1/blockchain/network": {"get": {"tags": ["v1 Blockchain"], "summary": "EVM node & contract status", "responses": {"200": {"description": "Network status"}}}},
        "/api/v1/blockchain/verify/{complaint_id}": {"get": {"tags": ["v1 Blockchain"], "summary": "Verify complaint hash integrity", "responses": {"200": {"description": "Verification"}}}},
        "/api/v1/blockchain/history/{complaint_id}": {"get": {"tags": ["v1 Blockchain"], "summary": "On-chain & DB transaction history", "responses": {"200": {"description": "History"}}}},
        "/api/v1/blockchain/transaction/{transaction_hash}": {"get": {"tags": ["v1 Blockchain"], "summary": "Inspect anchored EVM tx", "responses": {"200": {"description": "Transaction"}}}},
        "/api/v1/blockchain/retry/{complaint_id}": {"post": {"tags": ["v1 Blockchain"], "summary": "Retry outbox submission", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Retried"}}}},
        "/api/v1/maps/complaints": {"get": {"tags": ["v1 Maps"], "summary": "Filtered public complaint markers", "responses": {"200": {"description": "Markers"}}}},
        "/api/v1/maps/heatmap": {"get": {"tags": ["v1 Maps"], "summary": "Aggregated geo heatmap zones", "responses": {"200": {"description": "Heatmap"}}}},
        "/api/v1/notifications": {"get": {"tags": ["v1 Notifications"], "summary": "User notifications", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Notifications"}}}},
        "/api/v1/notifications/{id}/read": {"put": {"tags": ["v1 Notifications"], "summary": "Mark notification read", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "Read"}}}},
        "/api/v1/notifications/read-all": {"put": {"tags": ["v1 Notifications"], "summary": "Mark all notifications read", "security": [{"BearerAuth": []}], "responses": {"200": {"description": "All read"}}}},
    },
}


def init_swagger(app):
    app.config["SWAGGER"] = {
        "title": "CivicLedger REST API",
        "uiversion": 3,
        "openapi": "3.0.3",
    }
    return Swagger(app, config=SWAGGER_CONFIG, template=SWAGGER_TEMPLATE)
