"""Calculate and plot the economic break-even cost of hybrid wind-wave energy."""

# %% IMPORTS

import pandas as pd
import numpy as np
import pickle
import matplotlib.pyplot as plt
from pathlib import Path


# %% USER INPUTS

DATA_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = DATA_ROOT.parent.parent
CELTIC_ZONE = "z6"
DATA_YEAR = 2020

max_results = (
    PROJECT_ROOT
    / "output"
    / "max_hybrid_cost"
    / str(DATA_YEAR)
    / f"{CELTIC_ZONE}"
    / f"results_4_scenarios_celtic_{DATA_YEAR}_{CELTIC_ZONE}_max_hybrid_cost.pkl"
)
min_results = (
    PROJECT_ROOT
    / "output"
    / "min_hybrid_cost"
    / str(DATA_YEAR)
    / f"{CELTIC_ZONE}"
    / f"results_4_scenarios_celtic_{DATA_YEAR}_{CELTIC_ZONE}_min_hybrid_cost.pkl"
)
output_plots = DATA_ROOT / "cost_analysis"
output_plots.mkdir(parents=True, exist_ok=True)

# Standalone wave cost assumptions (same as optimisation script)
wave_capex = (150 + 3600 + (5800/9)) * 1000  # £/MW
wave_opex = 28300 + 8300 + 22500             # £/MW/year
r_wave = 0.084                              # Hurdle rate
n_wave = 20                                 # Lifetime (years)
wave_capacity = 103 + 140                   # Total installed wave capacity (MW)

# Calculate annualised standalone wave cost
crf_wave = r_wave / (1 - (1 + r_wave)**-n_wave) if r_wave != 0 else 1/n_wave
cap_wave = wave_capex * crf_wave + wave_opex


# %% LOAD RESULTS

with open(max_results, "rb") as f:
    df_max = pd.DataFrame(pickle.load(f)).set_index("scenario")

with open(min_results, "rb") as f:
    df_min = pd.DataFrame(pickle.load(f)).set_index("scenario")

# Annual system costs (£bn/year)
wind_cost = df_max.loc["Floating Offshore Wind", "system_cost"]
hybrid_max = df_max.loc["Hybrid", "system_cost"]
hybrid_min = df_min.loc["Hybrid", "system_cost"]


# %% VALIDATE COST RELATIONSHIP

# Expected cost difference based on fixed installed wave capacity
expected_difference = cap_wave * wave_capacity / 1e9                #additional annual system cost = Standalone annualised WEC cost	£/MW/year * Installed wave capacity (MW) #### convert to £bn/year with / 1e9
actual_difference = hybrid_max - hybrid_min                         #actual system cost increase between optimization runs with max and min hybrid costs input

difference_matches = np.isclose(
    actual_difference, expected_difference, rtol=1e-6, atol=1e-9
)

wind_matches = np.isclose(
    wind_cost, df_min.loc["Floating Offshore Wind", "system_cost"]
)

print(f"Expected cost difference: £{expected_difference:.6f} bn/year")
print(f"Actual cost difference:   £{actual_difference:.6f} bn/year")
print(f"Linear cost relationship matches: {difference_matches}")
print(f"Floating wind costs match: {wind_matches}")

if not difference_matches or not wind_matches:
    raise ValueError("Cost validation failed. Check results and assumptions.")


# %% BREAK-EVEN COST ANALYSIS

# Maximum annualised WEC cost that can be added due to the total system savings
wave_break_even = (wind_cost - hybrid_min) * 1e9 / wave_capacity            

# Proportion of standalone WEC cost that can be justified
break_even_fraction = wave_break_even / cap_wave
required_reduction = (1 - break_even_fraction) * 100

# Maximum upfront WEC CAPEX, assuming unchanged annual OPEX
wave_capex_break_even = (wave_break_even - wave_opex) / crf_wave

print(f"\nCeltic Sea connection: {CELTIC_ZONE}")
print(f"Floating wind system cost: £{wind_cost:.4f} bn/year")
print(f"Minimum hybrid system cost: £{hybrid_min:.4f} bn/year")
print(f"Maximum hybrid system cost: £{hybrid_max:.4f} bn/year")

print(f"\nStandalone WEC cost: £{cap_wave:,.2f}/MW/year")
print(f"Break-even WEC cost: £{wave_break_even:,.2f}/MW/year")
print(f"Justifiable WEC cost: {break_even_fraction * 100:.2f}%")
print(f"Required cost reduction: {required_reduction:.2f}%")
print(f"Break-even WEC CAPEX: £{wave_capex_break_even:,.2f}/MW")


# %% BREAK-EVEN COST PLOT

# Vary additional WEC cost from zero to full standalone cost
wave_cost_range = np.linspace(0, cap_wave, 100)

# System cost increases linearly because wave capacity is fixed
hybrid_cost_range = hybrid_min + wave_cost_range * wave_capacity / 1e9

fig, ax = plt.subplots(figsize=(8, 5))

ax.plot(wave_cost_range / 1000, hybrid_cost_range,
        linewidth=2, label="Hybrid")

ax.axhline(wind_cost, color="black", linestyle="--",
           label="Floating Offshore Wind")

# Mark break-even point if within the investigated cost range
if 0 <= wave_break_even <= cap_wave:
    ax.axvline(wave_break_even / 1000, color="grey", linestyle=":")
    ax.scatter(wave_break_even / 1000, wind_cost,
               color="black", zorder=5, label="Break-even")

ax.set_xlabel("Annualised WEC cost (£k/MW/year)")
ax.set_ylabel("Annual system cost (£bn/year)")
ax.set_title(f"Hybrid economic break-even – Celtic Sea {CELTIC_ZONE}",
             fontweight="bold")
ax.ticklabel_format(axis="y", style="plain", useOffset=False)
ax.legend()

fig.tight_layout()
fig.savefig(output_plots / f"hybrid_break_even_{CELTIC_ZONE}.svg",
            bbox_inches="tight")
plt.show()