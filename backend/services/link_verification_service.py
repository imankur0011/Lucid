"""
Comprehensive External Link Health Verification & Audit Service for Lucid.

Validates URLs against Indian financial portals, NSE/BSE stock exchanges, and SEBI regulatory sites.
Detects HTTP status codes, redirects, soft-404 error states, and access-restricted resources.
Provides structured link metadata and automated fallback suggestions.
"""

import time
import ssl
import re
import socket
import ipaddress
import logging
from urllib.parse import urlparse, urljoin
from enum import Enum
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone
from dataclasses import dataclass, asdict

import certifi
import requests

logger = logging.getLogger(__name__)


class LinkStatus(str, Enum):
    """Verification status codes describing the accessibility and integrity of an external URL."""
    VERIFIED = "VERIFIED"
    REDIRECTED_AND_VERIFIED = "REDIRECTED_AND_VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    BROKEN = "BROKEN"
    ACCESS_RESTRICTED = "ACCESS_RESTRICTED"
    MISMATCHED_RESOURCE = "MISMATCHED_RESOURCE"
    EXPIRED = "EXPIRED"
    PENDING_VERIFICATION = "PENDING_VERIFICATION"


class ResourceType(str, Enum):
    """Content type categories assigned to verified external reference links."""
    HTML_PAGE = "HTML_PAGE"
    PDF_DOCUMENT = "PDF_DOCUMENT"
    EXCHANGE_ANNOUNCEMENTS_PORTAL = "EXCHANGE_ANNOUNCEMENTS_PORTAL"
    REGULATORY_FILING = "REGULATORY_FILING"
    CSV_DATA_FEED = "CSV_DATA_FEED"
    UNKNOWN = "UNKNOWN"


