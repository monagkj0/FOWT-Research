import math
from pathlib import Path
from scipy.io import loadmat
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
plt.rcParams["svg.fonttype"] = "none"
plt.rcParams["pdf.fonttype"] = 42
from scipy.integrate import quad
from scipy.optimize import brentq
from Load_cds_data import make_dataframe
from scipy.integrate import simpson
from wave_occurrence import (calculate_occurrence_matrix, save_occurrence_matrix,plot_wave_scatter)
from datetime import datetime 

# =====================================================
# constants and file setup
# =====================================================

g = 9.81  # m/s^2
rho = 1.225  # kg/m^3 for wind calculations

run_id = datetime.now().strftime("%Y-%m-%d")
DATA_ROOT = Path(r"C:\Users\sedm8052\Documents\FOWT Research")

# Copy of reference workbook containing Analysis_Config
SITE_INFO_FILE = DATA_ROOT / "Wind_Wave_Site_Info_with_Analysis_Config.xlsx"
SITE_SHEET = "Analysis_Config"

# Output folders
output_dir = DATA_ROOT / "Hourly_Results"
occurrence_dir = DATA_ROOT / "Occurrence_Matrices"
scatter_dir = DATA_ROOT / "Wave_Scatter_Diagrams"

output_dir.mkdir(exist_ok=True)
occurrence_dir.mkdir(exist_ok=True)
scatter_dir.mkdir(exist_ok=True)

PLOT_WAVE_SCATTER = True
SAVE_OCCURRENCE_MATRICES = True

# =====================================================
# Read site information
# =====================================================

site_df = pd.read_excel(SITE_INFO_FILE, sheet_name=SITE_SHEET)

# Only process sites marked Yes in the Active column
site_df = site_df.loc[
    site_df["Active"].astype(str).str.strip().str.casefold() == "yes"
].copy()

# Create a list of tuples for each site with relevant information
sites = list(site_df[[
    "Location",
    "ERA5 folder",
    "Latitude (deg)",
    "Longitude (deg)",
    "Water depth (m, positive)",
    "WEC response filename",
    "WEC response path (existing)"
]].itertuples(index=False, name=None))


# =====================================================
# Wind constants and reference power curve
# =====================================================

# I've calculated windspeed from the ERA5 data u100 and v100 values
reference_height = 100.0
kappa = 0.4  # von Karman constant

# values based on VolturnUS-S semisubmersible
hub_height = 150.0
D = 240  # m
A = np.pi * (D/2)**2  # m^2
cut_out = 25.0  # Assumption
rated_power = 15  # MW


# data from digitized plot
U_curve = np.array([
    3.544724567, 4.039868276, 4.38646988,
    5.244718472, 5.805880335, 7.274808184,
    7.703931221, 8.265095602, 8.479655861,
    8.809751668, 9.255383021, 10.2951828,
    11.33498509, 11.8466346, 12.35828158,
    13.15051202, 14.00876061, 16.17088915,
    18.31651189, 19.91747605
])

P_curve = np.array([
    0.452150263, 0.660080371, 0.923459776,
    1.866074572, 2.143314716, 5.137509112,
    5.761299435, 7.549496457, 8.034666708,
    8.672320942, 10.3496236, 13.26064511,
    14.66070815, 14.97953474, 15.21518843,
    15.29836079, 15.33994565, 15.33994565,
    15.32608491, 15.35380851
])


# =====================================================
# Find wind and wave data files for given site
# =====================================================

def find_files(folder):
    if not folder.is_dir():
        raise FileNotFoundError(f"Site folder not found: {folder}")

    sfc = sorted(folder.glob("**/*sfc*.nc"))
    wav = sorted(folder.glob("**/*wav*.nc"))

    if len(sfc) != 1 or len(wav) != 1:
        raise FileNotFoundError(
            f"Expected one *sfc*.nc and one *wav*.nc in {folder}; "
            f"found {len(sfc)} and {len(wav)}. Edit folder/files if needed."
        )

    return sfc[0], wav[0]


# =====================================================
# Functions for WEC power calculations (from WEC_Power_Output_Looped_Sites.py in OLD SCRIPTS folder)
# =====================================================

def PM_spectrum(freq, H, fp):
    S = ((H**2 / 4) * (1.057 * fp)**4 * freq**(-5) * np.exp(-1.25 * (fp / freq)**4))
    return S


def wavenumber(omega, h, g):
    """Solve omega^2 = g k tanh(k h) for k."""
    f = lambda k: g * k * np.tanh(k * h) - omega**2

    k_lower = omega**2 / g
    k_upper = k_lower / np.tanh(k_lower * h)
    return brentq(f, k_lower * (1 - 1e-9), k_upper * (1 + 1e-9))


