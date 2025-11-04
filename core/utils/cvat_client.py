from httpx import AsyncClient


class CvatClient:
    def __init__(self, base_url: str, token: str) -> None:
        self._base_url = base_url
        self._token = token
        self._client = AsyncClient(base_url=self._base_url, headers={"Authorization": f"Token {self._token}"})

    async def get_job(self, job_id: int) -> dict:
        response = await self._client.get(f"/api/jobs/{job_id}")
        response.raise_for_status()
        return response.json()

    async def get_jobs(self, **kwargs) -> list[dict]:
        response = await self._client.get("/api/jobs", params=kwargs)
        response.raise_for_status()
        return response.json()

    async def update_job(self, job_id: int, data: dict) -> dict:
        response = await self._client.patch(f"/api/jobs/{job_id}", json=data)
        response.raise_for_status()
        return response.json()

    async def get_issues(self, job_id: int) -> list[dict]:
        response = await self._client.get(f"/api/issues?job_id={job_id}")
        response.raise_for_status()
        return response.json()
