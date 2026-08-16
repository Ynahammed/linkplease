import httpx
import logging
from typing import Dict, Any, Tuple
from app.config import settings

logger = logging.getLogger(__name__)


class PseudoGramClient:
    def __init__(self, base_url: str | None = None, api_key: str | None = None):
        self.base_url = (base_url or settings.PSEUDOGRAM_BASE_URL).rstrip("/")
        self.api_key = api_key or settings.PSEUDOGRAM_API_KEY

    def _get_headers(self, idempotency_key: str | None = None) -> Dict[str, str]:
        headers = {
            "X-API-Key": self.api_key,
            "Content-Type": "application/json",
        }
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    async def send_dm(
        self,
        recipient_user_id: str,
        message: str,
        comment_id: str,
        idempotency_key: str | None = None
    ) -> Tuple[int, Dict[str, Any], Dict[str, str]]:
        url = f"{self.base_url}/v1/dm/send"
        payload = {
            "recipient_user_id": recipient_user_id,
            "message": message,
            "comment_id": comment_id,
        }
        headers = self._get_headers(idempotency_key)

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.post(url, json=payload, headers=headers)
                try:
                    data = response.json()
                except Exception:
                    data = {"text": response.text}
                
                resp_headers = dict(response.headers)
                return response.status_code, data, resp_headers
            except httpx.RequestError as exc:
                logger.error(f"Network error sending DM to {recipient_user_id}: {exc}")
                return 500, {"error": "network_error", "detail": str(exc)}, {}

    async def get_dm_status(self, dm_id: str) -> Tuple[int, Dict[str, Any]]:
        url = f"{self.base_url}/v1/dm/{dm_id}"
        headers = self._get_headers()

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(url, headers=headers)
                try:
                    data = response.json()
                except Exception:
                    data = {"text": response.text}
                return response.status_code, data
            except httpx.RequestError as exc:
                logger.error(f"Network error checking status for DM {dm_id}: {exc}")
                return 500, {"error": "network_error", "detail": str(exc)}


dm_client = PseudoGramClient()
