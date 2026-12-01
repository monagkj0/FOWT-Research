import numpy as np
import pandas as pd
from pathlib import Path
import matplotlib.pyplot as plt

# Scaling of historical demand data to modelling year demand
# Based on Pennock et al. (2023) "A modelling framework to quantify the power system benefits from ocean energy deployments"
# Equations 9-12 from the paper

folder = Path(__file__).parent
historic_uk_demand = pd.read_csv(folder / "neso_2020_demand.csv")

# If necessary, remove leap year data (29th February) from the historical demand data
# Remove any data labelled as 29-FEB-2020 in "SETTLEMENT_DATE" column
# historic_uk_demand = historic_uk_demand[historic_uk_demand["SETTLEMENT_DATE"] != "29-FEB-2020"]
historic_transmission_demand = historic_uk_demand["ND"].values

original_year = 2020
target_year = 2040

# Total annual and peak power demand - get from timeseries for the historical data
original_total_demand = historic_transmission_demand.sum() * 0.5 / 1000000 # TWh
original_peak_demand = historic_transmission_demand.max() / 1000 # GW
# original_total_demand = 294 # TWh
# original_peak_demand = 58 # GW
print(f"Original total demand: {original_total_demand} TWh")
print(f"Original peak demand: {original_peak_demand} GW")

# From NESO 2025 FES, taken for 2030 and Electric Engagement scenario, tab "Key stats"
target_total_demand = 616965/1000 # TWh; 344803TWh for 2030, 616965TWh for 2040
target_peak_demand = 112 #GW; 65GW for 2030, 112GW for 2040

# Constants for scaling demand to target year
k = 17520/2000
c1 = (target_total_demand - target_peak_demand * k) / (original_total_demand - original_peak_demand * k)
c2 = target_peak_demand - c1 * original_peak_demand

target_year_demand = c1 * historic_transmission_demand + c2

# Save the scaled demand data to a CSV file with half-hourly timestamps for the target year
timestamps = pd.date_range(start=f"{original_year}-01-01 00:00:00", end=f"{original_year}-12-31 23:30:00", freq='30min')

# Create a DataFrame and resample to hourly frequency
target_year_demand_hourly = pd.Series(target_year_demand, index=timestamps).resample('h').mean().values
new_timestamps = pd.date_range(start=f"{original_year}-01-01 00:00:00", end=f"{original_year}-12-31 23:00:00", freq='h')

# print(len(new_timestamps), len(target_year_demand_hourly))

scaled_demand_df = pd.DataFrame({
    "Time": new_timestamps,
    "Demand (MW)": target_year_demand_hourly
})
scaled_demand_df.to_csv(folder / f"scaled_demand_{target_year}_national_demand.csv", index=False)

# Plot the scaled demand data for the target year
plt.figure(figsize=(12, 6))
plt.plot(new_timestamps, target_year_demand_hourly, label=f"Scaled demand for {target_year}")
plt.xlabel("Time")
plt.ylabel("Demand (MW)")
plt.title(f"Scaled UK National Demand for {target_year}")
plt.margins(x=0)
# Only keep months on the x-axis for clarity - Jan, Feb, Mar, Apr, May, Jun, Jul, Aug, Sep, Oct, Nov, Dec
plt.xticks(pd.date_range(start=f"{original_year}-01-01", end=f"{original_year}-12-31", freq='MS'))
plt.gca().set_xticklabels(['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'])
plt.savefig(folder / f"scaled_demand_{target_year}_national_demand.png", dpi=300)
plt.show()


# # Estimate difference between calculated demand and scaled demand provided in data_inputs_original.csv
# comparison_df = pd.read_csv("data_inputs_original.csv")

# print(len(comparison_df))

# # Remove leap year data (29th February) from the target year data just calculated
# target_year_comparison = target_year_demand_hourly[~((new_timestamps.month == 2) & (new_timestamps.day == 29))]

# difference = comparison_df["Demand"] - target_year_comparison
# mean_difference = np.mean(difference)
# print(f"Mean difference: {mean_difference} MW")
# rmse = np.sqrt(np.mean(difference**2))
# print(f"RMSE: {rmse} MW")

# comparison_timestamps = pd.date_range(start=f"{target_year}-01-01 00:00:00", end=f"{target_year}-12-31 23:00:00", freq='h')

# # Plot the two datasets for visual comparison

# plt.figure(figsize=(12, 6))
# plt.plot(comparison_timestamps, target_year_comparison, label="Scaled from 2020")
# plt.plot(comparison_timestamps, comparison_df["Demand"], label="Danny's input data")
# plt.xlabel("Time")
# plt.ylabel("Demand (MW)")
# plt.margins(x=0)
# # Only keep months on the x-axis for clarity - Jan, Feb, Mar, Apr, May, Jun, Jul, Aug, Sep, Oct, Nov, Dec
# plt.xticks(pd.date_range(start=f"{target_year}-01-01", end=f"{target_year}-12-31", freq='MS'))
# plt.gca().set_xticklabels(['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'])
# plt.title(f"Comparison of scaled demand data sets ({target_year})")
# plt.legend()
# plt.savefig(folder / f"scaled_demand_comparison_{target_year}_national_demand.png", dpi=300)
# plt.show()