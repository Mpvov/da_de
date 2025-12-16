import os
import certifi
from pymongo import MongoClient
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()


def simulate_dies_changes():
    mongo_uri = os.getenv("MONGO_URI")
    client = MongoClient(mongo_uri, tlsCAFile=certifi.where())
    db = client["testing_db"]

    print("--- SIMULATION: DAMAGING DISEASE.SH DATA ---")

    # 1. Delete last 30 days of data from 'disease_data' and 'vac_data'
    # We calculate the cutoff date
    cutoff_date = datetime(2023,3,10) - timedelta(days=30)

    # Mongo queries
    query = {"date": {"$gte": cutoff_date}}

    res1 = db.disease_data.delete_many(query)
    print(f"[DELETED] {res1.deleted_count} records from 'disease_data' (Last 30 days).")

    # We calculate the cutoff date
    cutoff_date = datetime(2025, 7, 22) - timedelta(days=30)

    # Mongo queries
    query = {"date": {"$gte": cutoff_date}}
    res2 = db.vac_data.delete_many(query)

    print(f"[DELETED] {res2.deleted_count} records from 'vac_data' (Last 30 days).")

    # 2. Modify 'countries' collection (Simulate outdated/wrong data)
    # We will pick a few countries and set their cases to 0
    target_countries = ["Vietnam", "USA", "India"]

    res3 = db.countries.update_many(
        {"country": {"$in": target_countries}},
        {"$set": {"cases": 0, "active": 0}}  # Setting obviously wrong values
    )
    print(f"[MODIFIED] {res3.modified_count} countries set to 0 cases (Vietnam, USA, India).")

    print("\nSimulation Complete. Run 'il_dies.py' now to fix these issues.")
    client.close()


if __name__ == "__main__":
    simulate_dies_changes()