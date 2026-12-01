# -*- coding: utf-8 -*-
"""
Created on Wed Aug 20 15:34:24 2025
Code imports regional capacity data from the FES 2025 building blocks (tab BB1) 
to establish the amount of generation coming from each zone in the PyPSA modelling. 
Note, remove filters from building blocks tab of saved neso_2025_fes_workbook.xlsx 
@author: danie
"""       
import pandas as pd
import numpy as np
import re
import os
from pathlib import Path

# %% run from pypsa model run:
def main(year_capacity,fes_pathway):
    print("Running regional_capacity_allocation")
    print(f"Year: {year_capacity}")

    file_path = Path(__file__).resolve().parent   # used to find files used in this script
    
    
    # %% CAPACITY MATRIX - matrix of building block ID number x DNO license area (zones 1-14) (see tab BB2 in FES spreadsheet for descriptions of each building block)
    BASE_DIR = Path(__file__).resolve().parent
    excel_path = BASE_DIR / "neso_2025_fes_workbook.xlsx"
    print("Using:", excel_path)
    print("Exists:", excel_path.exists())
    data = pd.read_excel(excel_path, sheet_name="BB1")
    #data=pd.read_excel('model_preperation/regional_capacity_allocation/neso_2025_fes_workbook.xlsx', sheet_name="BB1")
    #data=pd.read_excel('neso_2025_fes_workbook.xlsx', sheet_name="BB1")
    
    unique_values_id = data["Building Block ID Number"].unique()
    bb_id = unique_values_id.tolist()
    unique_values_dno = data["DNO License Area"].unique()
    bb_dno=unique_values_dno.tolist()
    
    cap_matrix = pd.DataFrame(index=bb_id, columns=bb_dno) # Initialize empty DataFrame to store the sums
    for i in bb_id: # loop over combinations of Building Block ID and DNO region
        for j in bb_dno:
            filtered_data = data[(data["FES Pathway"] == fes_pathway) & (data["Unit"] == "MW") & (data["Building Block ID Number"] == i) & (data["DNO License Area"] == j)]
            total_capacity = filtered_data[year_capacity].sum()
            cap_matrix.loc[i,j]=total_capacity    # Store in matrix
    
    cap_matrix["Total"] = cap_matrix.sum(axis=1) # add a "Total" column (sum across each row)
    total_row = cap_matrix.sum(axis=0) # add a "Total" row (sum across each column)
    total_row.name = "Total"
    cap_matrix = pd.concat([cap_matrix, total_row.to_frame().T])
    
    #rename column headers as the 14 zones:
    cap_matrix = cap_matrix.rename(columns={"Electricity North West": "z10"})
    cap_matrix = cap_matrix.rename(columns={"NGED East Midlands": "z8"})
    cap_matrix = cap_matrix.rename(columns={"NGED South Wales": "z6"})
    cap_matrix = cap_matrix.rename(columns={"NGED South West": "z1"})
    cap_matrix = cap_matrix.rename(columns={"NGED West Midlands": "z7"})
    cap_matrix = cap_matrix.rename(columns={"NPg Northeast": "z12"})
    cap_matrix = cap_matrix.rename(columns={"NPg Yorkshire": "z11"})
    cap_matrix = cap_matrix.rename(columns={"SPEN": "z13"})   
    cap_matrix = cap_matrix.rename(columns={"SPEN Manweb": "z9"})
    cap_matrix = cap_matrix.rename(columns={"SSEN (SHEPD)": "z14"})
    cap_matrix = cap_matrix.rename(columns={"SSEN South": "z2"})
    cap_matrix = cap_matrix.rename(columns={"UKPN Eastern": "z5"})
    cap_matrix = cap_matrix.rename(columns={"UKPN London": "z3"})
    cap_matrix = cap_matrix.rename(columns={"UKPN South East": "z4"})
    
    #SPTL (z13), SHETL (z14) and NGET (all z's): - these refer to transmission connected capacity that are not assigned a specific region, so need to do this manually here:
    #SPTL = Scottish Power Transmission (South Scotland) = z13
    cap_matrix["z13"]=cap_matrix["z13"]+cap_matrix["SPTL"]
    cap_matrix=cap_matrix.drop(columns=["SPTL"])    #removes SPTL column once its added to z13
    
    #SHETL = Scottish Hydro Electric Transmission Ltd (North Scotland) = z14
    cap_matrix["z14"]=cap_matrix["z14"]+cap_matrix["SHETL"]
    cap_matrix=cap_matrix.drop(columns=["SHETL"])
    
    #NGET - tech with NGET capacity only: takes NGET value and splits it proportionately across each zone, based on the capacities already there
    cols = [f"z{i}" for i in range(1, 15)]
    zone_caps = cap_matrix[cols].fillna(0)
    row_totals = zone_caps.sum(axis=1)
    weights = zone_caps.div(row_totals.replace(0, np.nan), axis=0)
    nget = cap_matrix["NGET"].fillna(0)
    cap_matrix[cols] = zone_caps.add(weights.mul(nget, axis=0), fill_value=0)
    cap_matrix = cap_matrix.drop(columns="NGET")    #remove nget column
    
    # %% GENERATION CAPACITY MATRIX - matrix of generation technology x DNO license area
    gen_cap_matrix = cap_matrix[cap_matrix.index.str.contains("Gen", case=False)] #generation technology x DNO license area (zones 1-14)
    
    #rename generation capacity matrix indexes:
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB001": "Non-renewable CHP >1 MW"})          
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB002": "Non-renewable CHP <1 MW"}) 
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB003": "Micro CHP"}) 
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB004": "Renewable Engines"})                        # Landfill Gas, Sewage Gas, Biogas
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB005": "Non-renewable Engines (Diesel)"})           # Diesel, non CHP
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB006": "Non-renewable Engines (Gas)"})              # Gas, non CHP
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB007": "Fuel cells"})                               # Gas, non CHP                      TODO: Check why these capacities are all 0
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB008": "OCGT"})                                     # non CHP
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB009": "CCGT"})                                     # non CHP
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB010": "Biomass"})                                  # Biomass & Energy Crops (including CHP)
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB011": "Waste incineration"})                       # Waste Incineration (including CHP)
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB012": "Solar large"})                              # Large (G99)
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB013": "Solar small"})                              # Small (G98/G83)
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB014": "Offshore wind"})  
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB015": "Onshore wind >1 MW"})
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB016": "Onshore wind <1 MW"})
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB017": "Marine"})
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB018": "Hydro"})
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB019": "Geothermal"})
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB020": "Nuclear"})
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB021": "Coal"})
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB022": "Interconnector"})
    gen_cap_matrix = gen_cap_matrix.rename(index={"Gen_BB023": "Hydrogen"})                                 #'hydrogen fuelled generation' (I think this is hydrogen CCGT)
    #note BB024 = off-grid offshore wind, so not included.
    
    #re-order columns
    zone_cols = [c for c in gen_cap_matrix.columns if re.fullmatch(r"z\d+", c)]
    other_cols = [c for c in gen_cap_matrix.columns if c not in zone_cols]
    zone_cols_sorted = sorted(zone_cols, key=lambda x: int(x[1:]))
    gen_cap_matrix = gen_cap_matrix[zone_cols_sorted + other_cols]
    
    #Corrections:
    #solar
    solar_sum = gen_cap_matrix[gen_cap_matrix.index.str.contains("Solar")].sum()                #sum duplicate rows, given that there are different scales of solar (large and small)
    gen_cap_matrix.loc["Solar"] = solar_sum                                                     #add as a new row
    gen_cap_matrix = gen_cap_matrix.drop(["Solar large","Solar small"])                         #drop the original rows
        
    #onshore wind:
    wind_sum = gen_cap_matrix[gen_cap_matrix.index.str.contains("Onshore wind")].sum()          #sum duplicate rows, given that there are different scales of solar (>1 MW and <1 MW) 
    gen_cap_matrix.loc["Onshore Wind"] = wind_sum                                               #add as a new row
    gen_cap_matrix = gen_cap_matrix.drop(["Onshore wind >1 MW","Onshore wind <1 MW"])           #drop the original rows
    
    #non-renewable CHP:
    chp_sum = gen_cap_matrix[gen_cap_matrix.index.str.contains("Non-renewable CHP")].sum()      #sum duplicate rows
    gen_cap_matrix.loc["Non-renewable CHP"] = chp_sum #add as a new row
    gen_cap_matrix = gen_cap_matrix.drop(["Non-renewable CHP >1 MW","Non-renewable CHP <1 MW"]) #drop the original rows
    
    #NGET corrections - allocating nget capacity across z1-14
    # ccgt capacity
    dno_ratios_ccgt = np.array([2140,2350,410,3510,2660,2200,0,4460,1380,1720,5010,0,0,1180])       #uses values in ccgt_nget - based on current isntalled capacities
    gen_cap_matrix.loc["CCGT", gen_cap_matrix.columns[:14]] =(dno_ratios_ccgt / dno_ratios_ccgt.sum()) * gen_cap_matrix.loc["CCGT", gen_cap_matrix.columns[15]]
    
    # nuclear capacity
    dno_ratios_nuclear = np.array([3200,0,0,0,5400,0,0,0,2600,0,0,0,0,0])                           #11.2 GW total based on FES EE 2040 (3.2 GW at Sizewell C (Z5), 2.2 GW at Bradwell B (Z5), 2.6 GW at Wylfa (Z9))
    gen_cap_matrix.loc["Nuclear", gen_cap_matrix.columns[:14]] = (dno_ratios_nuclear / dno_ratios_nuclear.sum()) * gen_cap_matrix.loc["Nuclear", gen_cap_matrix.columns[15]]
    
    # offshore wind capacity
    dno_ratios_offshore_wind = np.array([5943,2641,0,3526,12656,0,0,1114,1077,2464,5280,10580,35100,11700]) #uses values in offshore_wind_nget excel spreadsheet in 'model_preperation' folder to distribute capacity across dno regions        
    gen_cap_matrix.loc["Offshore wind", gen_cap_matrix.columns[:14]] = (dno_ratios_offshore_wind / dno_ratios_offshore_wind.sum()) * gen_cap_matrix.loc["Offshore wind", gen_cap_matrix.columns[15]] #dno capacities
    gen_cap_matrix.loc["Offshore wind", gen_cap_matrix.columns[14]] = 0 #nget value
    gen_cap_matrix.loc["Offshore wind", gen_cap_matrix.columns[15]] =  gen_cap_matrix.loc["Offshore wind", gen_cap_matrix.columns[:14]].sum() #total
    
    # tidal stream maximum capacity (based on distribution of 11 GW)
    
    gen_cap_matrix.loc["Tidal Stream", gen_cap_matrix.columns[:14]]=np.array([3020,170,0,0,0,408,0,0,701,0,0,0,450,6196]) #dno capacities
    gen_cap_matrix.loc["Tidal Stream", gen_cap_matrix.columns[14]]=0 #nget value
    gen_cap_matrix.loc["Tidal Stream", gen_cap_matrix.columns[15]]=np.array([3020,170,0,0,0,408,0,0,701,0,0,0,450,6196,0]).sum() #total
    
    # interconnector capacity
    dno_ratios_interconnectors = (np.array([1.4,0,0,8.8,0,0.5,0,1.4,0.5,0,0,1.4,0.5,0])) *1000 #2025 interconnector capacity by zone (MW)
    gen_cap_matrix.loc["Interconnector", gen_cap_matrix.columns[:14]] = (dno_ratios_interconnectors / dno_ratios_interconnectors.sum()) * gen_cap_matrix.loc["Interconnector", gen_cap_matrix.columns[15]] 
    
    int_cap_2025 = (np.array([1.4,0,0,8.8,0,0.5,0,1.4,0.5,0,0,1.4,0.5,0])) *1000    
    int_cap_tot_2040=gen_cap_matrix.loc["Interconnector", "Total"]                  #total interconnector capacity (MW)
    gen_cap_matrix.loc["Interconnector", gen_cap_matrix.columns[:14]] = int_cap_2025*(int_cap_tot_2040/sum(int_cap_2025)) #interconnector zonal capacities scaled up based on current zonal capacites (only available as NGET in NESO FES)
    
    #save to excel
    with pd.ExcelWriter(file_path / "capacities_by_zone.xlsx", engine="openpyxl", mode="a", if_sheet_exists="replace") as w:
        gen_cap_matrix.to_excel(w, sheet_name="Generation Capacity")
        
    #save to pickle
    gen_cap_matrix.to_pickle(file_path / "gen_cap_matrix.pkl")
    
    # %% STORAGE CAPACITY MATRIX
    sto_cap_matrix = cap_matrix[cap_matrix.index.str.contains("Srg", case=False)]   #includes storage, I&C flexibility and Domestic flexibility
    sto_cap_matrix = sto_cap_matrix.rename(index={"Srg_BB001": "Batteries"})                                 #Storage
    sto_cap_matrix = sto_cap_matrix.rename(index={"Srg_BB002": "Domestic batteries"})                        #Storage
    sto_cap_matrix = sto_cap_matrix.rename(index={"Srg_BB003": "Pumped Hydro"})                              #Storage
    sto_cap_matrix = sto_cap_matrix.rename(index={"Srg_BB004": "Other"})                                     #Storage 
    sto_cap_matrix = sto_cap_matrix.rename(index={"Srg_BB005": "V2G"})                                       #Storage
    sto_cap_matrix = sto_cap_matrix.rename(index={"Srg_BB006a": "I&C Flexibility (TouT)"})                   #I&C flexibility
    sto_cap_matrix = sto_cap_matrix.rename(index={"Srg_BB007a": "Electric Vehicle Smart Charging (TouT)"})   #Domestic flexibility TODO: seems to be missing rows from sto_cap_matrix
    sto_cap_matrix = sto_cap_matrix.rename(index={"Srg_BB008a": "Domestic Flexibility (TouT)"})              #Domestic flexibility TODO: seems to be missing rows from sto_cap_matrix
    
    #re-order columns
    zone_cols = [c for c in sto_cap_matrix.columns if re.fullmatch(r"z\d+", c)]
    other_cols = [c for c in sto_cap_matrix.columns if c not in zone_cols]
    zone_cols_sorted = sorted(zone_cols, key=lambda x: int(x[1:]))
    sto_cap_matrix = sto_cap_matrix[zone_cols_sorted + other_cols]
    
    #Corrections:
    #Batteries
    batteries_sum = sto_cap_matrix[sto_cap_matrix.index.str.contains("atteries")].sum()                #sum batteries and domestic batteries
    sto_cap_matrix.loc["Batteries"] = batteries_sum                                                    #add as a new row
    sto_cap_matrix = sto_cap_matrix.drop(["Domestic batteries"])                                       #drop the original rows
    
    #save to excel
    with pd.ExcelWriter(file_path / "capacities_by_zone.xlsx", engine="openpyxl", mode="a", if_sheet_exists="replace") as w:
        sto_cap_matrix.to_excel(w, sheet_name="Storage Capacity")
        
    #save to pickle
    sto_cap_matrix.to_pickle(file_path / "sto_cap_matrix.pkl")
    
    # %% DEMAND MATRIX
    
    dem_matrix = pd.DataFrame(index=bb_id, columns=bb_dno) # Initialize empty DataFrame to store the data
    for i in bb_id:      #Loop over combinations
        for j in bb_dno:
            filtered_data = data[(data["FES Pathway"] == fes_pathway) & (data["Unit"] == "GWh") & (data["Building Block ID Number"] == i) & (data["DNO License Area"] == j)]
            total_energy = filtered_data[year_capacity].sum()
            dem_matrix.loc[i,j]=total_energy    # Store in matrix
    
    dem_matrix["Total"] = dem_matrix.sum(axis=1) # Add a "Total" column (sum across each row)
    dem_matrix = dem_matrix[dem_matrix.index.str.contains("Dem")]
    dem_matrix= dem_matrix.iloc[2:]    #remove first 3 rows 
    
    #rename demand matrix indexes:
    dem_matrix= dem_matrix.rename(index={"Dem_BB003": "Demand"})  
    dem_matrix= dem_matrix.rename(index={"Dem_BB004": "Residential HP Demand"}) 
    dem_matrix= dem_matrix.rename(index={"Dem_BB005": "I&C HP Demand"}) 
    dem_matrix= dem_matrix.rename(index={"Dem_BB006": "EV Demand 1"}) 
    dem_matrix= dem_matrix.rename(index={"Dem_BB007": "EV Demand 2"})
    dem_matrix= dem_matrix.rename(index={"Dem_BB008": "Baseline Demand"})
    dem_matrix= dem_matrix.rename(index={"Dem_BB008a": "Baseline Domestic True Demand"})
    dem_matrix= dem_matrix.rename(index={"Dem_BB008b": "Baseline Domestic True Demand"})
    dem_matrix= dem_matrix.rename(index={"Dem_BB009": "Hydrogen electrolysis"})
    
    #rename demand matrix columns:
    dem_matrix = dem_matrix.rename(columns={"Electricity North West": "z10"})
    dem_matrix = dem_matrix.rename(columns={"NGED East Midlands": "z8"})
    dem_matrix = dem_matrix.rename(columns={"NGED South Wales": "z6"})
    dem_matrix = dem_matrix.rename(columns={"NGED South West": "z1"})
    dem_matrix = dem_matrix.rename(columns={"NGED West Midlands": "z7"})
    dem_matrix = dem_matrix.rename(columns={"NPg Northeast": "z12"})
    dem_matrix = dem_matrix.rename(columns={"NPg Yorkshire": "z11"})
    dem_matrix = dem_matrix.rename(columns={"SPEN": "z13"})
    dem_matrix = dem_matrix.rename(columns={"SPEN Manweb": "z9"})
    dem_matrix = dem_matrix.rename(columns={"SSEN (SHEPD)": "z14"})
    dem_matrix = dem_matrix.rename(columns={"SSEN South": "z2"})
    dem_matrix = dem_matrix.rename(columns={"UKPN Eastern": "z5"})
    dem_matrix = dem_matrix.rename(columns={"UKPN London": "z3"})
    dem_matrix = dem_matrix.rename(columns={"UKPN South East": "z4"})
    
    #combine NGET, SPTL and SHETL with relevant regions
    #SPTL = z13
    dem_matrix["z13"]=dem_matrix["z13"]+dem_matrix["SPTL"]
    dem_matrix=dem_matrix.drop(columns=["SPTL"])
    #SHETL = z14
    dem_matrix["z14"]=dem_matrix["z14"]+dem_matrix["SHETL"]
    dem_matrix=dem_matrix.drop(columns=["SHETL"])
    
    regional_dem=dem_matrix.iloc[:5].sum()
    total_demand = regional_dem[:-1].sum()
    regional_dem_ratios=regional_dem/total_demand
    
    #re-order columns - dem_matrix
    zone_cols = [c for c in dem_matrix.columns if re.fullmatch(r"z\d+", c)]
    other_cols = [c for c in dem_matrix.columns if c not in zone_cols]
    zone_cols_sorted = sorted(zone_cols, key=lambda x: int(x[1:]))
    dem_matrix = dem_matrix[zone_cols_sorted + other_cols]
    
    #re-order index - regional_dem_ratios
    regional_dem_ratios = regional_dem_ratios.sort_index(key=lambda idx: idx.str.extract(r'(\d+)', expand=False).astype(float))
    
    #interconnector demand regional ratios
    regional_interconnector_export_ratios = (gen_cap_matrix.loc["Interconnector"].iloc[:14]) / (gen_cap_matrix.loc["Interconnector"].iloc[:14].sum())
    
    
    #save to excel
    with pd.ExcelWriter(file_path / "capacities_by_zone.xlsx", engine="openpyxl", mode="a", if_sheet_exists="replace") as w:
        dem_matrix.to_excel(w, sheet_name="Demand")
    
    #save to pickle
    dem_matrix.to_pickle(file_path / "dem_matrix.pkl")
    regional_dem_ratios.to_pickle(file_path / "regional_dem_ratios.pkl")
    regional_interconnector_export_ratios.to_pickle(file_path / "regional_interconnector_export_ratios.pkl")

    # Save to .csv
    dem_matrix.to_csv(file_path / "dem_matrix.csv", index=True)
    regional_dem_ratios.to_csv(file_path / "regional_dem_ratios.csv", index=True)
    regional_interconnector_export_ratios.to_csv(file_path / "regional_interconnector_export_ratios.csv", index=True)

    #return data to main file:
    return gen_cap_matrix, sto_cap_matrix, dem_matrix

# Only runs if you execute this file directly
if __name__ == "__main__":
    main(2030, "Electric Engagement")