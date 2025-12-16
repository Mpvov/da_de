import os
import copy
import requests
import pandas as pd
import certifi
from pymongo import MongoClient, UpdateOne
from dotenv import load_dotenv

load_dotenv()


# --- API Fetching ---
def fetch_data():
    try:
        print("Fetching global summary...")
        global_hist_url = "https://api.global5050.org/api/v1/summary?data=historic"
        summary_resp = requests.get(global_hist_url).json()

        print("Fetching age/sex data...")
        global_agesex_url = "https://api.global5050.org/api/v1/agesex"
        agesex_resp = requests.get(global_agesex_url).json()

        return summary_resp["data"], agesex_resp["data"]
    except Exception as e:
        print(f"Error: {e}")
        return None, None

def global_agesex_convert_date_time(data):
    """Converts date strings to datetime objects in the nested dictionary."""
    # Note: We filter for 'VacsbyAgeSex' existence to identify valid countries
    valid_countries = []
    for country, categories in data.items():
        if "VacsbyAgeSex" in categories:
            valid_countries.append(country)

    processed_data = {}
    for country, categories in data.items():
        if country in valid_countries:
            processed_data[country] = {}
            for typ, record_list in categories.items():
                new_list = []
                for rec in record_list:
                    rec['date'] = pd.to_datetime(rec['date'], format="mixed")
                    new_list.append(rec)
                processed_data[country][typ] = new_list

    return processed_data


def global_summary_convert_date_time(data):
    """Converts date strings to datetime objects in the summary data."""
    processed_data = copy.deepcopy(data)
    for country, records in processed_data.items():
        for rec in records:
            for key, value in rec.items():
                if "date" in key.lower() and value:
                    rec[key] = pd.to_datetime(value, format='mixed', errors='coerce')
                    if pd.isna(rec[key]):
                        rec[key] = ""
    return processed_data

def fill_data(records):
    def fill_recursive(current, previous):
        """Recursively fill empty strings in current with values from previous."""
        if not isinstance(current, dict):
            # Fill missing leaf value
            if current == "" and previous != "":
                return previous
            else:
                return current

        filled = {}
        for key, value in current.items():
            prev_value = previous.get(key, "") if isinstance(previous, dict) else ""
            filled[key] = fill_recursive(value, prev_value)
        return filled

    if not records:
        return []

    filled_records = []
    prev_record = None
    prev_country = None

    for record in records:
        curr_country = record.get("country")

        # When country changes, reset previous record
        if curr_country != prev_country:
            prev_record = None
            prev_country = curr_country
            filled_records.append(record.copy())  # keep first record for each country unchanged
            prev_record = record
            continue

        # Fill missing values from previous record (same country)
        filled_record = fill_recursive(record, prev_record)
        filled_records.append(filled_record)
        prev_record = filled_record  # update previous

    return filled_records



def format_summary_data(data):
    """
    Maps the raw API data to the desired schema structure.
    """
    records = []

    # Base schema structure for reference
    base_schema = {
        "country": "", "country_code": "", "date": None,
        "population": {}, "testing": {}, "cases": {}, "deaths": {},
        "hospitalizations": {}, "icu_admissions": {},
        "infected_healthcare_workers": {}, "case_fatality_rate": {},
        "vaccinations": {"first_dose": {}, "second_dose": {}}
    }

    for country_key, recs in data.items():
        for rec in recs:
            # Deep copy to ensure a fresh structure for every record
            item = copy.deepcopy(base_schema)

            item["country"] = rec.get("country")
            item["country_code"] = rec.get("country_code")
            item["date"] = rec.get("date")

            item["population"] = {
                "total_in_thousands": rec.get("totpop2020"),
                "male_in_thousands": rec.get("malepop2020"),
                "female_in_thousands": rec.get("femalepop2020")
            }

            item["testing"] = {
                "date": rec.get("tests_date"),
                "male": rec.get("tests_male"),
                "female": rec.get("tests_female"),
                "male_percent": rec.get("tests_male_pct"),
                "female_percent": rec.get("tests_female_pct")
            }

            item["cases"] = {
                "date": rec.get("cases_date"),
                "total": rec.get("cases_total"),
                "total_sum_disaggregated": rec.get("cases_total_sum"),
                "male": rec.get("cases_male"),
                "female": rec.get("cases_female"),
                "male_percent": rec.get("cases_male_pct"),
                "female_percent": rec.get("cases_female_pct")
            }

            item["deaths"] = {
                "date": rec.get("deaths_date"),
                "total": rec.get("deaths_total"),
                "total_sum_disaggregated": rec.get("deaths_total_sum"),
                "male": rec.get("deaths_male"),
                "female": rec.get("deaths_female"),
                "male_percent": rec.get("deaths_male_pct"),
                "female_percent": rec.get("deaths_female_pct")
            }

            item["hospitalizations"] = {
                "date": rec.get("hosp_date"),
                "total": rec.get("hosp_total"),
                "male": rec.get("hosp_male"),
                "female": rec.get("hosp_female"),
                "male_percent": rec.get("hosp_male_pct"),
                "female_percent": rec.get("hosp_female_pct")
            }

            item["icu_admissions"] = {
                "date": rec.get("icu_date"),
                "total": rec.get("icu_total"),
                "male": rec.get("icu_male"),
                "female": rec.get("icu_female"),
                "male_percent": rec.get("icu_male_pct"),
                "female_percent": rec.get("icu_female_pct")
            }

            item["infected_healthcare_workers"] = {
                "date": rec.get("healthcare_date"),
                "total": rec.get("healthcare_total"),
                "male": rec.get("healthcare_male"),
                "female": rec.get("healthcare_female"),
                "male_percent": rec.get("healthcare_male_pct"),
                "female_percent": rec.get("healthcare_female_pct")
            }

            item["case_fatality_rate"] = {
                "date": rec.get("cfr_date"),
                "total_percent": rec.get("cfr_pct_tot"),
                "male_percent": rec.get("cfr_pct_male"),
                "female_percent": rec.get("cfr_pct_female"),
                "male_to_female_ratio": rec.get("cfr_ratio")
            }

            item["vaccinations"]["first_dose"] = {
                "date": rec.get("vac1_date"),
                "total": rec.get("vac1_total"),
                "male": rec.get("vac1_male"),
                "female": rec.get("vac1_female"),
                "male_percent": rec.get("vac1_male_pct"),
                "female_percent": rec.get("vac1_female_pct")
            }

            item["vaccinations"]["second_dose"] = {
                "date": rec.get("vac2_date"),
                "total": rec.get("vac2_total"),
                "male": rec.get("vac2_male"),
                "female": rec.get("vac2_female"),
                "male_percent": rec.get("vac2_male_pct"),
                "female_percent": rec.get("vac2_female_pct")
            }

            records.append(item)
    return records


