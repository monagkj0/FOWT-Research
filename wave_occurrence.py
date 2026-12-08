

from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


def calculate_occurrence_matrix(df, Hs_step=0.5, Tp_step=0.5):

    Hs_values = np.array(df["SWH"])
    Tp_values = np.array(df["T_p"])

    # Remove invalid observations, keeping Hs and Tp paired

    valid = (np.isfinite(Hs_values) & np.isfinite(Tp_values) & (Hs_values >= 0) & (Tp_values > 0))

    Hs_valid = Hs_values[valid]
    Tp_valid = Tp_values[valid]

    if len(Hs_valid) == 0:
        raise ValueError("No valid paired Hs and Tp observations")

    # Determine number of bins based on site-specific data
    n_Hs = max(1, int(np.ceil(Hs_valid.max() / Hs_step)))
    n_Tp = max(1, int(np.ceil(Tp_valid.max() / Tp_step)))

    # Create site-specific bin edges
    bins_Hs = np.arange(n_Hs + 1) * Hs_step
    bins_Tp = np.arange(n_Tp + 1) * Tp_step

    # Count occurrences of each sea state
    counts, _, _ = np.histogram2d(
        Hs_valid,
        Tp_valid,
        bins=[bins_Hs, bins_Tp]
    )

    # Occurrence matrix as probability
    f_ij = counts / len(Hs_valid)

    # Calculate bin centres
    Hs_centers = (bins_Hs[:-1] + bins_Hs[1:]) / 2
    Tp_centers = (bins_Tp[:-1] + bins_Tp[1:]) / 2

    print(f"Maximum observed Hs: {Hs_valid.max():.2f} m")
    print(f"Maximum observed Tp: {Tp_valid.max():.2f} s")

    print(f"Hs bin range: {bins_Hs[0]}–{bins_Hs[-1]} m")
    print(f"Tp bin range: {bins_Tp[0]}–{bins_Tp[-1]} s")

    print("Occurrence matrix shape:", f_ij.shape)
    print(f"Sea states within bins: {100 * f_ij.sum():.3f}%")

    return f_ij, bins_Hs, bins_Tp, Hs_centers, Tp_centers

def save_occurrence_matrix(
    f_ij, Hs_centers, Tp_centers, location, output_dir
):

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    location_name = location.replace(",", "")

    # Convert occurrence probabilities to percentages
    occurrence_df = pd.DataFrame(
        f_ij * 100,
        index=Hs_centers,
        columns=Tp_centers
    )

    occurrence_df.index.name = "Hs (m)"
    occurrence_df.columns.name = "Tp (s)"

    output_file = (
        output_dir / f"{location_name}_Occurrence_Matrix.csv"
    )

    occurrence_df.to_csv(output_file)

    print(f"Saved occurrence matrix: {output_file.name}")


def plot_wave_scatter(f_ij, bins_Hs, bins_Tp, Hs_centers, Tp_centers, location, output_dir, xlim=None, ylim=None, vmax=None):

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    location_name = location.replace(",", "")

    scatter_table = f_ij * 100

    fig, ax = plt.subplots(figsize=(14, 8))

    # Plot occurrence matrix
    heatmap = ax.pcolormesh(
        bins_Tp,
        bins_Hs,
        scatter_table,
        cmap="plasma",
        shading="flat",
        edgecolors="white",
        linewidth=0.4,
        vmin=0,
        vmax=vmax
    )

    # Colour bar
    cbar = fig.colorbar(heatmap, ax=ax)
    cbar.set_label("Occurrence (%)")

    # Minimum occurrence percentage for determining plot limits
    threshold = 0.005

    # Identify cells containing the main wave distribution
    rows, cols = np.where(scatter_table >= threshold)

    # Number of additional bins around the distribution
    padding = 1

    # Automatically determine Tp limits
    if xlim is None:
        if cols.size > 0:
            xlim = (
                bins_Tp[max(0, cols.min() - padding)],
                bins_Tp[min(len(bins_Tp) - 1, cols.max() + 1 + padding)]
            )
        else:
            xlim = (bins_Tp[0], bins_Tp[-1])

    # Automatically determine Hs limits
    if ylim is None:
        if rows.size > 0:
            ylim = (
                bins_Hs[max(0, rows.min() - padding)],
                bins_Hs[min(len(bins_Hs) - 1, rows.max() + 1 + padding)]
            )
        else:
            ylim = (bins_Hs[0], bins_Hs[-1])
    ax.set_xlim(xlim)
    ax.set_ylim(ylim)

    ax.set_xticks(np.arange(np.ceil(xlim[0]), xlim[1] + 1e-9, 1))
    ax.set_yticks(np.arange(np.ceil(ylim[0]), ylim[1] + 1e-9, 1))

    # Add numerical occurrence values
    for i, H in enumerate(Hs_centers):
        for j, T in enumerate(Tp_centers):

            if (
                ylim[0] <= H <= ylim[1] and
                xlim[0] <= T <= xlim[1]
            ):

                occurrence = scatter_table[i, j]

                if occurrence >= 0.005:

                    # Improve text contrast on lighter cells
                    colour = (
                        "black"
                        if heatmap.norm(occurrence) > 0.65
                        else "white"
                    )

                    ax.text(
                        T, H,
                        f"{occurrence:.2f}",
                        ha="center",
                        va="center",
                        fontsize=7,
                        color=colour
                    )

    ax.set_xlabel("Peak wave period, Tp (s)", fontsize=14)
    ax.set_ylabel("Significant wave height, Hs (m)", fontsize=14)

    ax.tick_params(axis="both", labelsize=12)

    cbar.set_label("Occurrence (%)", fontsize=14)
    cbar.ax.tick_params(labelsize=12)
  
    fig.tight_layout()

    # Save as vector graphic
    output_file = (
        output_dir / f"{location_name}_Wave_Scatter.svg"
    )

    fig.savefig(
        output_file,
        format="svg",
        bbox_inches="tight"
    )

    plt.close(fig)

    print(f"Saved wave scatter diagram: {output_file.name}")