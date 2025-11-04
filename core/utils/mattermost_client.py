from httpx import AsyncClient


class MattermostClient:
    def __init__(self, base_url: str, token: str) -> None:
        self._base_url = base_url
        self._token = token
        self._client = AsyncClient(
            base_url=self._base_url,
            headers={"Authorization": f"Bearer {self._token}"},
        )

    async def post_message(self, channel_id: str, message: str) -> None:
        response = await self._client.post("/api/v4/posts", json={"channel_id": channel_id, "message": message})
        response.raise_for_status()
