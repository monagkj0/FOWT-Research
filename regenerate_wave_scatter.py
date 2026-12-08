
from pathlib import Path
import numpy as np
import pandas as pd
from wave_occurrence import plot_wave_scatter

DATA_ROOT = Path(r"C:\Users\sedm8052\Documents\FOWT Research")

occurrence_dir = DATA_ROOT / "Occurrence_Matrices"
scatter_dir = DATA_ROOT / "Wave_Scatter_Diagrams"

Hs_step = 0.5
Tp_step = 0.5

for file in sorted(occurrence_dir.glob("*_Occurrence_Matrix.csv")):

    location = file.stem.replace("_Occurrence_Matrix", "")

    occurrence_df = pd.read_csv(file, index_col=0)

    Hs_centers = occurrence_df.index.to_numpy(dtype=float)
    Tp_centers = occurrence_df.columns.to_numpy(dtype=float)

    # Convert percentages back to probabilities
    f_ij = occurrence_df.to_numpy(dtype=float) / 100

    # Reconstruct bin edges from bin centres
    bins_Hs = np.append(
        Hs_centers - Hs_step / 2,
        Hs_centers[-1] + Hs_step / 2
    )

    bins_Tp = np.append(
        Tp_centers - Tp_step / 2,
        Tp_centers[-1] + Tp_step / 2
    )

    plot_wave_scatter(
        f_ij,
        bins_Hs,
        bins_Tp,
        Hs_centers,
        Tp_centers,
        location,
        scatter_dir
    )

print("All wave scatter diagrams regenerated.")
