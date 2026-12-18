from typing import Any

import pytest
from httpx import AsyncClient, Response

API_PREFIX = "/api/v1"


def assert_error_envelope(data: dict[str, object], status_code: int, method: str) -> None:
    assert data["success"] is False
    assert data["statusCode"] == status_code
    assert data["method"] == method
    assert isinstance(data["timestamp"], str)
    assert isinstance(data["path"], str)
    assert isinstance(data["message"], str)
    assert isinstance(data["error"], str)
    meta = data["meta"]
    assert isinstance(meta, dict)
    assert isinstance(meta["requestId"], str)


def assert_success_envelope(data: dict[str, object], status_code: int, method: str) -> None:
    assert data["success"] is True
    assert data["statusCode"] == status_code
    assert data["method"] == method
    assert isinstance(data["timestamp"], str)
    assert isinstance(data["path"], str)
    meta = data["meta"]
    assert isinstance(meta, dict)
    assert isinstance(meta["requestId"], str)
    assert isinstance(meta["version"], str)
    assert isinstance(meta["duration"], int)


def payload(response: Response) -> Any:
    """Unwrap the success envelope: handlers return their payload under `data`."""
    return response.json()["data"]


@pytest.mark.e2e
class TestTasksCRUD:
    async def test_create_task(self, client: AsyncClient) -> None:
        response = await client.post(
            f"{API_PREFIX}/tasks",
            json={"title": "Test task", "description": "A test task", "priority": 3},
        )
        assert response.status_code == 201
        assert_success_envelope(response.json(), 201, "POST")
        data = payload(response)
        assert data["title"] == "Test task"
        assert data["description"] == "A test task"
        assert data["status"] == "PENDING"
        assert data["priority"] == 3
        assert "id" in data
        assert "createdAt" in data
        assert "updatedAt" in data
        assert "created_at" not in data

    async def test_list_tasks(self, client: AsyncClient) -> None:
        await client.post(f"{API_PREFIX}/tasks", json={"title": "Task for listing"})
        response = await client.get(f"{API_PREFIX}/tasks")
        assert response.status_code == 200
        for header in ("x-ratelimit-limit", "x-ratelimit-remaining"):
            assert response.headers[header].isdigit()
        assert float(response.headers["x-ratelimit-reset"]) > 0
        assert_success_envelope(response.json(), 200, "GET")
        data = payload(response)
        assert isinstance(data["data"], list)
        assert len(data["data"]) >= 1
        assert data["meta"]["total"] >= 1
        assert data["meta"]["page"] == 1
        assert data["meta"]["pageSize"] == 20

    async def test_list_tasks_paginates_results(self, client: AsyncClient) -> None:
        await client.post(f"{API_PREFIX}/tasks", json={"title": "First", "priority": 1})
        await client.post(f"{API_PREFIX}/tasks", json={"title": "Second", "priority": 2})

        response = await client.get(f"{API_PREFIX}/tasks?page=1&pageSize=1")
        assert response.status_code == 200
        data = payload(response)
        assert len(data["data"]) == 1
        assert data["meta"] == {"total": 2, "page": 1, "pageSize": 1}

    async def test_list_tasks_supports_status_and_priority_filters(self, client: AsyncClient) -> None:
        await client.post(
            f"{API_PREFIX}/tasks",
            json={"title": "Low pending", "priority": 1, "status": "PENDING"},
        )
        await client.post(
            f"{API_PREFIX}/tasks",
            json={"title": "High in progress", "priority": 5, "status": "IN_PROGRESS"},
        )

        response = await client.get(f"{API_PREFIX}/tasks?status=IN_PROGRESS&priority=5")
        assert response.status_code == 200
        data = payload(response)
        assert len(data["data"]) == 1
        assert data["data"][0]["status"] == "IN_PROGRESS"
        assert data["data"][0]["priority"] >= 5

    async def test_get_task(self, client: AsyncClient) -> None:
        create_resp = await client.post(f"{API_PREFIX}/tasks", json={"title": "Task to get"})
        task_id = payload(create_resp)["id"]

        response = await client.get(f"{API_PREFIX}/tasks/{task_id}")
        assert response.status_code == 200
        assert payload(response)["title"] == "Task to get"

    async def test_update_task(self, client: AsyncClient) -> None:
        create_resp = await client.post(f"{API_PREFIX}/tasks", json={"title": "Task to update"})
        task_id = payload(create_resp)["id"]

        response = await client.patch(
            f"{API_PREFIX}/tasks/{task_id}",
            json={"title": "Updated title", "status": "IN_PROGRESS"},
        )
        assert response.status_code == 200
        data = payload(response)
        assert data["title"] == "Updated title"
        assert data["status"] == "IN_PROGRESS"

    async def test_delete_task(self, client: AsyncClient) -> None:
        create_resp = await client.post(f"{API_PREFIX}/tasks", json={"title": "Task to delete"})
        task_id = payload(create_resp)["id"]

        response = await client.delete(f"{API_PREFIX}/tasks/{task_id}")
        assert response.status_code == 204

        get_resp = await client.get(f"{API_PREFIX}/tasks/{task_id}")
        assert get_resp.status_code == 404


