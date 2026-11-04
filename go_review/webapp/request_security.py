"""Browser request boundaries for the local application."""

import ipaddress
from urllib.parse import urlsplit


def request_error(headers, server_address, *, mutation=False):
    """Reject foreign browser writes and Host headers aimed at another site.

    Host validation also prevents a site from rebinding its own hostname to
    this server. Requests without Origin remain usable from local CLI tools.
    """
    host = headers.get("Host", "")
    try:
        target = urlsplit("http://" + host)
        hostname = target.hostname
        port = target.port or 80
    except ValueError:
        return "Invalid Host header."
    bound_host, bound_port = server_address[:2]
    allowed = {bound_host.lower()}
    try:
        loopback = ipaddress.ip_address(bound_host).is_loopback
    except ValueError:
        loopback = bound_host.lower() == "localhost"
    if loopback or bound_host in ("0.0.0.0", "::"):
        allowed.update({"127.0.0.1", "localhost", "::1"})
    if (not hostname or hostname.lower() not in allowed or port != bound_port
            or target.username is not None or target.password is not None
            or target.path or target.query or target.fragment):
        return "Unrecognized Host header."
    if mutation:
        origin = headers.get("Origin")
        if origin:
            try:
                source = urlsplit(origin)
                same_origin = (
                    source.scheme == "http" and source.hostname == hostname
                    and (source.port or 80) == port
                    and source.username is None and source.password is None
                    and not source.path and not source.query and not source.fragment)
            except ValueError:
                same_origin = False
            if not same_origin:
                return "Cross-origin request refused."
        if headers.get("Sec-Fetch-Site") == "cross-site":
            return "Cross-site request refused."
    return None
