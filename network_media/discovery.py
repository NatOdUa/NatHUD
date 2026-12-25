"""
network_media.discovery
Asynchronous network discovery for Google Cast and DLNA/UPnP MediaRenderers.
Strict bounded timeout, non-blocking, safe XML parsing.
"""

import asyncio
import socket
import logging
import ctypes
from ctypes import wintypes
import ipaddress
from typing import List, Dict, Optional, Callable
from urllib.parse import urlparse
from .models import DeviceInfo

logger = logging.getLogger(__name__)

def _ssdp_socket():
    return socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)


_RFC1918_NETWORKS = (
    ipaddress.IPv4Network('10.0.0.0/8'),
    ipaddress.IPv4Network('172.16.0.0/12'),
    ipaddress.IPv4Network('192.168.0.0/16'),
)


def is_safe_lan_location(url: str, allow_loopback: bool = False) -> bool:
    """
    Validates SSDP LOCATION URLs strictly:
    - Scheme must be http or https
    - No embedded credentials (username/password)
    - Host must be an explicit IPv4 address literal belonging to private RFC 1918 LAN
    - Explicitly rejects public/global IPs (e.g. TEST-NET 203.0.113.0/24), link-local,
      multicast, unspecified, broadcast, and domain names.
    """
    try:
        p = urlparse(url)
        if p.scheme not in ('http', 'https'):
            return False
        if p.username or p.password:
            return False
        hostname = p.hostname
        if not hostname:
            return False
        try:
            port = p.port or (443 if p.scheme == 'https' else 80)
            if not (1 <= port <= 65535):
                return False
        except (ValueError, TypeError):
            return False

        # Must parse as IPv4 literal
        try:
            ip = ipaddress.ip_address(hostname)
        except ValueError:
            # Reject domain names (prevents SSRF / DNS rebinding)
            return False

        if not isinstance(ip, ipaddress.IPv4Address):
            return False
        if ip.is_loopback:
            return allow_loopback
        if (ip.is_link_local or ip.is_multicast or ip.is_reserved or 
            ip.is_unspecified or ip.is_global):
            return False

        # Strictly RFC 1918 private IPv4: 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16
        return any(ip in net for net in _RFC1918_NETWORKS)
    except Exception:
        return False


async def read_bounded_body(stream, limit: int = 262144) -> bytes:
    """Read the entire response, refusing more than limit bytes.

    StreamReader.read(n) can return fewer than n bytes before EOF.
    This bounds the retained payload while accepting fragmented responses.
    """
    body = bytearray()
    while True:
        chunk = await stream.read(min(65536, limit + 1 - len(body)))
        if not chunk:
            return bytes(body)
        body.extend(chunk)
        if len(body) > limit:
            raise ValueError("HTTP response exceeds byte limit")


def get_mac_for_ip(ip_str: str) -> Optional[str]:
    """Resolve IPv4 to hardware MAC address via Windows iphlpapi.SendARP (L2 only)."""
    if not is_safe_lan_location(f"http://{ip_str}:80/"):
        return None
    try:
        ip = socket.inet_aton(ip_str)
        ip_addr = wintypes.DWORD(int.from_bytes(ip, byteorder='little'))
        mac_addr = (ctypes.c_byte * 6)()
        mac_len = wintypes.ULONG(6)
        res = ctypes.windll.iphlpapi.SendARP(ip_addr, 0, ctypes.byref(mac_addr), ctypes.byref(mac_len))
        if res == 0:
            mac_hex = ':'.join(f'{b & 0xFF:02X}' for b in mac_addr)
            if mac_hex != "00:00:00:00:00:00":
                return mac_hex
    except Exception:
        pass
    return None


