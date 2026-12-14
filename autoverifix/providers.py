"""Stateless chat-completions adapter. No DSH integration or implicit endpoint."""
import http.client
import json
import os
from urllib.parse import urlsplit


class Chat:
    def __init__(self, endpoint, model, key="", review=True):
        url = urlsplit(endpoint)
        local = url.hostname in ("127.0.0.1", "localhost", "::1")
        if (not model or not url.hostname or url.username or url.password or url.query
                or url.fragment or not url.path or
                not (url.scheme == "https" or (local and url.scheme == "http"))):
            raise ValueError("Specify a full HTTPS chat-completions URL or a loopback HTTP URL and a model")
        self.url = url
        self.model = model
        self.key = key
        self.review = review
        self.usage = []

    @classmethod
    def configured(cls, stage, review=True):
        model = os.environ.get("AVF_" + stage + "_MODEL") or os.environ["AVF_MODEL"]
        return cls(os.environ["AVF_ENDPOINT"], model, os.getenv("AVF_API_KEY", ""), review)

    def __call__(self, prompt):
        connect = http.client.HTTPSConnection if self.url.scheme == "https" else http.client.HTTPConnection
        conn = connect(self.url.hostname, self.url.port, timeout=120)
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        body = {"model": self.model, "messages": [{"role": "user", "content": prompt}]}
        try:
            conn.request("POST", self.url.path, json.dumps(body).encode(), headers)
            response = conn.getresponse()
            if response.status != 200:
                raise RuntimeError(f"Model endpoint returned HTTP {response.status}")
            result = json.loads(response.read())
        finally:
            conn.close()
        reply = result["choices"][0]["message"]["content"]
        if not isinstance(reply, str) or not reply.strip():
            raise ValueError("Empty reply")
        self.usage.append(result.get("usage", {}))
        if self.review:
            print(reply)
            if input("Accept this reply for local processing and possible execution? [y/N] ").strip().lower() != "y":
                raise RuntimeError("Reply rejected")
        return reply
