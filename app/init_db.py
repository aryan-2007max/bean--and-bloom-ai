
from app.database import initialize_database, import_menu
from app.menu_data import CATEGORIES, MENU_ITEMS


def main():
    print("Initializing Bean & Bloom database...")

    initialize_database()

    print("Importing cafe menu...")

    import_menu(CATEGORIES, MENU_ITEMS)

    print("Menu import completed!")


if __name__ == "__main__":
    main()
