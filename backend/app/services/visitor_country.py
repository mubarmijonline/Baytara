"""Is this visitor in Egypt? Decides which of an item's two prices applies.

Answered from the African internet registry's own list of Egyptian ranges, kept in
app/data/egypt_networks.txt, so no visitor address is sent to anyone. Only "Egypt or not"
is needed. A VPN moves the answer, as it would for any method short of the card itself.
"""
import ipaddress
from bisect import bisect_right
from functools import lru_cache
from pathlib import Path

from flask import has_request_context, request

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "egypt_networks.txt"


@lru_cache(maxsize=1)
def _ranges():
    """{4: (starts, ends), 6: (starts, ends)}, sorted and non-overlapping."""
    networks = {4: [], 6: []}
    for line in DATA_FILE.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            network = ipaddress.ip_network(line)
            networks[network.version].append(network)
    out = {}
    for version, rows in networks.items():
        merged = sorted(ipaddress.collapse_addresses(rows))
        out[version] = ([int(n.network_address) for n in merged],
                        [int(n.broadcast_address) for n in merged])
    return out


def is_egyptian(address):
    """True for an Egyptian address, and for one that says nothing (missing, malformed or
    private): without evidence of another country the local price is the one to show."""
    try:
        ip = ipaddress.ip_address(str(address or "").strip())
    except ValueError:
        return True
    ip = getattr(ip, "ipv4_mapped", None) or ip
    if not ip.is_global:
        return True
    starts, ends = _ranges()[ip.version]
    at = bisect_right(starts, int(ip)) - 1
    return at >= 0 and int(ip) <= ends[at]


def visitor_is_abroad():
    """Whether the current request comes from outside Egypt. Worked out once per request:
    a course listing asks for every card."""
    if not has_request_context():
        return False
    key = "baytara.visitor_is_abroad"
    if key not in request.environ:
        from .video_monitoring import trusted_request_ip
        request.environ[key] = not is_egyptian(trusted_request_ip(request))
    return request.environ[key]


def egypt_networks_from_registry(text):
    """The Egyptian CIDRs in a registry "delegated-extended" file."""
    v4, v6 = [], []
    for line in text.splitlines():
        parts = line.strip().split("|")
        if len(parts) < 7 or parts[1] != "EG" or parts[6] not in ("allocated", "assigned"):
            continue
        if parts[2] == "ipv4":
            first = ipaddress.IPv4Address(parts[3])
            v4 += ipaddress.summarize_address_range(first, first + int(parts[4]) - 1)
        elif parts[2] == "ipv6":
            v6.append(ipaddress.ip_network(f"{parts[3]}/{parts[4]}"))
    return [*ipaddress.collapse_addresses(v4), *ipaddress.collapse_addresses(v6)]
