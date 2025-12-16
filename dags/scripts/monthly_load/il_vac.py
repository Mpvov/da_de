import os
import pandas as pd
import certifi
from pymongo import MongoClient, UpdateOne
from dotenv import load_dotenv
from datetime import timedelta
# Load environment variables
load_dotenv()


def load_data(filepath):
    """
    Loads data from a CSV file and returns a DataFrame.
    """
    print(f"Loading data from: {filepath}...")
    if not os.path.exists(filepath):
        print(f"ERROR: File not found at path '{filepath}'")
        return None

    df = pd.read_csv(filepath)
    print("Data loaded successfully!")
    return df


def perform_validation_checks(df):
    """
    Applies strict validation rules: Completeness, Consistency, Accuracy.
    """
    print("\n--- EXECUTING VALIDATION CHECKS ---")

    # Check 1: Key Integrity (Crucial for Incremental Load)
    if df['date'].isnull().any() or df['location'].isnull().any():
        print("[CRITICAL] FAILED: Found missing 'date' or 'location'. Cannot perform Upsert safely.")
        return False

    # Check 2: Duplicates
    # For incremental load, we must ensure the source itself doesn't have duplicates for the same key
    duplicates = df.duplicated(subset=['location', 'date']).sum()
    if duplicates > 0:
        print(f"[WARNING] Found {duplicates} duplicate location/date pairs in CSV. Keeping last entry.")
        # Logic to handle this could be added here, but for now we warn

    print("Validation passed.")
    return True


def clean_and_preprocess(df):
    """
    Performs data cleaning and preprocessing steps.
    """
    print("\n--- Starting data cleaning and preprocessing ---")

    # 1. Standardize Dates
    df['date'] = pd.to_datetime(df['date'], errors='coerce')
    df.dropna(subset=['date'], inplace=True)

    # 2. Sort (Good practice for bulk writes to keep indexes happy)
    df = df.sort_values(by=['location', 'date'])

    # 3. Deduplicate (Critical for unique index)
    # If the CSV has two rows for "Vietnam, 2023-01-01", we keep the last one
    df = df.drop_duplicates(subset=['location', 'date'], keep='last')

    # 4. Handle Missing Data
    print("   - Applying 'forward-fill' method per location group...")
    df = df.groupby('location', group_keys=False).apply(lambda group: group.ffill())
    df.fillna(0, inplace=True)

    print("Preprocessing complete!")
    return df


def get_latest_dates_from_db(collection):
    """
    Returns a dictionary: { "Vietnam": timestamp, "USA": timestamp, ... }
    representing the max date stored for each location.
    """
    print("Fetching latest dates from MongoDB...")
    pipeline = [
        {"$group": {
            "_id": "$location",
            "max_date": {"$max": "$date"}
        }}
    ]
    results = list(collection.aggregate(pipeline))
    return {item["_id"]: item["max_date"] for item in results}


def filter_incremental_data(df, db_dates, buffer_days=30):
    """
    Filters the dataframe to keep only rows newer than (DB_Max_Date - Buffer).
    """
    print(f"Filtering data (Buffer: {buffer_days} days)...")

    # Pre-calculate cutoff dates for each country
    # If country not in DB, use a very old date (Pd.Timestamp.min)
    default_date = pd.Timestamp.min

    # We add a 'cutoff_date' column to the DF based on location
    # This is much faster than iterating rows

    # 1. Map locations to their cutoff dates
    cutoff_map = {}
    for loc, max_date in db_dates.items():
        if pd.notnull(max_date):
            cutoff_map[loc] = max_date - timedelta(days=buffer_days)
        else:
            cutoff_map[loc] = default_date

    # 2. Apply map (If location is new, use default_date)
    df['cutoff'] = df['location'].map(cutoff_map).fillna(default_date)

    # 3. Filter: Keep if Row Date >= Cutoff
    df_filtered = df[df['date'] >= df['cutoff']].copy()

    # Cleanup
    df_filtered.drop(columns=['cutoff'], inplace=True)

    print(f"Reduced dataset from {len(df)} to {len(df_filtered)} rows.")
    return df_filtered

def batch_upsert(collection, data, unique_keys):
    """
    Performs specific UpdateOne operations in batches.
    """
    if not data:
        return

    operations = []
    batch_size = 2000

    print(f"Starting incremental upsert of {len(data)} records...")

    for record in data:
        # Build filter dynamically (e.g., location='Vietnam', date='2021-01-01')
        filter_query = {k: record.get(k) for k in unique_keys}

        # "$set" ensures we update existing fields or create new ones
        operations.append(
            UpdateOne(filter_query, {"$set": record}, upsert=True)
        )

        # Flush batch
        if len(operations) == batch_size:
            collection.bulk_write(operations)
            print(f"   - Processed {batch_size} records...")
            operations = []

    # Flush remaining
    if operations:
        collection.bulk_write(operations)
        print(f"   - Processed final {len(operations)} records.")


def save_to_mongodb_incremental(df, connection_string, db_name, collection_name):
    """
    Orchestrates the incremental load.
    """
    print(f"\n--- Saving to MongoDB ({collection_name}) ---")
    try:
        client = MongoClient(connection_string, tlsCAFile=certifi.where())
        db = client[db_name]
        collection = db[collection_name]

        # 1. Get Watermarks
        db_dates = get_latest_dates_from_db(collection)

        # 2. Filter Data
        df_incremental = filter_incremental_data(df, db_dates, buffer_days=30)

        if not df_incremental.empty:
            records = df_incremental.to_dict(orient='records')
            batch_upsert(collection, records, unique_keys=['location', 'date'])
        else:
            print("No new data to load.")

        # Ensure Index exists for performance
        print("Ensuring indexes...")
        collection.create_index([("location", 1), ("date", -1)], unique=True)

        print("Incremental Load Complete.")
        client.close()

    except Exception as e:
        print(f"ERROR: Could not save to MongoDB. Error: {e}")


def main():
    input_filepath = '../vaccinations.csv'

    # Retrieve securely from environment variables
    MONGO_URI = os.getenv("MONGO_URI")
    DB_NAME = os.getenv("MONGO_DB_NAME", "testing_db")
    COLLECTION_NAME = "vaccinations_cleaned"

    if not MONGO_URI:
        print("Error: MONGO_URI not found in environment variables.")
        return

    df = load_data(input_filepath)

    if df is not None:
        df_cleaned = clean_and_preprocess(df)

        if perform_validation_checks(df_cleaned):
            save_to_mongodb_incremental(df_cleaned, MONGO_URI, DB_NAME, COLLECTION_NAME)


if __name__ == '__main__':
    main()