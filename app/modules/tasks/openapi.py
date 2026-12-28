"""Examples for the generated OpenAPI document."""

_TASK = {
    "title": "Plan the release",
    "description": "Review the checklist",
    "priority": 3,
    "status": "PENDING",
}
_TASK_PATH = "/api/v1/tasks"
_TIMESTAMP = "2026-03-10T14:25:30.123Z"

CREATE_TASK_EXAMPLES = {
    "requestBody": {"content": {"application/json": {"example": _TASK}}},
    "responses": {
        "201": {
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "statusCode": 201,
                        "timestamp": _TIMESTAMP,
                        "path": _TASK_PATH,
                        "method": "POST",
                        "data": {
                            **_TASK,
                            "id": "6373baef-5f23-485b-baa4-ade99010a1e4",
                            "createdAt": _TIMESTAMP,
                            "updatedAt": _TIMESTAMP,
                        },
                        "meta": {"requestId": "1c657bbc-88d3-494e-8544-84fdb70c5eac", "version": "1", "duration": 12},
                    },
                },
            },
        },
        "422": {
            "content": {
                "application/json": {
                    "example": {
                        "success": False,
                        "statusCode": 422,
                        "timestamp": _TIMESTAMP,
                        "path": _TASK_PATH,
                        "method": "POST",
                        "message": "Validation failed",
                        "error": "ValidationError",
                        "errors": {"title": ["String should have at least 1 character."]},
                        "meta": {"requestId": "9101810f-e73d-4f9b-8e3e-774f13030c38"},
                    },
                },
            },
        },
    },
}
