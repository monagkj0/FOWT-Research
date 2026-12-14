# %% IMPORTS

import pickle
from pathlib import Path

import pandas as pd


# %% PATHS

DATA_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = DATA_ROOT.parent.parent
DATA_YEAR = 2020
HYBRID_COST_CASE = "min_hybrid_cost"
RESULTS_ROOT = (
    PROJECT_ROOT
    / "output"
    / HYBRID_COST_CASE
    / str(DATA_YEAR)
)
RESULTS_ROOT.mkdir(parents=True, exist_ok=True)


def create_comparison_workbook(celtic_zone):
    zone_results_root = RESULTS_ROOT / celtic_zone
    zone_results_root.mkdir(parents=True, exist_ok=True)
    results_path = (
        zone_results_root
        / f"results_4_scenarios_celtic_{DATA_YEAR}_{celtic_zone}_{HYBRID_COST_CASE}.pkl"
    )
    with results_path.open("rb") as results_file:
        results = pickle.load(results_file)

    df = pd.DataFrame(results)

    df["curtailment_TWh"] = df["curtailment"].apply(
        lambda table: table.drop(
            index="Total",
            columns="Total",
            errors="ignore",
        ).sum().sum() / 1e6
    )

    storage_technologies = ["Battery", "Air Storage", "Pumped Hydro", "DSF"]
    df["storage_discharge_TWh"] = df["dispatch_per_generator_bus"].apply(
        lambda table: table["Total"]
        .reindex(storage_technologies)
        .fillna(0)
        .sum()
        / 1e6
    )

    fossil_fuel_carriers = [
        "CCGT",
        "OCGT",
        "Gas engines",
        "Diesel engines",
        "CHP",
    ]
    df["fossil_fuel_generation_TWh"] = df["dispatch_per_generator_bus"].apply(
        lambda table: table["Total"]
        .reindex(fossil_fuel_carriers)
        .fillna(0)
        .sum()
        / 1e6
    )

    comparison = pd.DataFrame(
        {
            "Scenario": df["scenario"],
            "System cost (£bn/year)": df["system_cost"],
            "Investment cost (£bn/year)": df["investment_cost"],
            "Dispatch cost (£bn/year)": df["dispatch_cost"],
            "Curtailment (TWh)": df["curtailment_TWh"],
            "Storage discharge (TWh)": df["storage_discharge_TWh"],
            "Fossil fuel generation (TWh)": df["fossil_fuel_generation_TWh"],
            "CO2 emissions (Mt)": df["emissions"] / 1e6,
        }
    ).set_index("Scenario")

    baseline = comparison.loc["Baseline"]
    absolute_change = comparison - baseline
    percentage_change = (
        absolute_change / baseline.replace(0, float("nan"))
    ) * 100
    percentage_change.columns = [
        column.split(" (")[0] + " change (%)"
        for column in percentage_change.columns
    ]

    hybrid_vs_wind = (
        comparison.loc["Hybrid"] - comparison.loc["Floating Offshore Wind"]
    )
    hybrid_vs_wind_pct = (
        hybrid_vs_wind
        / comparison.loc["Floating Offshore Wind"].replace(0, float("nan"))
    ) * 100

    output_path = (
        zone_results_root
        / f"baseline_comparison_{DATA_YEAR}_{celtic_zone}_{HYBRID_COST_CASE}.xlsx"
    )
    with pd.ExcelWriter(output_path) as writer:
        comparison.round(4).to_excel(writer, sheet_name="Absolute Values")
        absolute_change.round(4).to_excel(
            writer,
            sheet_name="Change from Baseline",
        )
        percentage_change.round(4).to_excel(
            writer,
            sheet_name="Percentage Change",
        )
        pd.DataFrame(
            {
                "Absolute change": hybrid_vs_wind,
                "Percentage change (%)": hybrid_vs_wind_pct,
            }
        ).round(4).to_excel(writer, sheet_name="Hybrid vs Wind")

    print(f"Comparison tables saved to: {output_path}")


for zone in ("z1", "z6"):
    create_comparison_workbook(zone)



