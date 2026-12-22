"""SSRF-protected Webpage Reader for reading pasted URLs cleanly."""

import asyncio
import html
import ipaddress
import re
import socket
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlparse

import httpx


class SSRFGuardError(ValueError):
    """Raised when a URL points to a disallowed scheme or non-public IP address."""


def _validate_public_url(url: str) -> str:
    raw = (url or "").strip()
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise SSRFGuardError("Apenas URLs públicas http:// ou https:// são permitidas.")

    hostname = parsed.hostname.strip().lower()
    if hostname in ("localhost", "localhost.localdomain") or hostname.endswith(".local"):
        raise SSRFGuardError(f"Host interno bloqueado por proteção SSRF: {hostname}")

    try:
        infos = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SSRFGuardError(f"Não foi possível resolver o domínio '{hostname}': {exc}") from exc

    if not infos:
        raise SSRFGuardError(f"Nenhum endereço resolvido para '{hostname}'.")

    for info in infos:
        ip_str = info[4][0]
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise SSRFGuardError(f"Endereço IP não público bloqueado ({ip_str}).")

    return raw


class _CleanHTMLTextExtractor(HTMLParser):
    """Extracts title, meta description, and clean readable text while skipping noise tags."""

    SKIP_TAGS = {"script", "style", "noscript", "svg", "iframe"}
    BLOCK_TAGS = {"p", "div", "section", "article", "h1", "h2", "h3", "h4", "li", "tr", "br"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: list[str] = []
        self.description: str = ""
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS:
            self._skip_depth += 1
            return
        if t == "title":
            self._in_title = True
        elif t == "meta":
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            if attr_map.get("name", "").lower() == "description" and attr_map.get("content"):
                self.description = html.unescape(attr_map["content"]).strip()
        elif t in self.BLOCK_TAGS and self._skip_depth == 0:
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if t == "title":
            self._in_title = False
        elif t in self.BLOCK_TAGS and self._skip_depth == 0:
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.title_parts.append(data)
        else:
            self.text_parts.append(data)


async def fetch_webpage_clean(url: str, max_chars: int = 12000) -> dict[str, Any]:
    """Fetches a public webpage safely and extracts clean readable text."""
    try:
        validated_url = await asyncio.to_thread(_validate_public_url, url)
    except SSRFGuardError as exc:
        return {"ok": False, "url": url, "error": str(exc)}

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    }

    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True, headers=headers) as client:
            resp = await client.get(validated_url)
            final_url = str(resp.url)
            if final_url != validated_url:
                await asyncio.to_thread(_validate_public_url, final_url)

            if resp.status_code >= 400:
                return {
                    "ok": False,
                    "url": validated_url,
                    "final_url": final_url,
                    "status_code": resp.status_code,
                    "error": (
                        f"O site retornou HTTP {resp.status_code} (possível proteção anti-bot/Cloudflare). "
                        "Use a tool nativa `web_search` para pesquisar e ler o conteúdo indexado desta página/assunto."
                    ),
                }

            ctype = (resp.headers.get("content-type") or "").lower()
            raw_body = resp.text
            if "html" not in ctype and "<html" not in raw_body[:500].lower():
                clean_text = re.sub(r"\n{3,}", "\n\n", raw_body).strip()[:max_chars]
                return {
                    "ok": True,
                    "url": validated_url,
                    "final_url": final_url,
                    "status_code": resp.status_code,
                    "title": "",
                    "description": "",
                    "content": clean_text,
                    "chars": len(clean_text),
                }

            parser = _CleanHTMLTextExtractor()
            parser.feed(raw_body)
            title = html.unescape("".join(parser.title_parts)).strip()
            raw_text = html.unescape("".join(parser.text_parts))
            lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw_text.splitlines()]
            compact = "\n".join(ln for ln in lines if ln)
            compact = compact[:max_chars]

            return {
                "ok": True,
                "url": validated_url,
                "final_url": final_url,
                "status_code": resp.status_code,
                "title": title,
                "description": parser.description,
                "content": compact,
                "chars": len(compact),
            }
    except SSRFGuardError as exc:
        return {"ok": False, "url": url, "error": str(exc)}
    except Exception as exc:
        return {
            "ok": False,
            "url": url,
            "error": f"Falha ao acessar URL ({exc}). Tente usar `web_search` para buscar informações desta página.",
        }