@pytest.mark.e2e
class TestTasksValidation:
    async def test_create_task_empty_title_rejected(self, client: AsyncClient) -> None:
        response = await client.post(f"{API_PREFIX}/tasks", json={"title": ""})
        assert response.status_code == 422
        assert_error_envelope(response.json(), 422, "POST")

    async def test_create_task_missing_title_rejected(self, client: AsyncClient) -> None:
        response = await client.post(f"{API_PREFIX}/tasks", json={"description": "no title"})
        assert response.status_code == 422

    async def test_create_task_invalid_priority_rejected(self, client: AsyncClient) -> None:
        response = await client.post(f"{API_PREFIX}/tasks", json={"title": "Bad priority", "priority": 99})
        assert response.status_code == 422

    async def test_create_task_invalid_status_rejected(self, client: AsyncClient) -> None:
        response = await client.post(f"{API_PREFIX}/tasks", json={"title": "Bad status", "status": "INVALID"})
        assert response.status_code == 422


@pytest.mark.e2e
class TestTasksNotFound:
    async def test_get_nonexistent_task(self, client: AsyncClient) -> None:
        response = await client.get(f"{API_PREFIX}/tasks/nonexistent-id")
        assert response.status_code == 404
        assert_error_envelope(response.json(), 404, "GET")

    async def test_update_nonexistent_task(self, client: AsyncClient) -> None:
        response = await client.patch(f"{API_PREFIX}/tasks/nonexistent-id", json={"title": "nope"})
        assert response.status_code == 404

    async def test_delete_nonexistent_task(self, client: AsyncClient) -> None:
        response = await client.delete(f"{API_PREFIX}/tasks/nonexistent-id")
        assert response.status_code == 404


@pytest.mark.e2e
class TestTaskInputRules:
    @pytest.mark.parametrize(
        "body",
        [
            {"title": "   "},
            {"title": None},
            {"title": "a\u0000b"},
            {"title": "a", "unexpected": True},
            {"title": "a", "description": "x" * 2001},
        ],
    )
    async def test_invalid_body_returns_422(self, client: AsyncClient, body: dict[str, Any]) -> None:
        response = await client.post(f"{API_PREFIX}/tasks", json=body)
        assert response.status_code == 422
        assert_error_envelope(response.json(), 422, "POST")

    @pytest.mark.parametrize(
        ("body", "field"),
        [
            ({"title": ""}, "title"),
            ({"title": None}, "title"),
            ({"title": "a", "priority": 99}, "priority"),
            ({"title": "a", "status": "nope"}, "status"),
            ({"title": "a", "unexpected": True}, "unexpected"),
            ({"title": "a\u0000b"}, "title"),
            ([1], "body"),
        ],
    )
    async def test_validation_errors_map_fields_to_messages(
        self, client: AsyncClient, body: object, field: str
    ) -> None:
        response = await client.post(f"{API_PREFIX}/tasks", json=body)
        assert response.status_code == 422
        data = response.json()
        assert data["error"] == "ValidationError"
        assert list(data["errors"]) == [field]
        messages = data["errors"][field]
        assert messages
        assert all(isinstance(m, str) and m.endswith(".") and "Value error" not in m for m in messages)

    @pytest.mark.parametrize("query", ["page=0", "page=abc", "pageSize=0", "pageSize=101", "status=nope"])
    async def test_invalid_query_errors_name_the_parameter(self, client: AsyncClient, query: str) -> None:
        response = await client.get(f"{API_PREFIX}/tasks?{query}")
        assert response.status_code == 422
        data = response.json()
        assert data["error"] == "ValidationError"
        assert list(data["errors"]) == [query.split("=")[0]]

    async def test_malformed_json_returns_400(self, client: AsyncClient) -> None:
        response = await client.post(
            f"{API_PREFIX}/tasks", content='{"title":', headers={"content-type": "application/json"}
        )
        assert response.status_code == 400
        assert_error_envelope(response.json(), 400, "POST")

    async def test_unsupported_content_type_returns_415(self, client: AsyncClient) -> None:
        response = await client.post(f"{API_PREFIX}/tasks", content="title=a", headers={"content-type": "text/plain"})
        assert response.status_code == 415
        assert_error_envelope(response.json(), 415, "POST")

    async def test_patch_clears_description_and_keeps_other_fields(self, client: AsyncClient) -> None:
        created = payload(
            await client.post(f"{API_PREFIX}/tasks", json={"title": "Keep", "description": "gone", "priority": 4})
        )
        response = await client.patch(f"{API_PREFIX}/tasks/{created['id']}", json={"description": None})
        assert response.status_code == 200
        data = payload(response)
        assert data["description"] is None
        assert data["title"] == "Keep"
        assert data["priority"] == 4

    async def test_patch_rejects_null_for_required_fields(self, client: AsyncClient) -> None:
        created = payload(await client.post(f"{API_PREFIX}/tasks", json={"title": "Keep"}))
        response = await client.patch(f"{API_PREFIX}/tasks/{created['id']}", json={"title": None})
        assert response.status_code == 422

    async def test_null_character_in_task_id_returns_404(self, client: AsyncClient) -> None:
        response = await client.get(f"{API_PREFIX}/tasks/a%00b")
        assert response.status_code == 404