@dataclass
class LinkMetadata:
    """Cached verification result, HTTP details, fallback link, and status metadata for a URL."""
    url: str
    status: LinkStatus
    http_status_code: Optional[int] = None
    final_url: Optional[str] = None
    resource_type: ResourceType = ResourceType.UNKNOWN
    content_type: Optional[str] = None
    response_time_ms: Optional[float] = None
    last_verified_at: Optional[str] = None
    error_message: Optional[str] = None
    is_access_restricted: bool = False
    fallback_url: Optional[str] = None
    display_label: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize this link metadata record to a JSON-safe dict with enum values converted to strings."""
        d = asdict(self)
        d["status"] = self.status.value
        d["resource_type"] = self.resource_type.value
        return d


class LinkVerificationService:
    """
    Production-grade URL verification engine with rate-limit friendly caching,
    soft-404 detection, and resilient exchange fallback resolution.
    """

    def __init__(self, cache_ttl_seconds: int = 3600):
        """Configure the verification cache TTL, verified TLS context, and desktop browser headers."""
        self.cache_ttl = cache_ttl_seconds
        self._cache: Dict[str, Dict[str, Any]] = {}

        # Verified TLS context with hostname verification and CA validation enabled
        try:
            import certifi
            self.ssl_context = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            self.ssl_context = ssl.create_default_context()
        self.ssl_context.check_hostname = True
        self.ssl_context.verify_mode = ssl.CERT_REQUIRED

        # High-reputation desktop User-Agent to avoid generic anti-crawler blocks
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }

    def _determine_resource_type(self, url: str, content_type: Optional[str]) -> ResourceType:
        """Classify a URL and HTTP content type into PDF, CSV, exchange portal, regulatory filing, or HTML page."""
        clean_url = (url or "").lower()
        ct = (content_type or "").lower()

        if "pdf" in ct or clean_url.endswith(".pdf"):
            return ResourceType.PDF_DOCUMENT
        if "csv" in ct or clean_url.endswith(".csv"):
            return ResourceType.CSV_DATA_FEED
        if "bseindia.com/stock-share-price" in clean_url or "corp-announcements" in clean_url:
            return ResourceType.EXCHANGE_ANNOUNCEMENTS_PORTAL
        if "nseindia.com/companies-listing" in clean_url or "corporate-filings" in clean_url:
            return ResourceType.EXCHANGE_ANNOUNCEMENTS_PORTAL
        if "sebi.gov.in" in clean_url or "smartodr" in clean_url or "scores" in clean_url:
            return ResourceType.REGULATORY_FILING
        return ResourceType.HTML_PAGE

    def _detect_soft_404(self, body_text: str, final_url: str) -> bool:
        """
        Examine HTML page content for hidden 404 indicators where HTTP response is 200.
        Common on legacy single-page apps or retired ASP paths.
        """
        low = body_text.lower()
        if "<title>404" in low or "page not found" in low or "error 404" in low:
            return True
        if "the page you are looking for does not exist" in low:
            return True
        if "stockprcstk" in final_url.lower() and "sensex" in low and "market live" in low:
            # BSE redirect to generic market home instead of scrip page
            return True
        return False

    def _validate_public_external_target(self, url: str) -> Optional[str]:
        """Prevents SSRF by blocking loopback, link-local, metadata, and private RFC1918 addresses."""
        try:
            parsed = urlparse(url)
            host = (parsed.hostname or "").strip().lower()
        except Exception:
            return "Malformed URL"

        if not host or host in {"localhost", "localhost.localdomain"} or host.endswith((".local", ".internal")):
            return "Restricted internal or localhost target blocked."

        # Check literal IP first
        try:
            ip_obj = ipaddress.ip_address(host)
            if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved or ip_obj.is_multicast:
                return "Private or reserved IP target blocked."
            return None
        except ValueError:
            pass

        # Resolve DNS and inspect all returned IPs
        try:
            addr_info = socket.getaddrinfo(host, None)
            for item in addr_info:
                ip_str = item[4][0].split("%")[0]
                ip_obj = ipaddress.ip_address(ip_str)
                if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved or ip_obj.is_multicast:
                    return "Resolved private or reserved network address blocked."
        except socket.gaierror:
            # Allow dead external domain resolution to be classified as network BROKEN downstream
            return None
        return None

    def verify_url(
        self,
        url: str,
        display_label: Optional[str] = None,
        fallback_url: Optional[str] = None,
        timeout_seconds: float = 6.0,
    ) -> LinkMetadata:
        """
        Validate single URL with redirect tracking, status classification, and caching.
        """
        if not url or not (url.startswith("http://") or url.startswith("https://")):
            return LinkMetadata(
                url=url or "",
                status=LinkStatus.BROKEN,
                error_message="Invalid URL scheme. Must begin with http:// or https://",
                display_label=display_label,
                fallback_url=fallback_url,
                last_verified_at=datetime.now(timezone.utc).isoformat(),
            )

        ssrf_err = self._validate_public_external_target(url)
        if ssrf_err:
            return LinkMetadata(
                url=url,
                status=LinkStatus.BROKEN,
                error_message=ssrf_err,
                display_label=display_label,
                fallback_url=fallback_url,
                last_verified_at=datetime.now(timezone.utc).isoformat(),
            )

        now = time.time()
        cached = self._cache.get(url)
        if cached and (now - cached["timestamp"] < self.cache_ttl):
            return cached["metadata"]

        start_time = time.time()
        current_url = url
        max_redirects = 5
        try:
            verify_tls: Any = certifi.where()
            resp = None
            for _ in range(max_redirects + 1):
                ssrf_hop_err = self._validate_public_external_target(current_url)
                if ssrf_hop_err:
                    return LinkMetadata(
                        url=url,
                        status=LinkStatus.BROKEN,
                        error_message=ssrf_hop_err,
                        display_label=display_label,
                        fallback_url=fallback_url,
                        last_verified_at=datetime.now(timezone.utc).isoformat(),
                    )
                resp = requests.get(
                    current_url,
                    headers=self.headers,
                    timeout=timeout_seconds,
                    allow_redirects=False,
                    stream=True,
                    verify=verify_tls,
                )
                if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("Location"):
                    next_url = urljoin(current_url, resp.headers["Location"])
                    resp.close()
                    if not (next_url.startswith("http://") or next_url.startswith("https://")):
                        return LinkMetadata(
                            url=url,
                            status=LinkStatus.BROKEN,
                            error_message="Redirect target uses unsupported URL scheme.",
                            display_label=display_label,
                            fallback_url=fallback_url,
                            last_verified_at=datetime.now(timezone.utc).isoformat(),
                        )
                    current_url = next_url
                    continue
                break

            assert resp is not None
            try:
                elapsed_ms = round((time.time() - start_time) * 1000, 2)
                status_code = resp.status_code
                final_url = resp.url or current_url
                content_type = resp.headers.get("Content-Type", "")
                resource_type = self._determine_resource_type(final_url, content_type)

                if status_code >= 400:
                    is_access_restricted = status_code in [401, 403]
                    status = LinkStatus.ACCESS_RESTRICTED if is_access_restricted else LinkStatus.BROKEN
                    meta = LinkMetadata(
                        url=url,
                        status=status,
                        http_status_code=status_code,
                        final_url=final_url,
                        resource_type=resource_type,
                        content_type=content_type,
                        response_time_ms=elapsed_ms,
                        last_verified_at=datetime.now(timezone.utc).isoformat(),
                        error_message=f"HTTP Error {status_code}: {resp.reason}",
                        is_access_restricted=is_access_restricted,
                        fallback_url=fallback_url,
                        display_label=display_label,
                    )
                    self._cache[url] = {"timestamp": now, "metadata": meta}
                    return meta

                is_redirected = final_url.rstrip("/") != url.rstrip("/")
                is_soft_404 = False
                if "html" in content_type.lower():
                    sample_body = resp.raw.read(4096, decode_content=True).decode("utf-8", errors="ignore")
                    is_soft_404 = self._detect_soft_404(sample_body, final_url)

                if is_soft_404:
                    status = LinkStatus.BROKEN
                    error_msg = "Soft 404 detected: Response status was 200 but body displayed 'Page Not Found'."
                elif is_redirected:
                    status = LinkStatus.REDIRECTED_AND_VERIFIED
                    error_msg = None
                else:
                    status = LinkStatus.VERIFIED
                    error_msg = None

                meta = LinkMetadata(
                    url=url,
                    status=status,
                    http_status_code=status_code,
                    final_url=final_url,
                    resource_type=resource_type,
                    content_type=content_type,
                    response_time_ms=elapsed_ms,
                    last_verified_at=datetime.now(timezone.utc).isoformat(),
                    error_message=error_msg,
                    is_access_restricted=False,
                    fallback_url=fallback_url,
                    display_label=display_label,
                )
                self._cache[url] = {"timestamp": now, "metadata": meta}
                return meta
            finally:
                resp.close()

        except Exception as e:
            elapsed_ms = round((time.time() - start_time) * 1000, 2)
            meta = LinkMetadata(
                url=url,
                status=LinkStatus.BROKEN,
                response_time_ms=elapsed_ms,
                last_verified_at=datetime.now(timezone.utc).isoformat(),
                error_message=f"Network resolution error: {str(e)}",
                is_access_restricted=False,
                fallback_url=fallback_url,
                display_label=display_label,
            )
            self._cache[url] = {"timestamp": now, "metadata": meta}
            return meta

    def verify_batch(self, items: List[Dict[str, str]]) -> List[LinkMetadata]:
        """
        Verify list of items with keys: 'url', optional 'display_label', optional 'fallback_url'.
        """
        results = []
        for item in items:
            res = self.verify_url(
                url=item.get("url", ""),
                display_label=item.get("display_label"),
                fallback_url=item.get("fallback_url"),
            )
            results.append(res)
        return results


# Global singleton instance
link_verifier = LinkVerificationService()

