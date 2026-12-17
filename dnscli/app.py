from dnscli.pages import developer, set_dns, tutorial


def run() -> None:
    while True:
        print("\n=== DNS CLI ===")
        print("1. Set DNS")
        print("2. Tutorial")
        print("3. Developer")
        print("4. Exit")

        choice = input("Choose an option (1-4): ").strip()

        if choice == "1":
            set_dns.show()
        elif choice == "2":
            tutorial.show()
        elif choice == "3":
            developer.show()
        elif choice == "4":
            print("Goodbye!")
            return
        else:
            print("Invalid option. Please choose a number from 1 to 4.")
