import xarray as xr
import numpy as np
import pandas as pd


def make_dataframe(DataWind, DataWave):
    
    ds_wind = xr.open_dataset(DataWind)
    ds_wave = xr.open_dataset(DataWave)

    # Calculate wind speed magnitude
    u100 = ds_wind['u100']
    v100 = ds_wind['v100']
    wind = np.sqrt(u100**2 + v100**2)

    swh = ds_wave['swh']
    mwd = ds_wave['mwd']
    mwp = ds_wave['mwp']

    wind_series = wind.to_series()
    swh_series = swh.to_series()
    mwd_series = mwd.to_series()
    mwp_series = mwp.to_series()

    df = pd.DataFrame(
        {'Wind': wind_series, 'SWH': swh_series, 'MWP': mwp_series, 'WaveDir': mwd_series}
    )

    df.index.name = 'Time'

    df['T_p'] = df['MWP'] *1.2955  #assuming P-M spectrum, convert mean period to estimated peak period

    return df