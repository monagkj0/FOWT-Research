# -*- coding: utf-8 -*-
"""
Created on Wed Dec 17 10:52:25 2025
Strips capex and opex data from deznz_costs_spreadsheet and uses it to derive cost 
data required by PyPSA
@author: danie
"""
import pandas as pd
import numpy as np
from pathlib import Path

# %% run from pypsa model run:
def main(year):
    print("Running cost_data_formatting")
    # your preparation code here
    
    file_path = Path(__file__).resolve().parent   # used to find files used in this script

    if year == 2023:
        cost_data=pd.read_excel(file_path / "desnz_costs_2023.xlsx", sheet_name="Technical and cost assumptions")
    elif year == 2025:
        cost_data=pd.read_excel(file_path / "desnz_costs_2025.xlsx", sheet_name="Technical and Cost Assumptions")
    
    # year = 2040 # this is not used currently
    
    # %% data formatting
    
    #name unnamed columns
    cols = pd.Series(cost_data.columns)
    cols.iloc[3:] = (
        cols.iloc[3:]
            .replace(to_replace=r"^Unnamed.*", value=pd.NA, regex=True)
            .ffill()
    )
    cost_data.columns = cols
    
    #name unnamed columns (column 1)
    col_idx = 0  # column 1
    
    cost_data.iloc[1:len(cost_data), col_idx] = (
        cost_data.iloc[1:len(cost_data), col_idx]
            .replace(to_replace=r"^Unnamed.*", value=pd.NA, regex=True)
            .ffill()
    )
    
    #add rows for calculated CapEx, OpEx and PyPSA costs:
    # Each tuple = (col1, col2, col3)
    rows_to_add = [
        ("CapEx",       "Low",      "£/MWh"),
        ("CapEx",       "Medium",   "£/MWh"),
        ("CapEx",       "High",     "£/MWh"),
    #    ("OpEx",        "Fixed",    "£/MW/yr"),
    #    ("OpEx",        "Variable", "£/MWh"),
    #    ("OpEx",        "Total",    "£/MW/yr"),
    #    ("PyPSA cost",  "Low",      "£/MW"),
    #    ("PyPSA cost",  "Mid",      "£/MW"),
    #    ("PyPSA cost",  "High",     "£/MW"),
    ]
    
    for c1, c2, c3 in rows_to_add:
        new_row = cost_data.iloc[0].copy()  # correct length
        new_row[:] = 0
    
        new_row.iloc[0] = c1
        new_row.iloc[1] = c2
        new_row.iloc[2] = c3
    
        cost_data.loc[len(cost_data)] = new_row
        
    #format % data
    #if there is a superscript/anything after the % sign, remove it before conversion
    def pct_to_float(x):
        # return float(str(x).rstrip("%")) / 100
        return float(str(x).split("%")[0]) / 100

    # In the 2nd row of the excel spreadsheet, remove anything after the 4 digit year (e.g., "2024 (some text)" becomes "2024")
    cost_data.iloc[0, 3:] = cost_data.iloc[0, 3:].apply(lambda x: str(x).split("\n")[0] if isinstance(x, str) else x)

    cost_data.iloc[:, 3:] = cost_data.iloc[:, 3:].map(
        lambda x: (
            pct_to_float(x)
            if isinstance(x, str) and "%" in x
            else pd.to_numeric(x, errors="coerce")
        )
    )

    def normalise_label(value):
        if pd.isna(value):
            return ""
        return " ".join(str(value).strip().casefold().split())

    def row_values(name, scenario=None, unit=None):
        labels = cost_data.iloc[:, :3].map(normalise_label)
        names = name if isinstance(name, (tuple, list)) else (name,)
        mask = labels.iloc[:, 0].isin(
            normalise_label(candidate) for candidate in names
        )

        if scenario is not None:
            mask &= labels.iloc[:, 1].eq(normalise_label(scenario))
        if unit is not None:
            mask &= labels.iloc[:, 2].eq(normalise_label(unit))

        matches = cost_data.index[mask]
        if len(matches) == 0 and scenario is not None:
            return row_values(name, unit=unit)
        if len(matches) != 1:
            raise ValueError(
                f"Expected exactly one cost-data row for "
                f"{(name, scenario, unit)}, found {len(matches)}"
            )

        return pd.to_numeric(
            cost_data.iloc[matches[0], 3:],
            errors="coerce",
        )

    def set_row_values(name, scenario, unit, values):
        labels = cost_data.iloc[:, :3].map(normalise_label)
        mask = (
            labels.iloc[:, 0].eq(normalise_label(name))
            & labels.iloc[:, 1].eq(normalise_label(scenario))
            & labels.iloc[:, 2].eq(normalise_label(unit))
        )
        matches = cost_data.index[mask]
        if len(matches) != 1:
            raise ValueError(
                f"Expected exactly one cost-data row for "
                f"{(name, scenario, unit)}, found {len(matches)}"
            )

        cost_data.iloc[matches[0], 3:] = values.to_numpy()

    def zero_missing_values(values, name, scenario=None):
        missing = values.isna()
        if missing.any():
            print(
                f"Warning: treating {missing.sum()} missing values as zero "
                f"for {name}, {scenario or 'unscoped'}"
            )
        return values.fillna(0)
    
    #remove rows that dont have  relevant, user defined comminung year
    #cost_data = cost_data.loc[:, cost_data.iloc[0] == year]
    
    # %% calculate CapEx (low, medium, high)
    #low
    ins_cap = row_values("Reference plant size")
    dev_low = zero_missing_values(
        row_values("Pre-development cost", "Low"),
        "Pre-development cost",
        "Low",
    )
    con_low = zero_missing_values(
        row_values("Construction cost", "Low"),
        "Construction cost",
        "Low",
    )
    inf_low = zero_missing_values(
        row_values("Infrastructure", "Low"),
        "Infrastructure",
        "Low",
    )
    cap_low = (dev_low * 1000) + (con_low * 1000) + ((inf_low * 1000) / ins_cap)
    
    #medium
    dev_mid = zero_missing_values(
        row_values("Pre-development cost", "Medium"),
        "Pre-development cost",
        "Medium",
    )
    con_mid = zero_missing_values(
        row_values("Construction cost", "Medium"),
        "Construction cost",
        "Medium",
    )
    inf_mid = zero_missing_values(
        row_values("Infrastructure", "Medium"),
        "Infrastructure",
        "Medium",
    )
    cap_mid = (dev_mid * 1000) + (con_mid * 1000) + ((inf_mid * 1000) / ins_cap)
    
    #high
    dev_hig = zero_missing_values(
        row_values("Pre-development cost", "High"),
        "Pre-development cost",
        "High",
    )
    con_hig = zero_missing_values(
        row_values("Construction cost", "High"),
        "Construction cost",
        "High",
    )
    inf_hig = zero_missing_values(
        row_values("Infrastructure", "High"),
        "Infrastructure",
        "High",
    )
    cap_hig = (dev_hig * 1000) + (con_hig * 1000) + ((inf_hig * 1000) / ins_cap)
    
    #add calculated data to cost_data
    pairs = [
        (("CapEx","Low","£/MWh"),  cap_low),
        (("CapEx","Medium","£/MWh"),  cap_mid),
        (("CapEx","High","£/MWh"), cap_hig),
    ]
    for (c1, c2, c3), series in pairs:
        set_row_values(c1, c2, c3, series)
    
    # %% calculate OpEx (fixed,variable, total)
    #fixed
    
    fix = zero_missing_values(row_values("Fixed O&M"), "Fixed O&M")
    ins = zero_missing_values(row_values("Insurance"), "Insurance")
    con = zero_missing_values(
        row_values("Connection and use of system charges"),
        "Connection and use of system charges",
    )
    ope_fix = fix + ins + con
    
    #variable
    var = zero_missing_values(row_values("Variable O&M"), "Variable O&M")
    loa_fac = row_values(
        (
            "Average load factor (net load factor)",
            "Average load factorr (net of availablility)",
        )
    )
        
    #total
    ope_tot= ope_fix #+ ((ope_var * ins_cap * loa_fac * 8760)/ins_cap)  #Note: marginal cost should inlcude variable O&M
    
    #add data to cost_data dataframe
    #fixed opex
    new_row_ope_fix = cost_data.iloc[0].copy()
    new_row_ope_fix[:] = np.nan
    new_row_ope_fix.iloc[[0, 1, 2]] = ["OpEx", "Fixed", "£/MW"]
    new_row_ope_fix.iloc[3:] = ope_fix.values 
    cost_data.loc[len(cost_data)] = new_row_ope_fix # Append the row to the DataFrame
    
    #variable opex
    new_row_ope_var = cost_data.iloc[0].copy()
    new_row_ope_var[:] = np.nan
    new_row_ope_var.iloc[[0, 1, 2]] = ["OpEx", "Variable", "£/MWh"]
    new_row_ope_var.iloc[3:] = var.values
    cost_data.loc[len(cost_data)] = new_row_ope_var # Append the row to the DataFrame
    
    # %% PyPSA costs (Net present value of combined CapEx and Opex - use LCoE) -          its possible to just use the function 'annualised' here - see https://docs.pypsa.org/latest/examples/modular-expansion/ 
    r_low = row_values("Hurdle Rate", "Low")
    r_mid = row_values("Hurdle Rate", "Medium")
    r_hig = row_values("Hurdle Rate", "High")
    t = row_values("Operating lifetime")
    crf = r_mid/(1-(1+r_mid)**-t)         #capacity recovery factor - converts CapEx (£/MW) to annualised £/MW.yr) - pypsa examples some times use annuity function
    
    #annualised capex - PyPSA uses this as capex
    ann_cap_low = (cap_low * crf) + ope_fix  
    ann_cap_mid = (cap_mid * crf) + ope_fix  
    ann_cap_hig = (cap_hig * crf) + ope_fix
    #Note: PyPSA includes Variable O&M and Fuel cost in marginal price
    
    # %% add annualised capex and variable O&M to cost_data dataframe
    
    # annualised capex
    #low data:
    new_row_low = cost_data.iloc[0].copy()
    new_row_low[:] = np.nan
    new_row_low.iloc[[0, 1, 2]] = ["Pypsa capex", "Low", "£/MW"]
    new_row_low.iloc[3:] = ann_cap_low.values
    cost_data.loc[len(cost_data)] = new_row_low # Append the row to the DataFrame
    
    #medium data:
    new_row_mid = cost_data.iloc[0].copy()
    new_row_mid[:] = np.nan
    new_row_mid.iloc[[0, 1, 2]] = ["Pypsa capex", "Medium", "£/MW"]
    new_row_mid.iloc[3:] = ann_cap_mid.values
    cost_data.loc[len(cost_data)] = new_row_mid # Append the row to the DataFrame
    
    #high data:
    new_row_hig = cost_data.iloc[0].copy()
    new_row_hig[:] = np.nan
    new_row_hig.iloc[[0, 1, 2]] = ["Pypsa capex", "High", "£/MW"]
    new_row_hig.iloc[3:] = ann_cap_hig.values
    cost_data.loc[len(cost_data)] = new_row_hig # Append the row to the DataFrame
    
    # %% dispactch cost contributions
    # variable O&M
    new_row = cost_data.iloc[0].copy()
    new_row[:] = np.nan
    new_row.iloc[[0, 1, 2]] = ["Variable O&M (pypsa dispatch cost contribution)","Variable", "£/MWh"]
    new_row.iloc[3:] = var.values
    cost_data.loc[len(cost_data)] = new_row # Append the row to the DataFrame
    
    # Fuel price - to add to marginal price in pypsa
    new_row_fuel = cost_data.iloc[0].copy()
    new_row_fuel[:] = np.nan
    new_row_fuel.iloc[[0, 1, 2]] = ["Fuel price (pypsa dispatch cost contribution)","Variable", "£/MWh"]
    cost_data.loc[len(cost_data)] = new_row_fuel # Append the row to the DataFrame
    set_row_values(
        "Fuel price (pypsa dispatch cost contribution)",
        "Variable",
        "£/MWh",
        pd.Series(0.0, index=cost_data.columns[3:]),
    )

    # Values for 2030 modelling, check sources for modelling of other years
    fuel_row = cost_data.index[
        cost_data.iloc[:, 0].map(normalise_label).eq(
            normalise_label("Fuel price (pypsa dispatch cost contribution)")
        )
    ][0]

    # To calculate fuel prices, use the formula: Fuel price (£/MWh) = (Fuel price (£/therm) / Efficiency) * 0.341214
    mask_ccgt = cost_data.columns.str.contains(r'CCGT', case=False, regex=True)                #CCGT - 2024 prices, based on 66p/therm, and CCGT efficiency of 55%, from: https://assets.publishing.service.gov.uk/media/696939b3448fedc1eb424870/fossil-fuel-price-assumptions-2025.pdf
    cost_data.loc[fuel_row, mask_ccgt] = 41
    mask_chp = cost_data.columns.str.contains(r'CHP', case=False, regex=True)                  #CHP - 2024 prices, based on 66p/therm, and CHP efficiency of 80% (govt website), from: https://assets.publishing.service.gov.uk/media/696939b3448fedc1eb424870/fossil-fuel-price-assumptions-2025.pdf
    cost_data.loc[fuel_row, mask_chp] = 28
    mask_ocgt = cost_data.columns.str.contains(r'OCGT', case=False, regex=True)                #OCGT - 2024 prices, based on 66p/therm, and OCGT efficiency of 35%, from: https://assets.publishing.service.gov.uk/media/696939b3448fedc1eb424870/fossil-fuel-price-assumptions-2025.pdf
    cost_data.loc[fuel_row, mask_ocgt] = 64
    mask_gas_engine = cost_data.columns.str.contains(r'Gas|Diesel', case=False, regex=True)    #Gas engines - 2024 prices, based on 66p/therm, and efficiency of 40%, from: https://assets.publishing.service.gov.uk/media/696939b3448fedc1eb424870/fossil-fuel-price-assumptions-2025.pdf
    cost_data.loc[fuel_row, mask_gas_engine] = 56
    mask_hydrogen = cost_data.columns.str.contains(r'Hydrogen', case=False, regex=True)        #Hydrogen - TBC- looks like it can vary between £95/MWh, £135/MWh and £230/MWh depending on if its grey, blue or green hydrogen (these are current prices).
    cost_data.loc[fuel_row, mask_hydrogen] = 135                                           
    mask_nuclear = cost_data.columns.str.contains(r'Nuclear', case=False, regex=True)          #Nuclear
    cost_data.loc[fuel_row, mask_nuclear] = 5                                            
    
    # Carbon price - value for 2040 modelling, check source for modelling of other years
    new_row_carbon = cost_data.iloc[0].copy()
    new_row_carbon[:] = np.nan
    new_row_carbon.iloc[[0, 1, 2]] = ["Carbon price (pypsa dispatch cost contribution)","Variable", "£/MWh"]
    cost_data.loc[len(cost_data)] = new_row_carbon # Append the row to the DataFrame
    set_row_values(
        "Carbon price (pypsa dispatch cost contribution)",
        "Variable",
        "£/MWh",
        pd.Series(0.0, index=cost_data.columns[3:]),
    )
    mask_carbon=cost_data.columns.str.contains(r'CCGT|OCGT|Gas|Diesel', case=False, regex=True)
    carbon_row = cost_data.index[
        cost_data.iloc[:, 0].map(normalise_label).eq(
            normalise_label("Carbon price (pypsa dispatch cost contribution)")
        )
    ][0]
    cost_data.loc[carbon_row, mask_carbon] = 136                                                        #https://www.gov.uk/government/publications/traded-carbon-values-used-for-modelling-purposes-2025/traded-carbon-values-used-for-modelling-purposes-2025
    
    # Total dispatch cost
    new_row_marginal = cost_data.iloc[0].copy()                             
    new_row_marginal[:] = np.nan
    new_row_marginal.iloc[[0, 1, 2]] = ["Total PyPSA dispatch cost ","Variable", "£/MWh"]
    cost_data.loc[len(cost_data)] = new_row_marginal # Append the row to the DataFrame
    dispatch_values = (
        row_values("Variable O&M (pypsa dispatch cost contribution)", "Variable", "£/MWh")
        + row_values("Fuel price (pypsa dispatch cost contribution)", "Variable", "£/MWh")
        + row_values("Carbon price (pypsa dispatch cost contribution)", "Variable", "£/MWh")
    )
    set_row_values(
        "Total PyPSA dispatch cost ",
        "Variable",
        "£/MWh",
        dispatch_values,
    )
    
    
    # %% save  data with the correct year in the filename
    cost_data.to_pickle(file_path / f"cost_data_{year}.pkl")
    cost_data.to_csv(file_path / f"cost_data_{year}.csv", index=False)

if __name__ == "__main__":
    main(2023)
    main(2025)