def calculate_wec_power(df, npz_file, h, location, occurrence_data):
    
    if occurrence_data is None:
        raise ValueError("Occurrence matrix is unavailable")
    
    #### input values ####

    Hs_values = np.array(df['SWH'])
    Tp_values = np.array(df['T_p'])

    (f_ij, bins_Hs, bins_Tp, Hs_centers, Tp_centers) = occurrence_data

    M, N = f_ij.shape
    P_ij = np.zeros((M, N)) # power matrix for each sea state
    P_mean = 0

# Valid observations for hourly power assignment
    valid = (
        np.isfinite(Hs_values) &
        np.isfinite(Tp_values) &
        (Hs_values >= 0) &
        (Tp_values > 0)
    )

    if not np.any(f_ij > 0):
        raise ValueError("No valid sea states within matrix limits")

    # Find the bin with the highest occurrence probability
    i_max, j_max = np.unravel_index(
        np.argmax(f_ij),
        f_ij.shape
    )

    omega_r = 2 * np.pi / Tp_centers[j_max]
    k_r = wavenumber(omega_r, h, g)
    print(f"Most common Tp = {Tp_centers[j_max]:.2f} s -> omega = {omega_r:.3f} rad/s -> k = {k_r:.4f} rad/m")

    ########## load parameters for WEC geometry from WAMIT output file ############

    data = np.load(npz_file)
    omega_array = data['omega']
    P5_array = data['P5']
    freq_array = omega_array / (2 * np.pi)

    # loop through each sea state in occurrence matrix,
    # calculate power for each sea state and sum to get mean power
    for i in range(M):
        sum_N = 0
        H_i = Hs_centers[i]

        for j in range(N):
            if f_ij[i, j] == 0:
                continue

            fp_j = 1 / Tp_centers[j]
            S_ij = PM_spectrum(freq_array, H_i, fp_j)

            P_ij[i, j] = 2 * simpson(S_ij * P5_array, x=freq_array)
            sum_N += f_ij[i, j] * P_ij[i, j]

        P_mean += sum_N

    print("Mean WEC power:", P_mean, "W")

    # Add hourly power to dataframe
    P_hourly = np.full(len(df), np.nan)
    Hs_idx = np.searchsorted(bins_Hs, Hs_values, side="right") - 1
    Tp_idx = np.searchsorted(bins_Tp, Tp_values, side="right") - 1

    # Only use observations within the matrix limits
    valid_hourly = (
        valid &
        (Hs_values >= bins_Hs[0]) &
        (Hs_values <= bins_Hs[-1]) &
        (Tp_values >= bins_Tp[0]) &
        (Tp_values <= bins_Tp[-1])
    )

    Hs_idx = np.clip(Hs_idx, 0, len(Hs_centers) - 1)
    Tp_idx = np.clip(Tp_idx, 0, len(Tp_centers) - 1)

    # Assign each hour the power of its sea-state bin
    P_hourly[valid_hourly] = P_ij[Hs_idx[valid_hourly], Tp_idx[valid_hourly]]

    # Store in dataframe
    df["WEC_Power"] = P_hourly

    return df, P_mean, f_ij, P_ij, bins_Hs, bins_Tp, Hs_centers, Tp_centers


# =====================================================
# Calculate wind and wave power for each site
# =====================================================

all_power_curves = {}
all_cp_curves = {}
results = []

