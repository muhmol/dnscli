import ctypes
import ipaddress
import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class WindowsDnsError(RuntimeError):
    """Raised when a Windows DNS operation fails."""


@dataclass(frozen=True)
class NetworkAdapter:
    interface_index: int
    name: str
    dns_servers: tuple[str, ...]
    ipv4_static_dns: tuple[str, ...]
    ipv6_static_dns: tuple[str, ...]


@dataclass(frozen=True)
class DnsBackup:
    interface_index: int
    name: str
    ipv4_static_dns: tuple[str, ...]
    ipv6_static_dns: tuple[str, ...]


def is_windows() -> bool:
    return os.name == "nt"


_POWERSHELL_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$OutputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = $OutputEncoding
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json

switch ($request.action) {
    'list' {
        $adapters = @(
            Get-NetAdapter -ErrorAction Stop |
                Where-Object { $_.Status -eq 'Up' } |
                ForEach-Object {
                    $dns = @(
                        Get-DnsClientServerAddress `
                            -InterfaceIndex $_.ifIndex `
                            -ErrorAction Stop
                    )
                    $interfaceGuid = ([guid]$_.InterfaceGuid).ToString('B')
                    $ipv4Registry = Get-ItemProperty `
                        -LiteralPath "HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces\$interfaceGuid" `
                        -ErrorAction SilentlyContinue
                    $ipv6Registry = Get-ItemProperty `
                        -LiteralPath "HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip6\Parameters\Interfaces\$interfaceGuid" `
                        -ErrorAction SilentlyContinue
                    $ipv4Static = @()
                    if ($ipv4Registry -and $ipv4Registry.NameServer) {
                        $ipv4Static = @(
                            ([string]$ipv4Registry.NameServer -split '[,\s]+') |
                                Where-Object { $_ }
                        )
                    }
                    $ipv6Static = @()
                    if ($ipv6Registry -and $ipv6Registry.NameServer) {
                        $ipv6Static = @(
                            ([string]$ipv6Registry.NameServer -split '[,\s]+') |
                                Where-Object { $_ }
                        )
                    }
                    [pscustomobject]@{
                        interface_index = [int]$_.ifIndex
                        name = [string]$_.Name
                        dns_servers = @(
                            $dns |
                                ForEach-Object { $_.ServerAddresses } |
                                Where-Object { $_ }
                        )
                        ipv4_static_dns = $ipv4Static
                        ipv6_static_dns = $ipv6Static
                    }
                }
        )
        @{ adapters = $adapters } | ConvertTo-Json -Depth 5 -Compress
    }
    default {
        throw "Unsupported DNS operation."
    }
}
"""


def normalize_dns_addresses(raw_addresses: str) -> tuple[str, ...]:
    addresses = []
    for raw_address in raw_addresses.split(","):
        value = raw_address.strip()
        if not value:
            continue
        try:
            address = str(ipaddress.ip_address(value))
        except ValueError as exc:
            raise ValueError(f"{value!r} is not a valid IPv4 or IPv6 address.") from exc
        if address not in addresses:
            addresses.append(address)
    if not addresses:
        raise ValueError("enter at least one IP address.")
    return tuple(addresses)


def _validate_interface_index(interface_index: int) -> None:
    if (
        isinstance(interface_index, bool)
        or not isinstance(interface_index, int)
        or interface_index <= 0
    ):
        raise ValueError("interface index must be a positive integer.")


def _backup_file_path() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    root = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return root / "DNSCLI" / "dns-backups.json"


def _invoke_powershell(request: dict[str, Any]) -> dict[str, Any]:
    if not is_windows():
        raise WindowsDnsError("DNS configuration is supported only on Windows.")

    try:
        result = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                _POWERSHELL_SCRIPT,
            ],
            input=json.dumps(request),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise WindowsDnsError(f"Could not run PowerShell: {exc}") from exc

    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or "PowerShell command failed."
        raise WindowsDnsError(detail)
    try:
        response = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise WindowsDnsError("PowerShell returned an invalid response.") from exc
    if not isinstance(response, dict):
        raise WindowsDnsError("PowerShell returned an unexpected response.")
    return response


def _build_netsh_commands(
    interface_index: int,
    family: str,
    addresses: tuple[str, ...],
) -> list[list[str]]:
    if family not in ("ipv4", "ipv6"):
        raise ValueError("address family must be ipv4 or ipv6.")
    _validate_interface_index(interface_index)

    if not addresses:
        return [
            [
                "netsh.exe",
                "interface",
                family,
                "set",
                "dnsservers",
                f"name={interface_index}",
                "source=dhcp",
            ]
        ]

    return [
        [
            "netsh.exe",
            "interface",
            family,
            "set",
            "dnsservers",
            f"name={interface_index}",
            "source=static",
            f"address={addresses[0]}",
            "register=primary",
            "validate=no",
        ],
        *[
            [
                "netsh.exe",
                "interface",
                family,
                "add",
                "dnsservers",
                f"name={interface_index}",
                f"address={address}",
                f"index={index}",
                "validate=no",
            ]
            for index, address in enumerate(addresses[1:], start=2)
        ],
    ]


def _run_netsh(interface_index: int, family: str, addresses: tuple[str, ...]) -> None:
    if not is_windows():
        raise WindowsDnsError("DNS configuration is supported only on Windows.")

    for command in _build_netsh_commands(interface_index, family, addresses):
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="mbcs",
                errors="replace",
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise WindowsDnsError(f"Could not run netsh: {exc}") from exc
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip() or "netsh command failed."
            raise WindowsDnsError(detail)


def list_active_adapters() -> list[NetworkAdapter]:
    response = _invoke_powershell({"action": "list"})
    items = response.get("adapters")
    if not isinstance(items, list):
        raise WindowsDnsError("PowerShell returned an invalid adapter list.")

    adapters = []
    for item in items:
        if not isinstance(item, dict):
            raise WindowsDnsError("PowerShell returned invalid adapter information.")
        try:
            interface_index = int(item["interface_index"])
            name = str(item["name"])
            dns_servers = _parse_server_array(item.get("dns_servers", []))
            ipv4_static_dns = _parse_server_array(item.get("ipv4_static_dns", []))
            ipv6_static_dns = _parse_server_array(item.get("ipv6_static_dns", []))
            _validate_interface_index(interface_index)
        except (KeyError, TypeError, ValueError) as exc:
            raise WindowsDnsError("PowerShell returned invalid adapter information.") from exc
        adapters.append(
            NetworkAdapter(
                interface_index,
                name,
                dns_servers,
                ipv4_static_dns,
                ipv6_static_dns,
            )
        )
    return adapters


def _parse_server_array(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError("DNS server list has an invalid format.")
    return normalize_dns_addresses(",".join(value)) if value else ()


def is_running_as_admin() -> bool:
    if os.name != "nt":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def set_dns_servers(interface_index: int, addresses: tuple[str, ...]) -> None:
    _validate_interface_index(interface_index)
    normalized = normalize_dns_addresses(",".join(addresses)) if addresses else ()
    if not normalized:
        _run_netsh(interface_index, "ipv4", ())
        _run_netsh(interface_index, "ipv6", ())
        return

    ipv4 = tuple(address for address in normalized if ipaddress.ip_address(address).version == 4)
    ipv6 = tuple(address for address in normalized if ipaddress.ip_address(address).version == 6)
    if ipv4:
        _run_netsh(interface_index, "ipv4", ipv4)
    if ipv6:
        _run_netsh(interface_index, "ipv6", ipv6)


def load_backups() -> list[DnsBackup]:
    path = _backup_file_path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise WindowsDnsError(f"Could not read saved DNS settings: {exc}") from exc
    if not isinstance(data, dict):
        raise WindowsDnsError("The saved DNS settings file has an invalid format.")

    backups = []
    for key, item in data.items():
        try:
            interface_index = int(key)
            _validate_interface_index(interface_index)
            name = str(item["name"])
            ipv4_static_dns = _parse_server_array(item["ipv4_static_dns"])
            ipv6_static_dns = _parse_server_array(item["ipv6_static_dns"])
        except (KeyError, TypeError, ValueError) as exc:
            raise WindowsDnsError("The saved DNS settings file has an invalid entry.") from exc
        backups.append(
            DnsBackup(interface_index, name, ipv4_static_dns, ipv6_static_dns)
        )
    return backups


def save_backup(adapter: NetworkAdapter) -> None:
    _validate_interface_index(adapter.interface_index)
    path = _backup_file_path()
    backups = {
        str(item.interface_index): {
            "name": item.name,
            "ipv4_static_dns": list(item.ipv4_static_dns),
            "ipv6_static_dns": list(item.ipv6_static_dns),
        }
        for item in load_backups()
    }
    key = str(adapter.interface_index)
    if key in backups:
        return
    backups[key] = {
        "name": adapter.name,
        "ipv4_static_dns": list(adapter.ipv4_static_dns),
        "ipv6_static_dns": list(adapter.ipv6_static_dns),
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(backups, indent=2), encoding="utf-8")
    except OSError as exc:
        raise WindowsDnsError(f"Could not save the previous DNS settings: {exc}") from exc


def restore_dns_configuration(
    interface_index: int,
    ipv4_addresses: tuple[str, ...],
    ipv6_addresses: tuple[str, ...],
) -> None:
    _validate_interface_index(interface_index)
    ipv4 = _parse_server_array(list(ipv4_addresses))
    ipv6 = _parse_server_array(list(ipv6_addresses))
    if any(ipaddress.ip_address(address).version != 4 for address in ipv4):
        raise ValueError("IPv4 DNS backup contains a non-IPv4 address.")
    if any(ipaddress.ip_address(address).version != 6 for address in ipv6):
        raise ValueError("IPv6 DNS backup contains a non-IPv6 address.")
    _run_netsh(interface_index, "ipv4", ipv4)
    _run_netsh(interface_index, "ipv6", ipv6)


def delete_backup(interface_index: int) -> None:
    _validate_interface_index(interface_index)
    path = _backup_file_path()
    backups = {
        str(item.interface_index): {
            "name": item.name,
            "ipv4_static_dns": list(item.ipv4_static_dns),
            "ipv6_static_dns": list(item.ipv6_static_dns),
        }
        for item in load_backups()
        if item.interface_index != interface_index
    }
    if not backups:
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            raise WindowsDnsError(f"Could not remove the restored DNS backup: {exc}") from exc
        return
    try:
        path.write_text(json.dumps(backups, indent=2), encoding="utf-8")
    except OSError as exc:
        raise WindowsDnsError(f"Could not update saved DNS settings: {exc}") from exc
