"""Create a one-year hourly wind/wave power and capacity-factor CSV."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr
from scipy.integrate import simpson


REFERENCE_HEIGHT_M = 100.0
HUB_HEIGHT_M = 150.0
SURFACE_ROUGHNESS_M = 0.0002
WIND_CUT_OUT_M_S = 25.0
DEFAULT_WIND_CAPACITY_MW = 15.0


DATA_ROOT = Path(r"C:\Users\sedm8052\Documents\FOWT Research")
LOCATION = "Celtic Sea UK"  # Used for default output filename and reading long-term WEC data
YEAR = 2020  # Used for default output filename and reading long-term WEC data
df_long_term = pd.read_csv(DATA_ROOT / "Hourly_Results" / f"{LOCATION}_hourly_WEC.csv",usecols=["WEC_Power"])

WAVE_CAPACITY_KW = df_long_term["WEC_Power"].quantile(0.95) / 1000           #set WEC rated power to 95th percentile of long-term WEC power data (kW)

print(f"WEC rated power: {WAVE_CAPACITY_KW:.2f} kW")

WIND_SPEED_CURVE_M_S = np.array([
    3.544724567, 4.039868276, 4.38646988, 5.244718472, 5.805880335,
    7.274808184, 7.703931221, 8.265095602, 8.479655861, 8.809751668,
    9.255383021, 10.2951828, 11.33498509, 11.8466346, 12.35828158,
    13.15051202, 14.00876061, 16.17088915, 18.31651189, 19.91747605,
])
WIND_POWER_CURVE_MW = np.array([
    0.452150263, 0.660080371, 0.923459776, 1.866074572, 2.143314716,
    5.137509112, 5.761299435, 7.549496457, 8.034666708, 8.672320942,
    10.3496236, 13.26064511, 14.66070815, 14.97953474, 15.21518843,
    15.29836079, 15.33994565, 15.33994565, 15.32608491, 15.35380851,
])


def load_era5_data(wind_file: Path, wave_file: Path) -> pd.DataFrame:
    """Load ERA5 single-level wind and wave variables and align by timestamp."""
    with xr.open_dataset(wind_file) as wind_ds:
        wind_speed = np.hypot(wind_ds["u100"], wind_ds["v100"]).to_series()
    with xr.open_dataset(wave_file) as wave_ds:
        swh = wave_ds["swh"].to_series()
        mean_wave_period = wave_ds["mwp"].to_series()

    data = pd.concat(
        [
            wind_speed.rename("Wind_100m"),
            swh.rename("SWH"),
            mean_wave_period.rename("MWP"),
        ],
        axis=1,
    ).sort_index()

    if not isinstance(data.index, pd.DatetimeIndex):
        raise ValueError("ERA5 inputs must contain a single time series.")
    if data.index.has_duplicates:
        raise ValueError("ERA5 inputs contain duplicate timestamps.")
    if data.index.year.nunique() != 1:
        raise ValueError("Input data must cover only one calendar year.")

    data.index.name = "Time"
    data["T_p"] = data["MWP"] * 1.2955
    return data


def calculate_wind_power(
    wind_100m: pd.Series, rated_capacity_mw: float
) -> tuple[pd.Series, pd.Series]:
    wind_hub = wind_100m * (
        np.log(HUB_HEIGHT_M / SURFACE_ROUGHNESS_M)
        / np.log(REFERENCE_HEIGHT_M / SURFACE_ROUGHNESS_M)
    )
    power_mw = np.interp(
        wind_hub,
        WIND_SPEED_CURVE_M_S,
        WIND_POWER_CURVE_MW,
        left=0.0,
        right=rated_capacity_mw,
    )
    power_mw = np.minimum(power_mw, rated_capacity_mw)
    power_mw[wind_hub >= WIND_CUT_OUT_M_S] = 0.0
    power_mw[wind_hub.isna()] = np.nan
    capacity_factor = power_mw / rated_capacity_mw
    return pd.Series(power_mw, index=wind_100m.index), pd.Series(
        capacity_factor, index=wind_100m.index
    )


def calculate_wave_power(
    swh: pd.Series, peak_period: pd.Series, response_file: Path
) -> pd.Series:
    """Calculate hourly WEC power from the response arrays in a .npz file."""
    with np.load(response_file) as response:
        omega = np.asarray(response["omega"], dtype=float)
        power_response = np.asarray(response["P5"], dtype=float)

    if omega.ndim != 1 or power_response.ndim != 1 or omega.size != power_response.size:
        raise ValueError("The .npz file must contain matching 1D 'omega' and 'P5' arrays.")
    if omega.size < 2 or not np.isfinite(omega).all() or not np.isfinite(power_response).all():
        raise ValueError("The .npz response arrays must contain at least two finite values.")
    if np.any(omega <= 0):
        raise ValueError("All 'omega' values in the .npz file must be positive.")

    frequencies = omega / (2 * np.pi)
    order = np.argsort(frequencies)
    frequencies = frequencies[order]
    power_response = power_response[order]
    if np.any(np.diff(frequencies) <= 0):
        raise ValueError("'omega' values in the .npz file must be unique.")

    # Identify valid paired wave observations
    hs = swh.to_numpy(dtype=float)
    tp = peak_period.to_numpy(dtype=float)

    valid = np.isfinite(hs) & np.isfinite(tp) & (hs >= 0) & (tp > 0)

    if not valid.any():
        raise ValueError("No valid paired wave observations.")

    # Bin widths
    hs_step = 0.5
    tp_step = 0.5

    # Dynamic bin ranges
    n_hs = max(1, int(np.ceil(hs[valid].max() / hs_step)))
    n_tp = max(1, int(np.ceil(tp[valid].max() / tp_step)))

    hs_bins = np.arange(n_hs + 1) * hs_step
    tp_bins = np.arange(n_tp + 1) * tp_step

    hs_centers = (hs_bins[:-1] + hs_bins[1:]) / 2
    tp_centers = (tp_bins[:-1] + tp_bins[1:]) / 2
    power_by_sea_state_w = np.zeros((hs_centers.size, tp_centers.size))

    for hs_index, hs in enumerate(hs_centers):
        for tp_index, period in enumerate(tp_centers):
            peak_frequency = 1 / period
            spectrum = (
                (hs**2 / 4)
                * (1.057 * peak_frequency) ** 4
                * frequencies ** (-5)
                * np.exp(-1.25 * (peak_frequency / frequencies) ** 4)
            )
            power_by_sea_state_w[hs_index, tp_index] = 2 * simpson(
                spectrum * power_response, x=frequencies
            )

    hs = swh.to_numpy(dtype=float)
    tp = peak_period.to_numpy(dtype=float)
    valid = (
        np.isfinite(hs)
        & np.isfinite(tp)
        & (hs >= hs_bins[0])
        & (hs <= hs_bins[-1])
        & (tp > tp_bins[0])
        & (tp <= tp_bins[-1])
    )

    hourly_power_w = np.full(len(swh), np.nan)
    hs_index = np.clip(np.searchsorted(hs_bins, hs, side="right") - 1, 0, len(hs_centers) - 1)
    tp_index = np.clip(np.searchsorted(tp_bins, tp, side="right") - 1, 0, len(tp_centers) - 1)
    hourly_power_w[valid] = power_by_sea_state_w[
        hs_index[valid], tp_index[valid]
    ]
    return pd.Series(hourly_power_w, index=swh.index, name="Wave_Power_kW") / 1000


def create_timeseries(
    wind_file: Path,
    wave_file: Path,
    response_file: Path,
    wind_capacity_mw: float,
    wave_capacity_kw: float,
) -> pd.DataFrame:
    if wind_capacity_mw <= 0 or wave_capacity_kw <= 0:
        raise ValueError("Rated wind and wave capacities must be positive.")

    data = load_era5_data(wind_file, wave_file)
    wind_power, wind_capacity_factor = calculate_wind_power(
        data["Wind_100m"], wind_capacity_mw
    )
    # Calculate wave power and clip to the rated capacity
    wave_power_raw_kw = calculate_wave_power(data["SWH"], data["T_p"], response_file)
    wave_power_kw = wave_power_raw_kw.clip(upper=wave_capacity_kw)
    wave_capacity_factor = wave_power_kw / wave_capacity_kw

    wave_power_mw = wave_power_kw / 1000
    wave_capacity_mw = wave_capacity_kw / 1000

    # Combined wind and wave power
    combined_power_mw = wind_power + wave_power_mw

    # Total installed capacity
    combined_capacity_mw = wind_capacity_mw + wave_capacity_mw

    # Combined capacity factor
    combined_capacity_factor = (combined_power_mw / combined_capacity_mw)

    return pd.DataFrame(
        {
            "Wind_Power_MW": wind_power,
            "Wind_Capacity_Factor": wind_capacity_factor,
            "Wave_Power_Unconstrained_kW": wave_power_raw_kw,
            "Wave_Power_kW": wave_power_kw,
            "Wave_Capacity_Factor": wave_capacity_factor,
            "Combined_Power_MW": combined_power_mw,
            "Combined_Capacity_Factor": combined_capacity_factor,
        },
        index=data.index,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create an hourly wind/wave power CSV from one year of ERA5 data."
    )
    parser.add_argument("wind_file", type=Path, help="ERA5 surface wind .nc file")
    parser.add_argument("wave_file", type=Path, help="ERA5 wave .nc file")
    parser.add_argument("response_file", type=Path, help="WEC response .npz file")
    parser.add_argument(
        "--wave-capacity-kw",
        type=float,
        default=WAVE_CAPACITY_KW,
        help=f"Installed/rated wave power capacity in kW (default: {WAVE_CAPACITY_KW:g}).",
    )
    parser.add_argument(
        "--wind-capacity-mw",
        type=float,
        default=DEFAULT_WIND_CAPACITY_MW,
        help=f"Installed/rated wind power capacity in MW (default: {DEFAULT_WIND_CAPACITY_MW:g}).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(f"{LOCATION.replace(' ', '_')}_{YEAR}_power.csv"),
        help=f"Output CSV path (default: {LOCATION.replace(' ', '_')}_{YEAR}_power.csv).",
    )
    args = parser.parse_args()

    timeseries = create_timeseries(
        args.wind_file,
        args.wave_file,
        args.response_file,
        args.wind_capacity_mw,
        args.wave_capacity_kw,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    timeseries.to_csv(args.output, index_label="Time")
    print(f"Saved {len(timeseries)} hourly rows to {args.output}")


if __name__ == "__main__":
    main()

### python wind_wave_power_timeseries.py "wind.nc file path" "wave.nc file path" "wec.npz file path"