for site, folder_name, lat, lon, h, npz_filename, npz_path in sites:

    print(f"\n{'=' * 50}")
    print(f"Processing: {site}")
    print(f"{'=' * 50}")

    try:
        folder = DATA_ROOT / "ERA5 Data" / str(folder_name)

        # Find ERA5 data files
        wind_file, wave_file = find_files(folder)

        # Load ERA5 data once for both wind and wave calculations
        df = make_dataframe(str(wind_file), str(wave_file))

    except Exception as error:
        print(f"ERROR loading ERA5 data for {site}: {error}")
        results.append({
            "Location": site,
            "Latitude": lat,
            "Longitude": lon,
            "Mean WEC power (W)": np.nan,
            "Mean WEC power (kW)": np.nan,
            "Maximum WEC power (kW)": np.nan,
            "WEC capacity factor (%)": np.nan,
            "Valid WEC hours": 0,
            "Missing WEC hours": np.nan,
            "Geometry": "",
            "Mean wind power (MW)": np.nan,
            "FOWT Capacity factor (%)": np.nan,
            "Annual energy (GWh)": np.nan,
            "Wind Speed-Hs correlation": np.nan,
            "Wind Speed-Tp correlation": np.nan,
            "Hs-Tp correlation": np.nan,
            "Wind-WEC power correlation": np.nan,
            "WEC status": "Not run - ERA5 data error",
            "Wind status": f"Failed: {error}"
        })
    
        continue


    # -------------------------------------------------
    # Wave occurrence matrix and scatter diagram
    # -------------------------------------------------

    occurrence_data = None

    try:

        occurrence_data = calculate_occurrence_matrix(df)
        (f_ij, bins_Hs, bins_Tp, Hs_centers,Tp_centers) = occurrence_data

        if SAVE_OCCURRENCE_MATRICES:
            save_occurrence_matrix(f_ij, Hs_centers, Tp_centers, site, occurrence_dir)

        if PLOT_WAVE_SCATTER:
            plot_wave_scatter(f_ij, bins_Hs, bins_Tp, Hs_centers, Tp_centers, site, scatter_dir)

    except Exception as error:

        print(f"OCCURRENCE ERROR for {site}: {error}")

    # -------------------------------------------------
    # Wind power calculations (from Wind_Power_Output.py)
    # -------------------------------------------------

    wind_status = "Success"
    mean_power = np.nan
    capacity_factor = np.nan
    wind_r1 = np.nan
    wind_r2 = np.nan
    wind_r3 = np.nan
    wind_r4 = np.nan

    try:
        # 100 m ERA5 wind speed
        df["Wind_100m"] = pd.to_numeric(df["Wind"], errors="coerce")

        # Extrapolate to find windspeed at Volturn hub height using Law of the wall
        z0 = 0.0002  # m, assumed sea-surface roughness
        df["Wind_hub"] = (
            df["Wind_100m"] *
            (np.log(hub_height / z0) / np.log(reference_height / z0))
        )

        bins = np.arange(0, np.ceil(df["Wind_hub"].max()) + 0.5, 0.5)
        bin_centers = (bins[:-1] + bins[1:]) / 2

        # Turbine electrical power in MW using digitized plot from Hardin Comparison of fixed and FOWT paper
        df["Power"] = np.interp(
            df["Wind_hub"], U_curve, P_curve,
            left=0.0, right=rated_power
        )

        # Zero output at cut-out
        df.loc[df["Wind_hub"] >= cut_out, "Power"] = 0.0

        # Preserve missing wind observations
        df.loc[df["Wind_hub"].isna(), "Power"] = np.nan

        # Power coefficient C_p
        df["C_p"] = (
            df["Power"] * 1e6 /
            (0.5 * rho * A * df["Wind_hub"]**3)
        )

        # Wind-speed bins
        df["WindBin"] = pd.cut(
            df["Wind_hub"],
            bins=bins,
            labels=bin_centers,
            include_lowest=True
        )

        power_curve = (
            df.groupby("WindBin", observed=False)["Power"]
            .mean()
        )

        cp_curve = (
            df.groupby("WindBin", observed=False)["C_p"]
            .mean()
        )

        all_power_curves[site] = (bin_centers, power_curve.to_numpy())
        all_cp_curves[site] = (bin_centers, cp_curve.to_numpy())

        ### get mean power ####

        counts, _ = np.histogram(
            df["Wind_hub"].dropna(),
            bins=bins
        )
        probability = counts / counts.sum()
        power_bins = np.interp(bin_centers, U_curve,P_curve, left=0.0, right=rated_power)
        power_bins[bin_centers >= cut_out] = 0.0

        mean_power = np.sum(probability * power_bins)

        capacity_factor = 100 * mean_power / rated_power

        # Calculate correlation between wind speed and wave conditions
        wind_r1 = df["Wind_hub"].corr(df["SWH"])
        wind_r2 = df["Wind_hub"].corr(df["T_p"])
        wind_r3 = df["Wind_hub"].corr(df["MWP"])
        wind_r4 = df["SWH"].corr(df["T_p"])

        variables = ["Wind_hub", "SWH", "T_p", "MWP", "Power"]
        corr_matrix = df[variables].corr(method="pearson")

        print(f"PDF-weighted mean: {mean_power:.4f} MW")
        print(f"Direct hourly mean: {df['Power'].mean():.4f} MW")

        # Save hourly wind power (after applying cut-out and missing-data handling)
        hourly_wind = df[["Wind_100m", "Wind_hub", "Power"]].copy()
        location_name = site.replace(",", "")
        output_file = output_dir / f"{location_name}_hourly_wind.csv"
        hourly_wind.to_csv(output_file, index=True)
        print(f"Saved hourly wind power: {output_file.name}")

    except Exception as error:
        wind_status = f"Failed: {error}"
        print(f"WIND ERROR for {site}: {error}")

    # -------------------------------------------------
    # WEC Power Calculations (from WEC_Power_Output_Looped_Sites.py)
    # -------------------------------------------------

    wec_status = "Success"
    P_mean = np.nan
    P_max = np.nan
    wec_capacity_factor = np.nan
    hourly_mean = np.nan
    missing_hours = np.nan
    npz_file = None

    try:
        # Use the full response path when supplied; otherwise use the filename.
        # This allows the spreadsheet to store just the .npz filename.
        if pd.notna(npz_path) and str(npz_path).strip() != "":
            npz_file = Path(str(npz_path).strip())
        elif pd.notna(npz_filename) and str(npz_filename).strip() != "":
            npz_file = Path(str(npz_filename).strip())
        else:
            raise FileNotFoundError("No WEC response filename recorded for this site")

        if not npz_file.is_absolute():
            npz_file = DATA_ROOT / npz_file

        if not npz_file.is_file():
            # Check the standard folder where supervisor response files are saved.
            possible_file = DATA_ROOT / "WEC Power Code (emma)" / npz_file.name
            if possible_file.is_file():
                npz_file = possible_file
            else:
                # Also check whether the filename is directly inside FOWT Research.
                possible_file = DATA_ROOT / npz_file.name
                if possible_file.is_file():
                    npz_file = possible_file
                else:
                    raise FileNotFoundError(
                        f"WEC response file not found: {npz_file.name}. "
                        f"Checked: {npz_file}, "
                        f"{DATA_ROOT / 'WEC Power Code (emma)' / npz_file.name}, "
                        f"and {DATA_ROOT / npz_file.name}"
                    )

        print("Geometry:", npz_file.name)

        (df, P_mean, f_ij, P_ij, bins_Hs, bins_Tp,
         Hs_centers, Tp_centers) = calculate_wec_power(df, npz_file, h, site, occurrence_data)

        # Check hourly results
        hourly_mean = df["WEC_Power"].mean()
        missing_hours = df["WEC_Power"].isna().sum()

        # Validate occurrence matrix
        if not np.isclose(f_ij.sum(), 1.0):
            print("WARNING: Occurrence matrix does not sum to 1")

        # Validate WEC mean power
        if np.isclose(P_mean, hourly_mean, rtol=1e-8):
            print("WEC power validation: PASSED")
        else:
            print("WARNING: WEC power means do not agree")

        print(f"Power difference: {P_mean - hourly_mean:.6f} W")

        # Maximum generated WEC power (W)
        P_max = df["WEC_Power"].max()

        # WEC capacity factor based on maximum generated power
        if np.isfinite(P_max) and P_max > 0:
            wec_capacity_factor = 100 * P_mean / P_max
        else:
            wec_capacity_factor = np.nan

        print(f"Mean WEC power: {P_mean:.2f} W")
        print(f"Mean WEC power: {P_mean / 1000:.4f} kW")
        print(f"Maximum WEC power: {P_max / 1000:.4f} kW")
        print(f"WEC capacity factor: {wec_capacity_factor:.2f}%")
        print(f"Hourly mean: {hourly_mean:.2f} W")
        print(f"Missing hours: {missing_hours}")

        # Save hourly WEC power
        hourly_wec = df[["SWH", "T_p", "MWP", "WEC_Power"]].copy()
        location_name = site.replace(",", "")
        output_file = output_dir / f"{location_name}_hourly_WEC.csv"
        hourly_wec.to_csv(output_file, index=True)
        print(f"Saved hourly WEC power: {output_file.name}")

    except Exception as error:
        wec_status = f"Failed: {error}"
        print(f"WEC ERROR for {site}: {error}")

    # -------------------------------------------------
    # Correlations and combined hourly output
    # -------------------------------------------------

    r_resource = np.nan
    r_power = np.nan

    if "WEC_Power" in df.columns and "Power" in df.columns:
        combined = df[[
            "Wind_hub", "Power", "SWH", "T_p", "MWP", "WEC_Power"
        ]].dropna()

        # Calculate correlations (from Wind_Wave_Correlation_Analysis.py)
        r_resource = combined["Wind_hub"].corr(combined["SWH"])
        r_power = combined["Power"].corr(combined["WEC_Power"])

        # Save the aligned hourly data in one file
        location_name = site.replace(",", "")
        combined_file = output_dir / f"{location_name}_hourly_combined.csv"
        combined.to_csv(combined_file, index=True)
        print(f"Saved combined hourly data: {combined_file.name}")

    elif "WEC_Power" in df.columns:
        print("Combined correlations not calculated: wind power is unavailable.")
    else:
        print("Combined correlations not calculated: WEC power is unavailable.")

    # Save one row of results for this site
    results.append({
        "Location": site,
        "Latitude": lat,
        "Longitude": lon,
        "Mean WEC power (W)": P_mean,
        "Mean WEC power (kW)": P_mean / 1000 if np.isfinite(P_mean) else np.nan,
        "Maximum WEC power (kW)": P_max / 1000 if np.isfinite(P_max) else np.nan,
        "WEC capacity factor (%)": wec_capacity_factor,
        #"Hourly mean WEC power (W)": hourly_mean,
        "Valid WEC hours": df["WEC_Power"].count() if "WEC_Power" in df.columns else 0,
        "Missing WEC hours": missing_hours,
        "Geometry": npz_file.name if npz_file is not None else "",
        "Mean wind power (MW)": mean_power,
        "FOWT Capacity factor (%)": capacity_factor,
        "Annual energy (GWh)": mean_power * 8760 / 1000 if np.isfinite(mean_power) else np.nan,
        "Wind Speed-Hs correlation": wind_r1,
        "Wind Speed-Tp correlation": wind_r2,
        #"Wind Speed-MWP correlation": wind_r3,
        "Hs-Tp correlation": wind_r4,
        #"Wind-Hs correlation": r_resource,
        "Wind-WEC power correlation": r_power,
        "WEC status": wec_status,
        "Wind status": wind_status
    })


