"""Remove all managers, employees, and attendance. Keeps table structure."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import clear_all_data, connect, init_schema


def main():
    db = connect()
    init_schema(db)
    clear_all_data(db)
    db.close()
    print("Done. All managers, employees, and attendance records were deleted.")


if __name__ == "__main__":
    main()
