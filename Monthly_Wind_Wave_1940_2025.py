import unicodedata
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path

BASE = Path(r"C:\Users\sedm8052\Documents\FOWT Research")
OUT_DIR = BASE / "1940-2025 Wind Wave Monthly Power Plots"
OUT_DIR.mkdir(parents=True, exist_ok=True)

WIND_TO_KW = 1000.0   # wind Power is in MW -> kW (check!)
WAVE_TO_KW = 1e-3     # WEC_Power is in W -> kW (check!)
MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]

def slugify(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return text.replace(", ", "_").replace(" ", "_")

def load(path):
    df = pd.read_csv(path, sep=None, engine="python")
    df["Time"] = pd.to_datetime(df["Time"], format="mixed", dayfirst=True)
    return df.set_index("Time").sort_index()

def run_site(location, wind_file, wave_file):
    slug = slugify(location)
    wind, wave = load(wind_file), load(wave_file)

    df = pd.DataFrame({
        "wind_kW": wind["Power"] * WIND_TO_KW,
        "wave_kW": wave["WEC_Power"] * WAVE_TO_KW,
    })

    monthly = df.resample("MS").mean().loc[:"2025-12"]
    print(f"{location}: {len(monthly)} months "
          f"({monthly.index[0]:%Y-%m} to {monthly.index[-1]:%Y-%m}), "
          f"NaNs: {monthly.isna().sum().to_dict()}")
    assert len(monthly) == 86 * 12, "Unexpected month count - check date parsing/gaps"

    g = monthly.groupby(monthly.index.month)
    clim_mean, clim_p10, clim_p90 = g.mean(), g.quantile(0.10), g.quantile(0.90)

    # --- climatology plot ---
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), sharex=True)
    x = np.arange(1, 13)
    for ax, col, label, colour in [
        (axes[0], "wind_kW", "Wind power", "tab:blue"),
        (axes[1], "wave_kW", "Wave (WEC) power", "tab:green"),
    ]:
        ax.plot(x, clim_mean[col], color=colour, marker="o", label="Mean")
        ax.fill_between(x, clim_p10[col], clim_p90[col], color=colour, alpha=0.2,
                        label="10th-90th percentile across years")
        ax.set_title(label)
        ax.set_xticks(x)
        ax.set_xticklabels(MONTHS)
        ax.set_ylabel("Mean power (kW)")
        ax.legend()
        ax.grid(alpha=0.3)
    fig.suptitle(f"{location}: monthly climatology, 1940-2025")
    fig.tight_layout()
    fig.savefig(OUT_DIR / f"{slug}_mean_year_power_1940_2025.png", dpi=200)
    #plt.show()

    # --- full record plot ---
    print(monthly.corr())
    axs = monthly.plot(subplots=True, figsize=(12, 6),
                       title=f"{location}: monthly mean power, 1940-2025 (kW)")
    plt.gcf().tight_layout()
    plt.savefig(OUT_DIR / f"{slug}_monthly_means_1940_2025.png", dpi=200)
    #plt.show()

    # --- numbers behind the plots ---
    clim_mean.to_csv(OUT_DIR / f"{slug}_mean_year_1940_2025.csv")
    monthly.to_csv(OUT_DIR / f"{slug}_monthly_means_1940_2025.csv")



hourly_dir = BASE / "Hourly_Results"
site_list = sorted(
    path.name.removesuffix("_hourly_wind.csv")
    for path in hourly_dir.glob("*_hourly_wind.csv")
)

for site in site_list:
    run_site(
            site,
            BASE / "Hourly_Results" / f"{site.replace(', ', '_')}_hourly_wind.csv",
            BASE / "Hourly_Results" / f"{site.replace(', ', '_')}_hourly_WEC.csv",
        )