# =====================================================
# SAVE GLOBAL SUMMARY
# =====================================================

results_df = pd.DataFrame(results)

summary_file = DATA_ROOT / f"Global_Combined_Power_Summary_{run_id}.csv"
results_df.to_csv(summary_file, index=False)
print(f"\nSaved global summary: {summary_file}")


print(results_df)

# =====================================================
# PLOT GLOBAL FOWT POWER CURVES 
# =====================================================

# plt.figure(figsize=(13, 8))

# for site, (centers, power) in all_power_curves.items():
#     plt.plot(
#         centers,
#         power,
#         linewidth=1.5,
#         label=site
#     )

# plt.xlabel("Hub-height wind speed (m/s)")
# plt.ylabel("FOWT power (MW)")
# plt.title("Binned FOWT Power Curves Across Global Sites")
# plt.xlim(0, 20)

# plt.grid(alpha=0.3)
# plt.legend(
#     bbox_to_anchor=(1.02, 1),
#     loc="upper left",
#     fontsize=8
# )

# plt.tight_layout()
# plt.savefig(
#     "Global_FOWT_Power_Curves.svg",
#     bbox_inches="tight"
# )
# plt.show()


# =====================================================
# MEAN POWER COMPARISON BAR CHART 
# =====================================================

results_df = results_df.sort_values(
    "Mean wind power (MW)",
    ascending=False
)

