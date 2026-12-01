# The MIT License (MIT)
#
# Copyright (c) 2022-present David G. Simmons
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Security utilities for path validation and sanitization."""

import ipaddress
import re
import socket
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.util import connection as _urllib3_connection
from werkzeug.utils import safe_join
from werkzeug.exceptions import NotFound, BadRequest

# SSRF: IPv6 prefixes that embed an IPv4 address (checked against the embedded address)
_NAT64_NETWORK = ipaddress.ip_network("64:ff9b::/96")

# Maximum redirects followed by safe_http_get (each hop is re-validated)
MAX_SAFE_REDIRECTS = 5


def _embedded_ipv4_addresses(ip: ipaddress.IPv6Address) -> list[ipaddress.IPv4Address]:
    """Return IPv4 addresses embedded in an IPv6 address (mapped, NAT64, 6to4, Teredo)."""
    embedded = []
    if ip.ipv4_mapped is not None:
        embedded.append(ip.ipv4_mapped)
    if ip in _NAT64_NETWORK:
        embedded.append(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    if ip.sixtofour is not None:
        embedded.append(ip.sixtofour)
    if ip.teredo is not None:
        embedded.extend(ip.teredo)
    return embedded


def is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """
    Return True unless the address is a globally routable unicast address.

    Blocks loopback, private, link-local (cloud metadata), CGNAT, unspecified,
    reserved and multicast ranges, for IPv4 and IPv6, including IPv4 addresses
    embedded in IPv6 (e.g. ::ffff:127.0.0.1).
    """
    if ip.version == 6:
        embedded = _embedded_ipv4_addresses(ip)
        if embedded:
            return any(is_blocked_ip(v4) for v4 in embedded)
    return (not ip.is_global) or ip.is_multicast


# Hostnames that resolve to internal resources
_SSRF_BLOCKED_HOSTNAMES = frozenset({"localhost", "localhost.localdomain"})


def _parse_host_to_ips(host: str) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """Parse host (IP or hostname) to list of IP addresses. Raises on failure."""
    if not host:
        raise BadRequest("Invalid URL: missing host")

    # Try parsing as IP address (handles IPv4, IPv6, decimal, hex, octal forms)
    try:
        # IPv4 decimal form (e.g. 2130706433 -> 127.0.0.1)
        if host.isdigit():
            return [ipaddress.ip_address(int(host))]
        # IPv4 hex form (e.g. 0x7f000001)
        if host.lower().startswith("0x") and len(host) > 2:
            return [ipaddress.ip_address(int(host, 16))]
        # IPv4 octal form (e.g. 0177.0.0.1) - each octet can be octal
        # Standard parsing
        return [ipaddress.ip_address(host)]
    except ValueError:
        pass

    # Resolve hostname to IP(s)
    try:
        # getaddrinfo returns all resolved addresses
        infos = socket.getaddrinfo(host, None)
        ips = []
        for info in infos:
            addr = info[4][0]
            ips.append(ipaddress.ip_address(addr))
        return ips
    except socket.gaierror:
        raise BadRequest("Invalid URL: cannot resolve host")


def validate_url_safe_for_request(url: str) -> str:
    """
    Validate that a URL is safe for outbound HTTP requests (SSRF prevention).

    Blocks loopback, private, link-local, and metadata IP ranges.
    Blocks dangerous schemes (only http/https allowed).
    Must be called before any requests.get/post with user-controlled URLs.

    Returns:
        The validated URL (for use in requests - satisfies CodeQL data flow)

    Raises:
        BadRequest: If the URL targets internal or blocked resources
    """
    try:
        parsed = urlparse(url)
    except Exception:
        raise BadRequest("Invalid URL format")

    if parsed.scheme not in ("http", "https"):
        raise BadRequest("Only HTTP and HTTPS URLs are supported")

    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise BadRequest("Invalid URL: missing host")

    # Block known-bad hostnames
    if host in _SSRF_BLOCKED_HOSTNAMES or host.endswith(".localhost"):
        raise BadRequest("URL not allowed")

    # Resolve and check all IPs
    for ip in _parse_host_to_ips(host):
        if is_blocked_ip(ip):
            raise BadRequest("URL not allowed")

    # Return reconstructed URL (breaks taint flow for CodeQL - new string from validated components)
    return parsed.geturl()


def _connect_to_validated_ip(conn):
    """
    Resolve the connection's host, validate every resolved address, and connect
    to a validated address directly.

    Doing the check at connect time (instead of only before the request) closes
    the DNS-rebinding window: the address that was validated is the address
    that is connected to.
    """
    host = (conn._dns_host or "").strip("[]")
    ips = _parse_host_to_ips(host)
    if not ips or any(is_blocked_ip(ip) for ip in ips):
        raise BadRequest("URL not allowed")

    last_error: Exception | None = None
    for ip in ips:
        try:
            return _urllib3_connection.create_connection(
                (str(ip), conn.port),
                conn.timeout,
                source_address=conn.source_address,
                socket_options=conn.socket_options,
            )
        except OSError as exc:
            last_error = exc
    raise requests.exceptions.ConnectionError(f"Failed to connect to host: {last_error}")


class _PinnedHTTPConnection(HTTPConnection):
    def _new_conn(self):
        return _connect_to_validated_ip(self)


class _PinnedHTTPSConnection(HTTPSConnection):
    # TLS (SNI + certificate verification) still uses the original hostname.
    def _new_conn(self):
        return _connect_to_validated_ip(self)


class _PinnedHTTPConnectionPool(HTTPConnectionPool):
    ConnectionCls = _PinnedHTTPConnection


class _PinnedHTTPSConnectionPool(HTTPSConnectionPool):
    ConnectionCls = _PinnedHTTPSConnection


class _PinnedAdapter(HTTPAdapter):
    """requests adapter whose connections only reach validated public addresses."""

    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        self.poolmanager.pool_classes_by_scheme = {
            "http": _PinnedHTTPConnectionPool,
            "https": _PinnedHTTPSConnectionPool,
        }


def safe_http_get(url: str, **kwargs) -> requests.Response:
    """
    SSRF-safe GET for user-controlled URLs.

    - Only http/https, and only globally routable destinations.
    - Redirects are followed manually (max MAX_SAFE_REDIRECTS) and every hop is
      validated, so a public URL cannot redirect to an internal one.
    - The socket connects to the address that was validated (no DNS rebinding).
    - Environment proxies are ignored: a proxy would make the request on our
      behalf and bypass the destination check.

    Raises:
        BadRequest: If any hop targets a blocked destination
    """
    kwargs.pop("allow_redirects", None)

    session = requests.Session()
    session.trust_env = False
    adapter = _PinnedAdapter()
    session.mount("http://", adapter)
    session.mount("https://", adapter)

    current_url = url
    for _ in range(MAX_SAFE_REDIRECTS + 1):
        validated = validate_url_safe_for_request(current_url)
        response = session.get(validated, allow_redirects=False, **kwargs)
        location = response.headers.get("location")
        if response.is_redirect and location:
            response.close()
            current_url = urljoin(validated, location)
            continue
        return response

    raise BadRequest("Too many redirects")


def validate_job_id(job_id: str) -> str:
    """
    Validate job_id so it cannot be used for path traversal.

    Only allows a conservative set of characters (alphanumerics, dash,
    underscore) and rejects anything else, including dots and path separators.

    Args:
        job_id: The job identifier from the request

    Returns:
        The validated job_id

    Raises:
        NotFound: If job_id is invalid
    """
    if not isinstance(job_id, str):
        raise NotFound("Invalid job identifier")

    if not re.fullmatch(r"[A-Za-z0-9_-]+", job_id):
        raise NotFound("Resource not found")

    return job_id


def get_validated_output_dir(job_id: str, output_folder: Path) -> Path:
    """
    Get safe, validated output directory path for job_id.

    Uses safe_join and resolves path to ensure it stays within output_folder,
    preventing path traversal and symlink escape attacks.

    Args:
        job_id: Must be pre-validated with validate_job_id()
        output_folder: The base output directory (e.g. OUTPUT_FOLDER)

    Returns:
        Path to the validated output directory

    Raises:
        NotFound: If path is outside output_folder or invalid
    """
    joined = safe_join(str(output_folder), job_id)
    if not joined:
        raise NotFound("Resource not found")

    candidate_dir = Path(joined)
    output_folder_resolved = output_folder.resolve()
    try:
        candidate_dir.resolve().relative_to(output_folder_resolved)
    except ValueError:
        raise NotFound("Resource not found")

    return candidate_dir
