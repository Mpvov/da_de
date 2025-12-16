import os
import certifi
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()


def simulate_vac_changes():
    mongo_uri = os.getenv("MONGO_URI")
    client = MongoClient(mongo_uri, tlsCAFile=certifi.where())
    db = client["testing_db"]
    collection = db["vaccinations_cleaned"]

    print("--- SIMULATION: DAMAGING VACCINATION DATA ---")

    # 1. Identify the absolute latest date in the database
    latest_record = collection.find_one(sort=[("date", -1)])

    if not latest_record:
        print("Collection is empty. Nothing to delete.")
        return

    latest_date = latest_record["date"]
    print(f"Latest date found in DB: {latest_date}")

    # 2. Delete ALL records matching this date
    res = collection.delete_many({"date": latest_date})

    print(f"[DELETED] {res.deleted_count} records for date {latest_date}.")

    # 3. Corrupt one specific old record to test the 'Update' part of Upsert
    # Find a record for 'World' on an old date
    old_record = collection.find_one({"location": "World"})
    if old_record:
        # Change 'total_vaccinations' to a wrong number
        collection.update_one(
            {"_id": old_record["_id"]},
            {"$set": {"total_vaccinations": 0}}
        )
        print(f"[MODIFIED] Corrupted 'World' data for {old_record.get('date')} (set total_vaccinations=0).")

    print("\nSimulation Complete. Run 'il_vac.py' now to Restore deleted records and Fix corrupted ones.")
    client.close()


if __name__ == "__main__":
    simulate_vac_changes()