plt.figure(figsize=(14, 7))

plt.bar(
    results_df["Location"],
    results_df["Mean wind power (MW)"],
    color="steelblue"
)

plt.xticks(rotation=65, ha="right")
plt.ylabel("Mean FOWT power (MW)")
plt.title("Global FOWT Mean Power by Site")
plt.grid(axis="y", alpha=0.3)

plt.tight_layout()
plt.savefig(
    "Global_FOWT_Mean_Power_Bar_Chart.svg",
    bbox_inches="tight"
)
plt.show()


results_df = results_df.sort_values(
    "Mean WEC power (kW)",
    ascending=False
)

plt.figure(figsize=(14, 7))

plt.bar(
    results_df["Location"],
    results_df["Mean WEC power (kW)"],
    color="steelblue"
)

plt.xticks(rotation=65, ha="right")
plt.ylabel("Mean WEC power (kW)")
plt.title("Global WEC Mean Power by Site")
plt.grid(axis="y", alpha=0.3)

plt.tight_layout()
plt.savefig(
    "Global_WEC_Mean_Power_Bar_Chart.svg",
    bbox_inches="tight"
)
plt.show()


print("\nFINAL COMBINED SITE COMPARISON")
print(results_df.to_string(index=False))

print("\nSuccessful WEC locations:", (results_df["WEC status"] == "Success").sum())
print("Failed WEC locations:", (results_df["WEC status"] != "Success").sum())
print("Successful wind locations:", (results_df["Wind status"] == "Success").sum())
print("Failed wind locations:", (results_df["Wind status"] != "Success").sum())
#print("\nSaved global summary:", summary_file)

print("\nProcessing complete.")
