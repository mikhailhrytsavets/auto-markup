from httpx import AsyncClient


class TrackerClient:
    def __init__(self, base_url: str, token: str, org_id: str) -> None:
        self._base_url = base_url
        self._token = token
        self._org_id = org_id
        self._client = AsyncClient(
            base_url=self._base_url,
            headers={
                "Authorization": f"OAuth {self._token}",
                "X-Org-Id": self._org_id,
            },
        )

    async def create_comment(self, issue_id: str, text: str) -> None:
        response = await self._client.post(f"/v2/issues/{issue_id}/comments", json={"text": text})
        response.raise_for_status()
