import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

from dnscli import windows_dns


class NormalizeDnsAddressesTests(unittest.TestCase):
    def test_normalizes_and_deduplicates_ipv4_and_ipv6_addresses(self) -> None:
        self.assertEqual(
            windows_dns.normalize_dns_addresses(" 1.1.1.1, 2606:4700:4700::1111,1.1.1.1 "),
            ("1.1.1.1", "2606:4700:4700::1111"),
        )

    def test_rejects_hostnames_and_empty_input(self) -> None:
        with self.assertRaises(ValueError):
            windows_dns.normalize_dns_addresses("dns.example.com")
        with self.assertRaises(ValueError):
            windows_dns.normalize_dns_addresses(" , ")


class WindowsDnsOperationsTests(unittest.TestCase):
    def test_set_dns_routes_validated_addresses_by_family(self) -> None:
        with patch.object(windows_dns, "_run_netsh") as run_netsh:
            windows_dns.set_dns_servers(12, ("1.1.1.1", "2606:4700:4700::1111"))

        self.assertEqual(
            run_netsh.call_args_list,
            [
                call(12, "ipv4", ("1.1.1.1",)),
                call(12, "ipv6", ("2606:4700:4700::1111",)),
            ],
        )

    def test_setting_ipv4_only_leaves_ipv6_unchanged(self) -> None:
        with patch.object(windows_dns, "_run_netsh") as run_netsh:
            windows_dns.set_dns_servers(12, ("1.1.1.1",))

        run_netsh.assert_called_once_with(12, "ipv4", ("1.1.1.1",))

    def test_invalid_interface_index_is_rejected_before_invoking_netsh(self) -> None:
        with patch.object(windows_dns, "_run_netsh") as run_netsh:
            with self.assertRaises(ValueError):
                windows_dns.set_dns_servers(-1, ("1.1.1.1",))
        run_netsh.assert_not_called()

    def test_empty_dns_selection_resets_both_address_families_to_dhcp(self) -> None:
        with patch.object(windows_dns, "_run_netsh") as run_netsh:
            windows_dns.set_dns_servers(12, ())

        self.assertEqual(
            run_netsh.call_args_list,
            [
                call(12, "ipv4", ()),
                call(12, "ipv6", ()),
            ],
        )

    def test_restoring_preserves_static_and_dhcp_modes_per_family(self) -> None:
        with patch.object(windows_dns, "_run_netsh") as run_netsh:
            windows_dns.restore_dns_configuration(12, ("9.9.9.9",), ())

        self.assertEqual(
            run_netsh.call_args_list,
            [
                call(12, "ipv4", ("9.9.9.9",)),
                call(12, "ipv6", ()),
            ],
        )

    def test_netsh_commands_use_interface_index_and_family(self) -> None:
        self.assertEqual(
            windows_dns._build_netsh_commands(12, "ipv4", ("1.1.1.1", "1.0.0.1")),
            [
                [
                    "netsh.exe",
                    "interface",
                    "ipv4",
                    "set",
                    "dnsservers",
                    "name=12",
                    "source=static",
                    "address=1.1.1.1",
                    "register=primary",
                    "validate=no",
                ],
                [
                    "netsh.exe",
                    "interface",
                    "ipv4",
                    "add",
                    "dnsservers",
                    "name=12",
                    "address=1.0.0.1",
                    "index=2",
                    "validate=no",
                ],
            ],
        )

    def test_saved_backup_is_preserved_until_restoration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            backup_file = Path(directory) / "dns-backups.json"
            with patch.object(windows_dns, "_backup_file_path", return_value=backup_file):
                original = windows_dns.NetworkAdapter(
                    12, "Ethernet", ("9.9.9.9",), ("9.9.9.9",), ()
                )
                changed = windows_dns.NetworkAdapter(
                    12, "Ethernet", ("1.1.1.1",), ("1.1.1.1",), ()
                )

                windows_dns.save_backup(original)
                windows_dns.save_backup(changed)

                self.assertEqual(
                    windows_dns.load_backups(),
                    [windows_dns.DnsBackup(12, "Ethernet", ("9.9.9.9",), ())],
                )
                windows_dns.delete_backup(12)
                self.assertEqual(windows_dns.load_backups(), [])


if __name__ == "__main__":
    unittest.main()