class NetworkDiscovery:
    def __init__(self, on_device_found_cb: Optional[Callable[[DeviceInfo], None]] = None):
        self.on_device_found_cb = on_device_found_cb
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    async def run_discovery(self, timeout_s: float = 4.5) -> List[DeviceInfo]:
        """Run concurrent Cast and SSDP discovery."""
        self._is_cancelled = False
        devices_dict: Dict[str, DeviceInfo] = {}

        def _add(d: DeviceInfo):
            if d.stable_id not in devices_dict:
                devices_dict[d.stable_id] = d
                if self.on_device_found_cb:
                    try:
                        self.on_device_found_cb(d)
                    except Exception:
                        pass

        # Run Cast and SSDP tasks concurrently
        results = await asyncio.gather(
            self._discover_cast(timeout_s),
            self._discover_ssdp(timeout_s),
            return_exceptions=True
        )

        for res in results:
            if isinstance(res, list):
                for dev in res:
                    _add(dev)

        return list(devices_dict.values())

    async def _discover_cast(self, timeout_s: float) -> List[DeviceInfo]:
        """Discover Google Cast devices using pychromecast / zeroconf."""
        loop = asyncio.get_running_loop()
        try:
            return await asyncio.wait_for(
                loop.run_in_executor(None, self._sync_discover_cast, timeout_s),
                timeout=timeout_s + 1.0
            )
        except Exception as e:
            logger.debug("Cast discovery exception: %s", e)
            return []

    def _sync_discover_cast(self, timeout_s: float) -> List[DeviceInfo]:
        import pychromecast
        found = []
        try:
            services, browser = pychromecast.discovery.discover_chromecasts(max_devices=None, timeout=timeout_s)
            pychromecast.discovery.stop_discovery(browser)
            for s in services:
                if self._is_cancelled:
                    break
                uuid_str = str(s.uuid) if s.uuid else s.friendly_name
                stable_id = f"cast:{uuid_str}"
                mac = get_mac_for_ip(s.host) if s.host else None
                dev = DeviceInfo(
                    stable_id=stable_id,
                    friendly_name=s.friendly_name or "Chromecast",
                    protocol="cast",
                    address=s.host or "",
                    port=s.port or 8009,
                    model_name=s.model_name or "Google Cast",
                    vendor="Google / Android TV",
                    device_type="projector" if "projector" in (s.model_name or "").lower() else "tv",
                    mac=mac
                )
                found.append(dev)
        except Exception as e:
            logger.debug("Sync Cast discovery error: %s", e)
        return found

    async def _discover_ssdp(self, timeout_s: float) -> List[DeviceInfo]:
        """Discover DLNA MediaRenderers via SSDP M-SEARCH."""
        found = []
        msg = (
            'M-SEARCH * HTTP/1.1\r\n'
            'HOST: 239.255.255.250:1900\r\n'
            'MAN: "ssdp:discover"\r\n'
            'MX: 3\r\n'
            'ST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n'
            '\r\n'
        ).encode('utf-8')

        sock = _ssdp_socket()
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        sock.setblocking(False)

        locations = set()
        loop = asyncio.get_running_loop()
        end_time = loop.time() + timeout_s

        try:
            try:
                sock.sendto(msg, ('239.255.255.250', 1900))
            except Exception:
                return []

            while loop.time() < end_time and not self._is_cancelled:
                remaining = end_time - loop.time()
                if remaining <= 0:
                    break
                try:
                    data = await asyncio.wait_for(loop.sock_recv(sock, 4096), timeout=min(0.5, remaining))
                    text = data.decode('utf-8', errors='ignore')
                    for line in text.split('\r\n'):
                        if line.upper().startswith('LOCATION:'):
                            loc = line.split(':', 1)[1].strip()
                            locations.add(loc)
                except (asyncio.TimeoutError, BlockingIOError):
                    pass
                except Exception:
                    break
        finally:
            sock.close()

        # Fetch and parse device description XML for each location concurrently with bounded wall time
        import aiohttp
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=2.5)) as session:
            async def _fetch_location(loc: str) -> Optional[DeviceInfo]:
                if self._is_cancelled:
                    return None
                if not is_safe_lan_location(loc):
                    return None
                try:
                    async with session.get(loc, allow_redirects=False) as resp:
                        if resp.status == 200:
                            # Bound reading to max 256KB to prevent XML bombs (+1 byte overflow detection)
                            xml_bytes = await read_bounded_body(resp.content)
                            xml_text = xml_bytes.decode('utf-8', errors='ignore')
                            return self._parse_upnp_xml(xml_text, loc)
                except Exception:
                    pass
                return None

            tasks = [_fetch_location(loc) for loc in list(locations)[:20]]
            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for res in results:
                    if isinstance(res, DeviceInfo) and res is not None:
                        found.append(res)

        return found

    def _parse_upnp_xml(self, xml_text: str, location_url: str) -> Optional[DeviceInfo]:
        try:
            # Optional LAN discovery must not prevent local/browser playback.
            # Never fall back to an unrestricted XML parser.
            import defusedxml.ElementTree as ET
            root = ET.fromstring(xml_text)
            ns = {'ns': 'urn:schemas-upnp-org:device-1-0'}
            dev_elem = root.find('.//ns:device', ns)
            if dev_elem is None:
                # Try without namespace
                dev_elem = root.find('.//device')
            if dev_elem is None:
                return None

            def _get(elem, tag):
                val = elem.find(f'ns:{tag}', ns)
                if val is None:
                    val = elem.find(tag)
                return val.text.strip() if val is not None and val.text else None

            # Explicit MediaRenderer device type verification
            dt = _get(dev_elem, 'deviceType') or ''
            if 'MediaRenderer' not in dt:
                # Search embedded devices for MediaRenderer
                found_mr = None
                for sub in root.findall('.//ns:device', ns) + root.findall('.//device'):
                    sub_dt = _get(sub, 'deviceType') or ''
                    if 'MediaRenderer' in sub_dt:
                        dev_elem = sub
                        found_mr = sub
                        break
                if not found_mr and 'MediaRenderer' not in dt:
                    return None

            friendly_name = _get(dev_elem, 'friendlyName') or "DLNA Renderer"
            model_name = _get(dev_elem, 'modelName') or "Smart TV / Speaker"
            manufacturer = _get(dev_elem, 'manufacturer') or "DLNA Device"
            udn = _get(dev_elem, 'UDN') or location_url

            parsed_url = urlparse(location_url)
            host = parsed_url.hostname or "127.0.0.1"
            port = parsed_url.port or 80
            mac = get_mac_for_ip(host)

            stable_id = f"dlna:{udn}"
            dev_type = "tv"
            f_lower = friendly_name.lower()
            if "projector" in f_lower or "проектор" in f_lower:
                dev_type = "projector"
            elif "speaker" in f_lower or "колонка" in f_lower or "soundbar" in f_lower:
                dev_type = "speaker"

            return DeviceInfo(
                stable_id=stable_id,
                friendly_name=friendly_name,
                protocol="dlna",
                address=host,
                port=port,
                model_name=model_name,
                vendor=manufacturer,
                device_type=dev_type,
                mac=mac,
                location_url=location_url
            )
        except ImportError:
            logger.warning("UPnP discovery unavailable: secure XML parser missing")
            return None
        except Exception:
            return None
