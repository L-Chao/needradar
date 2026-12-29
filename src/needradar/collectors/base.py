import time
from dataclasses import dataclass, field

import httpx
from pydantic import AwareDatetime, BaseModel, Field

from ..topics import Source


class Post(BaseModel):
    source: Source
    external_id: str = Field(pattern=r"^[1-9][0-9]*$")
    url: str
    title: str = Field(min_length=1)
    body: str
    created: AwareDatetime
    author: str | None


@dataclass
class Result:
    status: str
    posts: list[Post] = field(default_factory=list)
    skipped: int = 0


def request(client, url, params, headers=None):
    for attempt in range(3):
        try:
            response = client.get(url, params=params, headers=headers, follow_redirects=False)
        except httpx.TransportError as exc:
            if attempt == 2:
                return Result(
                    "timeout" if isinstance(exc, httpx.TimeoutException) else "network_error"
                )
        else:
            if response.status_code != 200 and "retry-after" in response.headers:
                return Result("rate_limited")
            if response.status_code in (403, 429):
                return Result(
                    "rate_limited"
                    if response.status_code == 429
                    or response.headers.get("x-ratelimit-remaining") == "0"
                    or "rate limit" in response.text.lower()
                    else "forbidden"
                )
            if response.status_code == 200:
                return response.json()
            if response.status_code not in (408, 500, 502, 503, 504) or attempt == 2:
                return Result(f"http_{response.status_code}")
        time.sleep(0.5 * 2**attempt)