def format_agesex_data(data):
    """Formatted Age/Sex data for Cases, Deaths, and Vaccinations."""
    case_records = []
    death_records = []
    vac_records = []

    for country_name, categories in data.items():
        for typ, recordlst in categories.items():
            if typ == "CasebyAgeSex":
                for record in recordlst:
                    case_records.append({
                        "country": record.get("country"),
                        "date": record.get("date"),
                        "age_begin": record.get("age_begin"),
                        "age_end": record.get("age_end"),
                        "casesF": record.get("casesF"),
                        "casesM": record.get("casesM"),
                        "populationin1000sF": record.get("populationin1000sF"),
                        "populationin1000sM": record.get("populationin1000sM")
                    })
            elif typ == "DeathsbyAgeSex":
                for record in recordlst:
                    death_records.append({
                        "country": record.get("country"),
                        "date": record.get("date"),
                        "age_begin": record.get("age_begin"),
                        "age_end": record.get("age_end"),
                        "deathsF": record.get("deathsF"),
                        "deathsM": record.get("deathsM"),
                        "populationin1000sF": record.get("populationin1000sF"),
                        "populationin1000sM": record.get("populationin1000sM")
                    })
            elif typ == "VacsbyAgeSex":
                for record in recordlst:
                    vac_records.append({
                        "country": record.get("country"),
                        "date": record.get("date"),
                        "age_begin": record.get("age_begin"),
                        "age_end": record.get("age_end"),
                        "populationin1000sF": record.get("populationin1000sF"),
                        "populationin1000sM": record.get("populationin1000sM"),
                        "vac1": {
                            "vacsF": record.get("vacsF"),
                            "vacsM": record.get("vacsM"),
                            "vacs_any_percent_F": record.get("vacs_any_percent_F"),
                            "vacs_any_percent_M": record.get("vacs_any_percent_M"),
                        },
                        "vac2": {
                            "vacsF": record.get("vacs2F"),
                            "vacsM": record.get("vacs2M"),
                            "vacs_any_percent_F": record.get("vacs_2_percent_F"),
                            "vacs_any_percent_M": record.get("vacs_2_percent_M"),
                        }
                    })
    return case_records, death_records, vac_records

# --- INCREMENTAL LOAD LOGIC ---

def batch_upsert(collection, data, unique_keys):
    if not data: return

    operations = []
    batch_size = 2000

    print(f"Upserting {len(data)} records to {collection.name}...")

    for record in data:
        # Build filter based on keys
        # Example: {"country": "Vietnam", "date": 2023-01-01}
        filter_query = {k: record.get(k) for k in unique_keys}

        operations.append(
            UpdateOne(filter_query, {"$set": record}, upsert=True)
        )

        if len(operations) == batch_size:
            collection.bulk_write(operations)
            operations = []

    if operations:
        collection.bulk_write(operations)


def load_incremental(summary_data, agesex_data):
    mongo_uri = os.getenv("MONGO_URI")
    client = MongoClient(mongo_uri, tlsCAFile=certifi.where())
    db = client["testing_db"]

    # 1. Summary Data
    # Unique Key: Country + Date
    processed_summary = global_summary_convert_date_time(summary_data)
    # Note: Use the full format_summary_data function here
    formatted_summary = format_summary_data(processed_summary)
    filled_summary = fill_data(formatted_summary)

    batch_upsert(db["summary_collection"], filled_summary, ["country", "date"])

    # 2. Age/Sex Data
    # Unique Key: Country + Date + Age Group (Start/End)
    processed_agesex = global_agesex_convert_date_time(agesex_data)
    casedata, deathdata, vacdata = format_agesex_data(processed_agesex)

    # Keys identifying a specific age group record for a specific day
    age_keys = ["country", "date", "age_begin", "age_end"]

    batch_upsert(db["case_agesex_collection"], casedata, age_keys)
    batch_upsert(db["death_agesex_collection"], deathdata, age_keys)
    batch_upsert(db["vac_agesex_collection"], vacdata, age_keys)

    print("Incremental load complete.")
    client.close()


def main():
    summary_data, agesex_data = fetch_data()
    if summary_data and agesex_data:
        load_incremental(summary_data, agesex_data)


if __name__ == '__main__':
    main()