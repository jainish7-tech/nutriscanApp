
import pandas as pd
from pathlib import Path

SOURCE_DIR = Path("dataset/raw_sources")

def report(name, df):
    print("\n" + "=" * 55)
    print("FILE:", name)
    print("=" * 55)

    print("Total rows:", len(df))
    print("Total columns:", len(df.columns))

    print("\nCOLUMN NAMES:")
    for col in df.columns:
        print("-", col)

    print("\nMISSING VALUES:")
    missing = df.isnull().sum()
    print(missing[missing > 0].to_string() or "No missing values")

    print("\nDUPLICATE ROWS:", df.duplicated().sum())

    print("\nFIRST 3 RECORDS:")
    print(df.head(3).to_string(index=False))


# 1. Inspect PackSense CSV
csv_file = SOURCE_DIR / "packsense_india_raw.csv"

print("\nINSPECTING PACKSENSE INDIA...")

try:
    try:
        df_csv = pd.read_csv(csv_file, encoding="utf-8-sig")
    except UnicodeDecodeError:
        df_csv = pd.read_csv(csv_file, encoding="latin1")

    report("PackSense India CSV", df_csv)

except Exception as error:
    print("CSV ERROR:", error)


# 2. Inspect INDB Excel workbook
excel_file = SOURCE_DIR / "Anuvaad_INDB_2024.11.xlsx"

print("\n\nINSPECTING INDIAN NUTRIENT DATABANK...")

try:
    excel = pd.ExcelFile(excel_file)

    print("\nWORKBOOK SHEETS:")
    print(excel.sheet_names)

    for sheet in excel.sheet_names:
        df_excel = pd.read_excel(
            excel_file,
            sheet_name=sheet
        )

        report("INDB - " + sheet, df_excel)

except Exception as error:
    print("EXCEL ERROR:", error)


print("\n\nSOURCE INSPECTION COMPLETED!")
