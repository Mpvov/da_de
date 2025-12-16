import os
import certifi
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()


def simulate_global5050_changes():
    mongo_uri = os.getenv("MONGO_URI")
    client = MongoClient(mongo_uri, tlsCAFile=certifi.where())
    db = client["testing_db"]

    print("--- SIMULATION: DAMAGING GLOBAL 5050 DATA ---")

    # 1. Delete latest records for specific countries in 'summary_collection'
    # Since we might not know exact dates, we delete all records for 2023 for a specific country
    target_country = "Australia"

    # Assuming 'date' is stored as ISODate objects.
    # We'll just delete the last 5 entries sorted by date descending for Australia

    # Find IDs to delete
    cursor = db.summary_collection.find(
        {"country": target_country},
        {"_id": 1}
    ).sort("date", -1).limit(5)

    ids_to_delete = [doc["_id"] for doc in cursor]

    if ids_to_delete:
        res1 = db.summary_collection.delete_many({"_id": {"$in": ids_to_delete}})
        print(f"[DELETED] {res1.deleted_count} latest summary records for {target_country}.")
    else:
        print(f"[SKIP] No summary records found for {target_country}.")

    # 2. Modify Age/Sex Collections (Simulate a data correction)
    # We will find a record for 'Australia' and change the male cases count to -999
    target_country_agesex = "Australia"

    collections = ["case_agesex_collection", "death_agesex_collection", "vac_agesex_collection"]

    for col_name in collections:
        res = db[col_name].update_one(
            {"country": target_country_agesex},  # Find any record for Australia
            {"$set": {"populationin1000sM": -999}}  # Corrupt the data
        )
        if res.modified_count > 0:
            print(f"[MODIFIED] Corrupted 1 record in {col_name} for {target_country_agesex}.")

    print("\nSimulation Complete. Run 'il_global5050.py' now to fix these issues.")
    client.close()


if __name__ == "__main__":
    simulate_global5050_changes()