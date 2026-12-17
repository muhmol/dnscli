from dnscli import windows_dns


_PRESETS = {
    "1": ("Cloudflare", ("1.1.1.1", "1.0.0.1")),
    "2": ("Google", ("8.8.8.8", "8.8.4.4")),
}


def _choose_adapter(
    adapters: list[windows_dns.NetworkAdapter],
) -> windows_dns.NetworkAdapter | None:
    print("\nActive network adapters:")
    for number, adapter in enumerate(adapters, start=1):
        current_dns = ", ".join(adapter.dns_servers) or "Automatic (DHCP)"
        print(
            f"{number}. {adapter.name} "
            f"(interface {adapter.interface_index}) - DNS: {current_dns}"
        )
    print("0. Return")

    choice = input("Select an adapter: ").strip()
    if choice == "0":
        return None
    if not choice.isdigit() or not 1 <= int(choice) <= len(adapters):
        print("Invalid adapter selection.")
        return None
    return adapters[int(choice) - 1]


def _choose_dns_servers() -> tuple[str, tuple[str, ...]] | None:
    print("\nDNS configuration:")
    print("1. Cloudflare (1.1.1.1, 1.0.0.1)")
    print("2. Google (8.8.8.8, 8.8.4.4)")
    print("3. Custom IPv4/IPv6 addresses")
    print("4. Automatic DNS (DHCP)")
    print("5. Restore saved DNS settings")
    print("0. Return")

    choice = input("Choose an option: ").strip()
    if choice == "0":
        return None
    if choice in _PRESETS:
        return _PRESETS[choice]
    if choice == "3":
        raw_addresses = input("Enter DNS IP addresses separated by commas: ")
        try:
            addresses = windows_dns.normalize_dns_addresses(raw_addresses)
        except ValueError as exc:
            print(f"Invalid DNS addresses: {exc}")
            return None
        return "Custom", addresses
    if choice == "4":
        return "Automatic (DHCP)", ()
    if choice == "5":
        return "Restore saved DNS settings", ()

    print("Invalid option.")
    return None


def _restore_saved_dns() -> None:
    backups = windows_dns.load_backups()
    if not backups:
        print("There are no saved DNS settings to restore.")
        return

    print("\nSaved DNS configurations:")
    for backup in backups:
        ipv4 = ", ".join(backup.ipv4_static_dns) or "DHCP"
        ipv6 = ", ".join(backup.ipv6_static_dns) or "DHCP"
        print(
            f"Interface {backup.interface_index} - {backup.name}: "
            f"IPv4 {ipv4}; IPv6 {ipv6}"
        )

    selected = input("Interface index to restore (or 0 to cancel): ").strip()
    if selected == "0":
        return
    if not selected.isdigit():
        print("Enter a valid interface index.")
        return

    interface_index = int(selected)
    backup = next(
        (item for item in backups if item.interface_index == interface_index),
        None,
    )
    if backup is None:
        print("No saved configuration exists for that interface.")
        return
    if input("Restore this configuration? [y/N]: ").strip().lower() != "y":
        print("No changes were made.")
        return
    if not windows_dns.is_running_as_admin():
        print(
            "Administrator privileges are required. "
            "Close this program and run it as administrator."
        )
        return

    try:
        windows_dns.restore_dns_configuration(
            backup.interface_index,
            backup.ipv4_static_dns,
            backup.ipv6_static_dns,
        )
    except (OSError, windows_dns.WindowsDnsError) as exc:
        print(f"Could not fully restore DNS settings: {exc}")
        print("The saved backup was kept; settings may have been partially restored.")
        return
    try:
        windows_dns.delete_backup(backup.interface_index)
    except windows_dns.WindowsDnsError as exc:
        print(f"DNS settings were restored, but the saved backup could not be removed: {exc}")
        return

    print(f"Restored the saved DNS settings for {backup.name}.")


def show() -> None:
    if not windows_dns.is_windows():
        print("\nSetting DNS is supported only on Windows.")
        input("Press Enter to return to the main menu...")
        return

    selection = _choose_dns_servers()
    if selection is None:
        return
    label, addresses = selection

    if label == "Restore saved DNS settings":
        try:
            _restore_saved_dns()
        except windows_dns.WindowsDnsError as exc:
            print(f"Could not read saved DNS settings: {exc}")
        return

    try:
        adapters = windows_dns.list_active_adapters()
    except (OSError, windows_dns.WindowsDnsError) as exc:
        print(f"\nCould not list network adapters: {exc}")
        input("Press Enter to return to the main menu...")
        return

    if not adapters:
        print("\nNo active network adapters were found.")
        input("Press Enter to return to the main menu...")
        return

    adapter = _choose_adapter(adapters)
    if adapter is None:
        return

    server_summary = ", ".join(addresses) if addresses else "Automatic (DHCP)"
    print(f"\nAdapter: {adapter.name}")
    print(f"New DNS: {server_summary}")
    if addresses:
        print("Unspecified address families will remain unchanged.")
    else:
        print("Both IPv4 and IPv6 will use DHCP-provided DNS.")
    if input("Apply this change? [y/N]: ").strip().lower() != "y":
        print("No changes were made.")
        return

    if not windows_dns.is_running_as_admin():
        print(
            "Administrator privileges are required. "
            "Close this program and run it as administrator."
        )
        return

    try:
        windows_dns.save_backup(adapter)
    except (OSError, windows_dns.WindowsDnsError, ValueError) as exc:
        print(f"Could not save the previous DNS settings: {exc}")
        print("No DNS changes were made.")
        return

    try:
        windows_dns.set_dns_servers(adapter.interface_index, addresses)
    except (OSError, windows_dns.WindowsDnsError, ValueError) as exc:
        print(f"Could not fully apply DNS settings: {exc}")
        print("The saved backup was kept; settings may have been partially changed.")
        return

    print(f"{label} DNS settings applied to {adapter.name}.")
    print("The previous persistent DNS configuration was saved for later restoration.")
