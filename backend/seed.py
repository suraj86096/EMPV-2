from database import init_db


if __name__ == "__main__":
    init_db()
    print("Database and default Admin are ready (credentials come from EMP_ADMIN_EMAIL and EMP_ADMIN_PASSWORD, when set).")
