 # -*- coding: utf-8 -*-
"""
Created on Thu Feb 20 12:08:36 2025
PyPSA-UK model, running 2040 case, with capacity expansion of tidal stream, offshore wind and battery storage

@author: danie

Updated on Tue Oct 27 2026
@second_author: mario
PyPSA-UK model, running 2040 case, with capacity expansion of tidal range, offshore wind and battery storage
PyPSA version 1.0.7
"""

# %% imports
import pypsa, numpy as np
import pandas as pd
from openpyxl import load_workbook
import pickle
import warnings
import matplotlib.pyplot as plt
import gc
import time
import os 
import sys
import multiprocessing as mp
from datetime import datetime
from model_preparation.cost_data import cost_data_formatting
import model_preparation.regional_capacity_allocation.regional_capacity_allocation_2026_04_10 as rca
import importlib
import logging
from pathlib import Path

hybrid_cost_case = "max_hybrid_cost"  # Choose "min_hybrid_cost" or "max_hybrid_cost".
if hybrid_cost_case not in {"min_hybrid_cost", "max_hybrid_cost"}:
    raise ValueError(f"Unsupported hybrid cost case: {hybrid_cost_case}")

output_plots = Path(__file__).resolve().parent / "output" / hybrid_cost_case
output_plots.mkdir(parents=True, exist_ok=True)
celtic_zone = "z1"
data_year = 2020
run_label = f"celtic_{data_year}_{celtic_zone}_{hybrid_cost_case}"

logger = logging.getLogger("gurobipy")
logger.propagate = False

RUN = True  # Set to True to run the model, False to skip the model run and only plot results from previous runs

# %% user defined inputs
fes_pathway="Electric Engagement"  #user defined choice between "Electric Engagement", "Falling behind", "Holistic Transition" and "Hydrogen Evolution"
scenario = fes_pathway
year_costs = 2040                  #year used to strip cost data from DESNZ cost excel spreadsheet
year_capacity = 2040               #year used to strip installed capacity data from NESO FES

demand_scaling= {"Electric Engagement": 617/617,"Holistic Transition": 564/617,"Hydrogen Evolution": 594/617 ,"Falling Behind":434/617} #NESO Fes tab 'Key Stats' -- Check factor: was 618 the 617TWh for 2040 electric engagement?
carbon_emissions_constraint= {"Electric Engagement": 1,"Holistic Transition": 1,"Hydrogen Evolution": 2} #NESO FES tab F.10, MtCO2. Note - values in F.03 are higher because they include other energy vectors, not just from electricty generation
interconnector_import = {"Electric Engagement":52e6 ,"Holistic Transition":39e6 ,"Hydrogen Evolution": 34e6, "Falling Behind": 21e6} #NESO FES tab Energy Flow Diagram, TWh
interconnector_export = {"Electric Engagement":104e6 ,"Holistic Transition":88e6 ,"Hydrogen Evolution": 84e6, "Falling Behind": 87e6} #NESO FES tab Energy Flow Diagram, TWh
dsf =  {"Electric Engagement": 35.0e3,"Holistic Transition": 33.0e3,"Hydrogen Evolution": 14.8e3, "Falling Behind": 11.0e3} # demand side flex (MW), NESO FES F.52, only EE has correct value for 2040 (polyfit), others need updating

if RUN:
    # %% run cost data formatting and regional capacities
    cost_data_formatting.main(2023)                                                         #cost data from DESNZ
    cost_data_formatting.main(2025)                                                         #cost data from DESNZ

    # importlib.reload(rca)
    gen_cap_matrix, sto_cap_matrix, dem_matrix = rca.main(year_capacity,fes_pathway)    #capacity data by DNO region from NESO

    # %% load data
    timeseries_data = pd.read_csv("model_preparation/power_data/data_inputs_14_zones_2020.csv")  #capacity factors for onshore wind and solar PV by DNO region, from atlite
    demand_data = pd.read_csv('model_preparation/national_demand/scaled_demand_2040_national_demand.csv')  #scaled demand data for 2040, based on NESO FES and Pennock et al. (2023)

    # Remove leap year data (29th February) - not necessary if using a non-leap year
    timeseries_data = timeseries_data[~((timeseries_data.index >= 1418) & (timeseries_data.index <= 1441))]
    demand_data = demand_data[~((demand_data.index >= 1418) & (demand_data.index <= 1441))]

    regional_dem_ratios = pd.read_pickle("model_preparation/regional_capacity_allocation/regional_dem_ratios.pkl")
    regional_interconnector_export_ratios = pd.read_pickle("model_preparation/regional_capacity_allocation/regional_interconnector_export_ratios.pkl")

    cost_data_2023 = pd.read_pickle("model_preparation/cost_data/cost_data_2023.pkl")
    cost_data_2025 = pd.read_pickle("model_preparation/cost_data/cost_data_2025.pkl")
    capital_cost_row_2025 = 49 #medium capital cost row in cost_data.pkl
    dispatch_cost_row_2025 = 54 #dispatch cost row in cost_data.pkl
    dispatch_cost_row_2023 = 51 #dispatch cost row in cost_data.pkl
    gen_cap_matrix = pd.read_pickle("model_preparation/regional_capacity_allocation/gen_cap_matrix.pkl")
    sto_cap_matrix = pd.read_pickle("model_preparation/regional_capacity_allocation/sto_cap_matrix.pkl")
    dem_matrix = pd.read_pickle("model_preparation/regional_capacity_allocation/dem_matrix.pkl")

    ## HYBRID OFFSHORE WIND AND WAVE DATA (combined capacity factor)


    #hybrid_data_celtic = pd.read_csv('Celtic_Sea_UK_2025_power.csv', usecols=['Time', 'Combined_Capacity_Factor'], date_format='%Y-%m-%d %H:%M:%S', parse_dates=['Time'])
    # hybrid_data_havbredey = pd.read_csv('Havbredey_Scotland_2025_power.csv', usecols=['Time', 'Combined_Capacity_Factor'], date_format='%Y-%m-%d %H:%M:%S', parse_dates=['Time'])    
    #hybrid_data = hybrid_data[~((hybrid_data.index >= 1418) & (hybrid_data.index <= 1441))]  # Remove leap year data (29th February)

    celtic_data_profiles = pd.read_csv("Celtic_Sea_UK_2020_power.csv", usecols=["Wind_Capacity_Factor", "Wave_Capacity_Factor", "Combined_Capacity_Factor"])
    havbredey_data_profiles = pd.read_csv("Havbredey_Scotland_2020_power.csv", usecols=["Wind_Capacity_Factor", "Wave_Capacity_Factor", "Combined_Capacity_Factor"])
    celtic_data_profiles = celtic_data_profiles[~((celtic_data_profiles.index >= 1418) & (celtic_data_profiles.index <= 1441))]  # Remove leap year data (29th February)
    havbredey_data_profiles = havbredey_data_profiles[~((havbredey_data_profiles.index >= 1418) & (havbredey_data_profiles.index <= 1441))]  # Remove leap year data (29th February)


# Constants for characteristics of specific technologies

dur_com_air=20                      #duration of compressed air storage 
dur_bat=2                           #duration of battery storage
dur_pum_hydro=16                    #duration of pumped hydro storage 

mar_pri_int=300                       #marginal price interconnector

# cap_bat= 81000                      #capital cost, battery

eff_com_air_cha=0.8                 #efficiency, compressed air charging
eff_com_air_dis=0.8                 #efficiency, compressed air discharging

# %% HYBRID COSTS

floating_wind_capex = (140 + 2500) * 1000                      #£/MW installed - pre-development + construction cost + infrastructure for wind then wave 
floating_wind_opex = 89000                                     #£/MW/year - fixed O&M + insurance + connection and system use for wind then wave
r_floating_wind = 0.078
n_floating_wind = 28
cap_floating_wind = floating_wind_capex * (r_floating_wind / (1-(1+r_floating_wind)**-n_floating_wind)) + floating_wind_opex #based on net present value, including opex

wave_capex = (150 + 3600 + (5800/9)) * 1000
wave_opex = 28300 + 8300 + 22500
r_wave = 0.084
n_wave = 20
cap_wave = wave_capex * (r_wave / (1-(1+r_wave)**-n_wave)) + wave_opex

total_wind_capacity = 4500 + 1500  # MW
total_wave_capacity = 103 + 140    # MW

if hybrid_cost_case == "min_hybrid_cost":
    cap_hybrid = cap_floating_wind * (
        total_wind_capacity / (total_wind_capacity + total_wave_capacity)
    )
else:
    cap_hybrid = (
        cap_floating_wind * total_wind_capacity
        + cap_wave * total_wave_capacity
    ) / (total_wind_capacity + total_wave_capacity)

hybrid_capital_cost = np.array([cap_hybrid]) #testing just baseline case


snapshots = 8760 # hours in a year
# %% build base network (everything that remains consistant across sceanrios)
network = None   # tells linters "yes, this name exists"
def build_base_network():
    network = pypsa.Network()
    network.set_snapshots(range(snapshots))

    zones=["z1","z2","z3","z4","z5","z6","z7","z8","z9","z10","z11","z12","z13","z14"]          # create buses/zones - 14 DNO regions
    for zone in zones:
        network.add("Bus",zone)
    
    GB_load = (np.array(demand_data['Demand (MW)']) * demand_scaling[scenario])                    # demand (loads) by bus/zone - this will change depending on scenario
    #GB_load = np.full(8760, 89688.55960828939)      
                          
    for k in range(1,15):
        z = f"z{k}"
        network.add("Load",f"load_{z}", bus=z, p_set=GB_load*regional_dem_ratios[z])             #load - conventional demand 
        #network.add("Load",f"load_export_{z}", bus=z, p_set=GB_load*regional_dem_ratios[z])     #load - interconnector export
    network.loads

    network.add("Link","z1-z2", bus0="z1", bus1="z2", p_nom=5900, p_min_pu=-1)                  # network transmission (link) constraints - see neso_2025_ETYS24 Boundary Chart Data.xlsx
    network.add("Link","z2-z3", bus0="z2", bus1="z3", p_nom=11600, p_min_pu=-1)
    network.add("Link","z2-z4", bus0="z2", bus1="z4", p_nom=20700, p_min_pu=-1)
    network.add("Link","z2-z5", bus0="z2", bus1="z5", p_nom=1e10, p_min_pu=-1)
    network.add("Link","z2-z7", bus0="z2", bus1="z7", p_nom=22900, p_min_pu=-1)
    network.add("Link","z2-z8", bus0="z2", bus1="z8", p_nom=22900, p_min_pu=-1)
    network.add("Link","z3-z4", bus0="z3", bus1="z4", p_nom=11600, p_min_pu=-1)
    network.add("Link","z3-z5", bus0="z3", bus1="z5", p_nom=11600, p_min_pu=-1)
    network.add("Link","z4-z5", bus0="z4", bus1="z5", p_nom=1e10, p_min_pu=-1)
    network.add("Link","z5-z8", bus0="z5", bus1="z8", p_nom=22900, p_min_pu=-1)
    network.add("Link","z6-z7", bus0="z6", bus1="z7", p_nom=1e10, p_min_pu=-1)
    network.add("Link","z6-z9", bus0="z6", bus1="z9", p_nom=27300, p_min_pu=-1)
    network.add("Link","z7-z8", bus0="z7", bus1="z8", p_nom=1e10, p_min_pu=-1)
    network.add("Link","z7-z9", bus0="z7", bus1="z9", p_nom=27300, p_min_pu=-1)
    network.add("Link","z7-z10", bus0="z7", bus1="z10", p_nom=27300, p_min_pu=-1)
    network.add("Link","z8-z10", bus0="z8", bus1="z10", p_nom=27300, p_min_pu=-1)
    network.add("Link","z8-z11", bus0="z8", bus1="z11", p_nom=27300, p_min_pu=-1)
    network.add("Link","z9-z10", bus0="z9", bus1="z10", p_nom=1e10, p_min_pu=-1)
    network.add("Link","z10-z11", bus0="z10", bus1="z11", p_nom=1e10, p_min_pu=-1)
    network.add("Link","z10-z12", bus0="z10", bus1="z12", p_nom=1e10, p_min_pu=-1)
    network.add("Link","z10-z13", bus0="z10", bus1="z13", p_nom=21500, p_min_pu=-1)
    network.add("Link","z11-z12", bus0="z11", bus1="z12", p_nom=23600, p_min_pu=-1)
    network.add("Link","z12-z13", bus0="z12", bus1="z13", p_nom=21500, p_min_pu=-1)
    network.add("Link","z13-z14", bus0="z13", bus1="z14", p_nom=15300, p_min_pu=-1)
    network.links

# Update these values with the correct CO2 emissions for each technology
    network.add("Carrier", "CCGT", co2_emissions=0.36/0.55)    
    network.add("Carrier", "OCGT", co2_emissions=0.45/0.35)
    network.add("Carrier", "Gas engines", co2_emissions=0.51/0.40)
    network.add("Carrier", "Diesel engines", co2_emissions=0.51/0.40)
    # network.add("Carrier", "Gas", co2_emissions=0.51/0.40)
    network.add("Carrier", "CHP", co2_emissions=0.51/0.8)
    network.add("Carrier", "Hydrogen Turbine", co2_emissions=0)  
    network.add("Carrier", "EfW", co2_emissions=0.51/0.25)
    network.add("Carrier", "Biomass", co2_emissions=0.15/0.3)
    network.add("Carrier", "Solar PV", co2_emissions=0)
    network.add("Carrier", "Onshore Wind", co2_emissions=0)
    network.add("Carrier", "Offshore Wind", co2_emissions=0)
    # network.add("Carrier", "Tidal Stream", co2_emissions=0)
    # network.add("Carrier", "Tidal Range", co2_emissions=0)
    network.add("Carrier", "Hydroelectric", co2_emissions=0)
    network.add("Carrier", "Pumped Hydro", co2_emissions=0)
    network.add("Carrier", "Nuclear", co2_emissions=0)
    network.add("Carrier", "Battery", co2_emissions=0)
    network.add("Carrier", "Air Storage", co2_emissions=0)              #covers liquid air and compressed air
    # network.add("Carrier", "Hydrogen Storage", co2_emissions=0)
    network.add("Carrier", "Interconnector_import", co2_emissions=0)
    # network.add("Carrier", "Interconnector_export", co2_emissions=0)
    network.add("Carrier", "DSF", co2_emissions=0)
    # network.add("Carrier", "Load Shed", co2_emissions=0)
    network.add("Carrier", "Hybrid Offshore Wind and Wave", co2_emissions=0)  
    network.add("Carrier", "Floating Offshore Wind", co2_emissions=0) 
    network.add("Carrier", "Wave", co2_emissions=0)

    # %% create zones
    zones = [f"z{j}" for j in range(1, 15)]                                     # assigns generation/storage/interconnection/demand side response/load shedding capacities by zone
    for z in zones: 

        # %% solar pv
        network.add("Generator",f"Solar PV {z}",bus=z,p_nom=gen_cap_matrix.loc["Solar",z],                  
                    p_max_pu=np.array(timeseries_data.get(f"PV_{z.upper()}")), carrier="Solar PV", 
                    marginal_cost=0)
        
        # %% onshore wind
        network.add("Generator", f"Onshore Wind {z}", bus=z, p_nom=gen_cap_matrix.loc["Onshore Wind",z],    
                    p_max_pu=np.array(timeseries_data.get(f"W_On_{z.upper()}")), carrier="Onshore Wind", 
                    marginal_cost=0)
        
        # %% offshore wind - 2025 costs
        network.add("Generator",f"Offshore Wind {z}",bus=z,p_nom_extendable=True,p_max_pu=np.array(timeseries_data.get(f"W_Off_{z.upper()}")),carrier="Offshore Wind",
                    p_nom_max=gen_cap_matrix.loc["Offshore wind",z],                 
                    capital_cost=cost_data_2025.loc[capital_cost_row_2025,(cost_data_2025.columns=="Fixed Offshore Wind") & (cost_data_2025.iloc[0] == year_costs)].iat[0],
                    marginal_cost=cost_data_2025.loc[dispatch_cost_row_2025,(cost_data_2025.columns=="Fixed Offshore Wind") & (cost_data_2025.iloc[0] == year_costs)].iat[0])
        
        # %% hydrogen turbine - 2023 costs
        network.add("Generator", f"Hydrogen Turbine {z}", bus=z, p_nom=gen_cap_matrix.loc["Hydrogen",z], carrier="Hydrogen Turbine",                  
                    marginal_cost=
                    # 198)
                    cost_data_2023.loc[dispatch_cost_row_2023,(cost_data_2023.columns=="Hydrogen CCGT (NOAK)") & (cost_data_2023.iloc[0] == year_costs)].iat[0])
        
        # %% nuclear - 2023 costs
        network.add("Generator",f"Nuclear {z}",bus=z,p_nom=gen_cap_matrix.loc["Nuclear",z],carrier="Nuclear",
                    p_min_pu=0.76, ramp_limit_up=0.05, ramp_limit_down=0.05,
                    marginal_cost=5) #5 in original code, 7.5 in the cost code, 7 in previous wsl code
        
        # %% biomass - 2023 costs
        network.add("Generator",f"Biomass {z}",bus=z,p_nom=gen_cap_matrix.loc["Biomass",z],carrier="Biomass",
                    marginal_cost=
                    # 35)
                    cost_data_2023.loc[dispatch_cost_row_2023,(cost_data_2023.columns=="Dedicated Biomass") & (cost_data_2023.iloc[0] == year_costs)].iat[0])
        
        # %% EfW - 2023 costs
        network.add("Generator",f"EfW {z}",bus=z,p_nom=gen_cap_matrix.loc["Waste incineration",z],carrier="EfW",
                    marginal_cost=
                    # 60)
                    cost_data_2023.loc[dispatch_cost_row_2023,(cost_data_2023.columns=="EfW") & (cost_data_2023.iloc[0] == year_costs)].iat[0])   
    
        # %% Hydroelectric - 2023 costs
        network.add("Generator",f"Hydroelectric {z}",bus=z,p_nom=gen_cap_matrix.loc["Hydro",z],carrier="Hydroelectric",
                    e_sum_max=4e6*(gen_cap_matrix.loc["Hydro",z]/gen_cap_matrix.loc["Hydro","Total"]),
                    marginal_cost=
                    # 60)
                    cost_data_2023.loc[dispatch_cost_row_2023,(cost_data_2023.columns=="Hydro 516MW") & (cost_data_2023.iloc[0] == year_costs)].iat[0])
    
        # %% CCGT - 2025 costs
        network.add("Generator",f"CCGT {z}",bus=z,p_nom=gen_cap_matrix.loc["CCGT",z],carrier="CCGT",
                    marginal_cost=
                    # 113)
                    cost_data_2025.loc[dispatch_cost_row_2025,(cost_data_2025.columns=="Gas CCGT 93% Load Factor") & (cost_data_2025.iloc[0] == year_costs)].iat[0])
        
        # %% OCGT - 2025 costs
        network.add("Generator",f"OCGT {z}",bus=z,p_nom=gen_cap_matrix.loc["OCGT",z],carrier="OCGT",
                    marginal_cost=
                    # 175)
                    cost_data_2025.loc[dispatch_cost_row_2025,(cost_data_2025.columns=="Gas OCGT 760MW 5% Load Factor") & (cost_data_2025.iloc[0] == year_costs)].iat[0])
        
        # %% Gas engines - 2025 costs
        network.add("Generator",f"Gas engines {z}",bus=z,p_nom=gen_cap_matrix.loc["Non-renewable Engines (Gas)",z],carrier="Gas engines",
                    marginal_cost=
                    # 175)
                    cost_data_2025.loc[dispatch_cost_row_2025,(cost_data_2025.columns=="Gas Reciprocating Engine 30%") & (cost_data_2025.iloc[0] == year_costs)].iat[0])
    
        # %% Diesel engines - 2023 costs
        network.add("Generator",f"Diesel engines {z}",bus=z,p_nom=gen_cap_matrix.loc["Non-renewable Engines (Diesel)",z],carrier="Diesel engines",
                    marginal_cost=
                    # 175)
                    cost_data_2023.loc[dispatch_cost_row_2023,(cost_data_2023.columns=="Recip Diesel 2000 hr") & (cost_data_2023.iloc[0] == year_costs)].iat[0])

        # %% CHP - 2023 costs
        network.add("Generator",f"CHP {z}",bus=z,p_nom=gen_cap_matrix.loc["Non-renewable CHP",z],carrier="CHP",
                    marginal_cost=cost_data_2023.loc[dispatch_cost_row_2023,(cost_data_2023.columns=="CCGT CHP mode") & (cost_data_2023.iloc[0] == year_costs)].iat[0])

        # %% interconnector - import
        network.add("Generator",f"Interconnector_import {z}",bus=z,p_nom=gen_cap_matrix.loc["Interconnector",z],p_min_pu=0,p_max_pu=1,carrier="Interconnector_import",
                    # e_sum_min=interconnector_import[scenario] * (gen_cap_matrix.loc["Interconnector",z]/gen_cap_matrix.loc["Interconnector","Total"]),
                    e_sum_max=(interconnector_import[scenario] + 1e6) *(gen_cap_matrix.loc["Interconnector",z]/gen_cap_matrix.loc["Interconnector","Total"]),
                    marginal_cost=mar_pri_int)  # TODO: ideally this should come from cost_data_formatting.py
       
        # # %% interconnector - export
        # network.add("Generator",f"Interconnector_export {z}",bus=z,p_nom=gen_cap_matrix.loc["Interconnector",z],carrier="Interconnector_export",
        #             sign=-1,p_min_pu=0,p_max_pu=1,
        #             e_sum_min=interconnector_export[scenario] * (gen_cap_matrix.loc["Interconnector",z]/gen_cap_matrix.loc["Interconnector","Total"]),
        #             e_sum_max=(interconnector_export[scenario] + 1e6) * (gen_cap_matrix.loc["Interconnector",z]/gen_cap_matrix.loc["Interconnector","Total"]),
        #             marginal_cost=0)  # TODO: ideally this should come from cost_data_formatting.py
      
        # %% Battery storage 
        # network.add("StorageUnit",f"Battery {z}",bus=z,p_nom_extendable=True,carrier="Battery",
        #             p_nom_max=sto_cap_matrix.loc["Batteries",z],
        #             p_nom_min=sto_cap_matrix.loc["Batteries",z],
        #             max_hours=2,efficiency_store=0.975,efficiency_dispatch=0.975,state_of_charge_initial=0,
        #             marginal_cost=0, 
        #             capital_cost=cap_bat)   # TODO: ideally this should come from cost_data_formatting.py - based on figures derived from neso

        network.add("StorageUnit",f"Battery {z}",bus=z,p_nom=sto_cap_matrix.loc["Batteries",z],carrier="Battery",
                    max_hours=dur_bat,efficiency_store=0.975,efficiency_dispatch=0.975,state_of_charge_initial=0,
                    marginal_cost=0)

        # %% Air storage
        network.add("StorageUnit",f"Air Storage {z}",bus=z,p_nom=sto_cap_matrix.loc["Other",z],carrier="Air Storage",
                    max_hours=dur_com_air, efficiency_store=eff_com_air_cha, efficiency_dispatch=eff_com_air_dis,
                    state_of_charge_initial=0,
                    marginal_cost=0)
        
        # %% pumped hydro storage
        network.add("StorageUnit",f"Pumped hydro {z}",bus=z,p_nom=sto_cap_matrix.loc["Pumped Hydro",z],carrier="Pumped Hydro",
                    max_hours=dur_pum_hydro, efficiency_store=0.8, efficiency_dispatch=0.93,
                    state_of_charge_initial=0,
                    marginal_cost=0)

        # %% demand side flexibility
        network.add("StorageUnit",f"DSF {z}", bus=z, p_nom=dsf[scenario]*regional_dem_ratios[z],carrier="DSF",      #distriubuted across regions based on renewable capacity
                    state_of_charge_initial= 0,                                
                    max_hours=4, efficiency_store=0.99, efficiency_dispatch=0.99,
                    standing_loss=0.01,
                    marginal_cost=30)
        
        # %% load shed - not needed for bounded/feasible solution
        # network.add("Generator",f"Load shed {z}", bus = z, p_nom=999999, marginal_cost=99999999, carrier="Load Shed")
    
    # %% global constraints
    network.add("GlobalConstraint","co2_limit",type="primary_energy",carrier_attribute="co2_emissions",sense="=",constant=carbon_emissions_constraint[scenario]*1000000)             # FORCED (sense="="), tonnes CO emission after CCS, NESO FES tab F.03
    
    return network

if RUN:
    t0 = time.time()                                                                # build base and pickle
    base = build_base_network()                                                     # calls the function from above
    blob = pickle.dumps(base)                                                       # used later to get a fresh copy of the base network for each scenario
    results = []

    scenario_cases = [
    ("Baseline", None, None, 0, 0, 0),
    ("Floating Offshore Wind", "Floating Offshore Wind", "Wind_Capacity_Factor", cap_floating_wind, 4500, 1500),
    ("Wave", "Wave", "Wave_Capacity_Factor", cap_wave, 103, 140),
    ("Hybrid", "Hybrid Offshore Wind and Wave", "Combined_Capacity_Factor", cap_hybrid, 4500+103, 1500+140),
    ]

    for scenario_label, carrier, profile_column, capital_cost, cap_celtic, cap_havbredey in scenario_cases:

            
        t_start = time.time()
        #print(f"Starting scenario {iteration_idx} with label '{scenario_label}'")
        network = pickle.loads(blob)                                               # clone base network, top then add scenario specific aspects next

        # add Celtic Sea and Havbredey generators with the appropriate profiles and capacities
        if profile_column is not None: 
            network.add("Generator",f"Celtic Sea {scenario_label} {celtic_zone}",bus=celtic_zone,p_nom_extendable=True,
                        p_max_pu=np.array(celtic_data_profiles[profile_column]),carrier=carrier,
                        p_nom_max=cap_celtic, p_nom_min=cap_celtic,
                        capital_cost=capital_cost, marginal_cost=0)

            network.add("Generator",f"Havbredey {scenario_label} z14",bus="z14",p_nom_extendable=True,
                            p_max_pu=np.array(havbredey_data_profiles[profile_column]),carrier=carrier,
                            p_nom_max=cap_havbredey, p_nom_min=cap_havbredey,
                            capital_cost=capital_cost, marginal_cost=0)
        
        try:
            network.optimize(solver_name="gurobi")
        except Exception as exc:
            raise RuntimeError(
                f"Optimization failed for '{scenario_label}' with the Celtic Sea attached to {celtic_zone}."
            ) from exc

        system_cost = getattr(network, "objective", None)
        
        # %%POST PROCESSING

        # Cost breakdown: annualized investment + dispatch cost. Using capital_cost * p_nom_opt, including only technologies that have extendable capacity.
        # Cost decomposition (annual objective terms)
        gen_dispatch_cost = (
            network.generators_t.p.multiply(network.generators.marginal_cost, axis=1)
            .sum()
            .sum()
        )
        storage_dispatch_cost = (
            network.storage_units_t.p_dispatch.multiply(network.storage_units.marginal_cost, axis=1)
            .sum()
            .sum()
        )
        dispatch_cost = float(gen_dispatch_cost + storage_dispatch_cost)

        gen_investment_cost = float(
            (
                network.generators.p_nom_opt.fillna(0.0)
                * network.generators.capital_cost.fillna(0.0)
            ).sum()
        )
        storage_investment_cost = float(
            (
                network.storage_units.p_nom_opt.fillna(0.0)
                * network.storage_units.capital_cost.fillna(0.0)
            ).sum()
        )
        investment_cost = gen_investment_cost + storage_investment_cost


        total_system_cost_check = investment_cost + dispatch_cost
        if not np.isclose(total_system_cost_check, system_cost):
            warnings.warn(
                f"Total system cost check failed"# for scenario '{scenario_label}': "
                f"investment_cost + dispatch_cost = {total_system_cost_check}, "
                f"but system_cost = {system_cost}"
            )

        # Convert the costs to billion GBP for easier readability
        system_cost = system_cost / 1e9
        investment_cost = investment_cost / 1e9
        dispatch_cost = dispatch_cost / 1e9

        # %% emissions
        p = network.generators_t.p                                                              # generator dispatch (MW)
        carrier_emissions = network.generators.carrier.map(network.carriers.co2_emissions)
        total_emissions = (p.mul(carrier_emissions, axis=1)).sum().sum()                        # total emissions (units depend on how you defined co2_emissions)
        
        # %% installed capacity by technology and bus:
        gens = network.generators.copy()
        stor = network.storage_units.copy()

        # --- 0) decide which columns to keep (include p_nom_opt if present in either) ---
        cols = ["carrier", "bus", "p_nom"]
        if "p_nom_opt" in gens.columns or "p_nom_opt" in stor.columns:
            cols.append("p_nom_opt")
        
        combined = pd.concat([gens[cols], stor[cols]], axis=0, ignore_index=False)              # --- 1) combine generators and storage units (power rating components) ---

        if "p_nom_opt" in combined.columns:                                                     # --- 2) compute installed power capacity (prefer p_nom_opt, fallback to p_nom) ---
            combined["installed_capacity"] = combined["p_nom"]
            mask = combined["p_nom_opt"] > 0
            combined.loc[mask, "installed_capacity"] = combined.loc[mask, "p_nom_opt"]
        else:
            combined["installed_capacity"] = combined["p_nom"]

        combined["installed_capacity"] = combined["installed_capacity"].fillna(0)

        buses = network.buses              # --- 3) map buses to zones (fallback to bus name if no zone column) ---
        if "zone" in buses.columns:
            bus_to_zone = buses["zone"]
        else:
            bus_to_zone = pd.Series(buses.index, index=buses.index)
        combined = combined.assign(zone=combined["bus"].map(bus_to_zone))

        results_installed_capacity = (combined.groupby(["carrier", "zone"])["installed_capacity"].sum().unstack(fill_value=0).sort_index().sort_index(axis=1))
        results_installed_capacity = results_installed_capacity.reindex(sorted(results_installed_capacity.columns,key=lambda z: int(str(z).lstrip("zZ"))),axis=1)
        results_installed_capacity["Total"] = results_installed_capacity.sum(axis=1) 
        results_installed_capacity.loc["Total"] = results_installed_capacity.sum(axis=0)

        # %% dispatch by technology and bus:
        #generators
        dispatch_per_generator_bus = network.generators_t.p.sum(axis=0) # sum over snapshots -> Series indexed by generator name
        dispatch_per_generator_bus = dispatch_per_generator_bus.reindex(network.generators.index).fillna(0) # align to network.generators index, convert to DataFrame, attach tech & bus
        dispatch_per_generator_bus = dispatch_per_generator_bus.to_frame(name='Annual dispatch')
        dispatch_per_generator_bus['Technology'] = network.generators.loc[dispatch_per_generator_bus.index, 'carrier']
        dispatch_per_generator_bus['Bus']  = network.generators.loc[dispatch_per_generator_bus.index, 'bus']
        
        #storage
        dispatch_per_storage_bus = network.storage_units_t.p.clip(lower=0).sum(axis=0) # PyPSA convention: storage_units_t.p > 0 => discharge to grid
        dispatch_per_storage_bus = dispatch_per_storage_bus.reindex(network.storage_units.index).fillna(0) # Align to storage_units index, convert to DataFrame, attach tech & bus
        dispatch_per_storage_bus = dispatch_per_storage_bus.to_frame(name='Annual dispatch')
        dispatch_per_storage_bus['Technology'] = network.storage_units.loc[dispatch_per_storage_bus.index, 'carrier']
        dispatch_per_storage_bus['Bus']  = network.storage_units.loc[dispatch_per_storage_bus.index, 'bus']
        
        #combine generators and storage
        dispatch_per_generator_storage_bus = pd.concat([dispatch_per_generator_bus, dispatch_per_storage_bus], ignore_index=False) #concatonate generators and storage
        dispatch_per_technology_bus = dispatch_per_generator_storage_bus.groupby(['Bus', 'Technology'])['Annual dispatch'].sum() # aggregate into Technology x Bus matrix
        results_dispatch = dispatch_per_technology_bus.unstack('Bus').fillna(0)
        results_dispatch['Total'] = results_dispatch.sum(axis=1)       # add totals
        results_dispatch.loc['Total'] = results_dispatch.sum(axis=0)  
        zones = [f"z{i}" for i in range(1, 15)] # enforce bus order z1..z14 ----
        results_dispatch = results_dispatch.reindex(columns=zones + ['Total'], fill_value=0)
        
        #available energy
        available_per_generator_bus = (network.generators.p_nom_opt * network.generators_t.p_max_pu).sum(axis=0)
        available_per_generator_bus = available_per_generator_bus.reindex(network.generators.index).fillna(0) # align to network.generators index, convert to DataFrame, attach tech & bus
        available_per_generator_bus = available_per_generator_bus.to_frame(name='Available energy')
        available_per_generator_bus['Technology'] = network.generators.loc[available_per_generator_bus.index, 'carrier']
        available_per_generator_bus['Bus']  = network.generators.loc[available_per_generator_bus.index, 'bus']
        
        available_per_generator_bus=available_per_generator_bus.pivot(index=available_per_generator_bus.columns[1],
                        columns=available_per_generator_bus.columns[2],
                        values=available_per_generator_bus.columns[0])
        
        available_per_generator_bus['Total'] = available_per_generator_bus.sum(axis=1)       # add totals
        available_per_generator_bus.loc['Total'] = available_per_generator_bus.sum(axis=0)  
        zones = [f"z{i}" for i in range(1, 15)] # enforce bus order z1..z14 ----
        available_per_generator_bus = available_per_generator_bus.reindex(columns=zones + ['Total'], fill_value=0)
        
        #curtailed energy ADD WAVE WHEN USING WAVE DATA
        techs = ["Solar PV", "Onshore Wind", "Offshore Wind", "Floating Offshore Wind","Wave","Hybrid Offshore Wind and Wave"]
        
        available_filtered = available_per_generator_bus[available_per_generator_bus.index.get_level_values("Technology").isin(techs)]
        dispatch_filtered = results_dispatch[results_dispatch.index.get_level_values("Technology").isin(techs)]
        
        available_filtered, dispatch_filtered = available_filtered.align(
            dispatch_filtered, fill_value=0
        )

        curtailed_energy = available_filtered - dispatch_filtered
        curtailed_energy = curtailed_energy.clip(lower=0)

        #TODO: add dispatch timeseries for generators and storage units to the results dictionary if needed
        
        # %% curtailment by technology and bus: 
        #available power
        available_power = network.generators_t.p_max_pu * network.generators.p_nom_opt

        #dispatched power
        dispatched_power=network.generators_t.p
        
        #curtailed power
        curtailed_power = available_power - dispatched_power
        
        # %% capacity factor / load factor
        results_load_factor = results_dispatch / (results_installed_capacity*snapshots)
        
        #### ESTIMATE INTERCONNECTOR IMPORT
        # identify interconnector generators (adjust filter to your naming)
        ic_gens = network.generators[network.generators.carrier == "Interconnector"].index
        
        # snapshot weightings (hours per snapshot)
        weights = network.snapshot_weightings.generators  # Series indexed by snapshots
        
        # time-series for those generators (MW)
        ic_p = network.generators_t.p[ic_gens]  # DataFrame: index=snapshots, cols=ic_gens
        
        # energy per snapshot -> multiply by hours, sum over time and gens -> MWh
        # gross imports = sum of positive injections (imports into GB)
        gross_imports_MWh = ic_p.clip(lower=0).mul(weights, axis=0).sum().sum()
        
        # gross exports = sum of negative injections (exports from GB), take absolute
        gross_exports_MWh = (-ic_p.clip(upper=0)).mul(weights, axis=0).sum().sum()
        
        # net imports = imports - exports (positive => net import)
        net_imports_MWh = gross_imports_MWh - gross_exports_MWh
        
        # convert to TWh
        gross_imports_TWh = gross_imports_MWh / 1e6
        gross_exports_TWh = gross_exports_MWh / 1e6
        net_imports_TWh = net_imports_MWh / 1e6
        
        #transmission
        trans_energy_south = network.links_t.p0.clip(lower=0).sum()
        trans_energy_north = network.links_t.p0.clip(upper=0).sum()
        trans_max=network.links_t.p0.abs().max()
        trans_p90=network.links_t.p0.abs().quantile(0.9)
        trans_p75=network.links_t.p0.abs().quantile(0.75)
        trans_matrix=pd.DataFrame([trans_energy_south,trans_energy_north,trans_max,trans_p90,trans_p75], index=['energy_south','energy_north','max','p90','p75'])

        # Load factor for battery storage only
        battery_storage = network.storage_units[network.storage_units.carrier == "Battery"]
        if not battery_storage.empty:
            battery_dispatch = network.storage_units_t.p[battery_storage.index]
            battery_installed = battery_storage.p_nom_opt
            battery_load_factor = battery_dispatch / (battery_installed * snapshots)
        else:
            battery_load_factor = pd.Series()

        # TODO: Add battery load factor per bus
        # For example, you could group the battery load factor by the bus they are connected to
        # battery_load_factor_per_bus = battery_load_factor.groupby(network.storage_units.loc[battery_storage.index].bus).mean()

        # %% combine results
        results.append({
            #"tidal_range_scenario_index": iteration_idx,
            #"tidal_range_scenario_label": scenario_label,
            "scenario": scenario_label,
            f"{scenario_label}_cap_cost": capital_cost,
            "system_cost": system_cost,
            "investment_cost": investment_cost,
            "dispatch_cost": dispatch_cost,
            "emissions": total_emissions,
            "installed capacity_per_generator_bus": results_installed_capacity,
            "dispatch_per_generator_bus": results_dispatch,
            "load_per_generator_bus": results_load_factor,
            "battery_load_factor": battery_load_factor,
            "transmitted energy": trans_matrix,
            "curtailment": curtailed_energy,
            "hourly_transmission": network.links_t.p0.copy(),
            "transmission_capacity": network.links.p_nom.copy(),
            "hourly_storage_discharge": network.storage_units_t.p_dispatch.copy(),
            "hourly_storage_soc": network.storage_units_t.state_of_charge.copy(),
            "status": "ok"
        })

        del network
        gc.collect()
        print(f"{scenario_label} done in {time.time()-t_start:.1f}s. Objective: {system_cost}")
        # Save time to a log file for each scenario
        with open(output_plots / f"hybrid_times_{run_label}.log", "a") as log_file:
            log_file.write(f"{scenario_label} done in {time.time()-t_start:.1f}s. Objective: {system_cost}\n") 
        
    # save results
    filename = output_plots / f"results_4_scenarios_{run_label}.pkl"
    with open(filename, "wb") as f:
        pickle.dump(results, f)

    # Save results to CSV for easier analysis
    results_df = pd.DataFrame(results)
    results_df.to_csv(output_plots / f"results_4_scenarios_{run_label}.csv", index=False)

# Else, load results from a previously saved file if RUN is False
else:
    print("RUN flag is set to False. Skipping the optimization runs.")
    with open(output_plots / f"results_4_scenarios_{run_label}.pkl", "rb") as f:
        results = pickle.load(f)
        results_df = pd.DataFrame(results)

# # Save results to Excel - first tab has the results summary (from "tidal_range_scenario_index" to "emissions"), and subsequent tabs have the detailed DataFrames for installed capacity, dispatch, load factor, transmitted energy, and curtailment.
with pd.ExcelWriter(output_plots / f"results_4_scenarios_{run_label}.xlsx") as writer:

    # Summary of numerical results
    summary_cols = [
        "scenario",
        "system_cost",
        "investment_cost",
        "dispatch_cost",
        "emissions"
    ]

    results_df[summary_cols].to_excel(writer, sheet_name="Summary", index=False)

    # Detailed results for each scenario
    for result in results:

        name = result["scenario"].replace("Floating Offshore Wind", "FOW")

        result["installed capacity_per_generator_bus"].to_excel(writer, sheet_name=f"{name}_Capacity")

        result["dispatch_per_generator_bus"].to_excel(writer, sheet_name=f"{name}_Dispatch")

        result["curtailment"].to_excel(writer, sheet_name=f"{name}_Curtailment")

        result["transmitted energy"].to_excel(writer, sheet_name=f"{name}_Transmission")

        result["load_per_generator_bus"].to_excel(writer, sheet_name=f"{name}_Load_Factor")

##########################################################################################################################################################################################################################################################################
## PLOTTING ##

df = results_df.copy()

# Compatibility with the current result schema used in this script.
scenario_col = "scenario" #"tidal_range_scenario_label" if "tidal_range_scenario_label" in df.columns else "tidal scenario"

if "installed capacity_per_generator_bus" in df.columns:
    df["hybrid_cap_GW"] = df["installed capacity_per_generator_bus"].apply(
        lambda x: x.loc["Hybrid Offshore Wind and Wave", "Total"] / 1000
        if isinstance(x, pd.DataFrame) and "Hybrid Offshore Wind and Wave" in x.index and "Total" in x.columns
        else 0.0
    )

    df["floating_wind_cap_GW"] = df["installed capacity_per_generator_bus"].apply(
        lambda x: x.loc["Floating Offshore Wind", "Total"] / 1000
        if isinstance(x, pd.DataFrame) and "Floating Offshore Wind" in x.index and "Total" in x.columns
        else 0.0
    )
    df["wave_cap_GW"] = df["installed capacity_per_generator_bus"].apply(
        lambda x: x.loc["Wave", "Total"] / 1000
        if isinstance(x, pd.DataFrame) and "Wave" in x.index and "Total" in x.columns
        else 0.0
    )

    # df["wind_cap_GW"] = df["installed capacity_per_generator_bus"].apply(
    #     lambda x: x.loc["Offshore Wind", "Total"] / 1000
    #     if isinstance(x, pd.DataFrame) and "Offshore Wind" in x.index and "Total" in x.columns
    #     else 0.0
    # )
#else:
#    df["tidal_range_cap_GW"] = df.get("tidal range capacity MW", 0) / 1000
#    df["wind_cap_GW"] = df.get("wind capacity MW", 0) / 1000

if "investment_cost" in df.columns:
    df["investment_cost_bn"] = df["investment_cost"] / 1e9
else:
    df["investment_cost_bn"] = df.get("investment_cost", 0) / 1e9

if "dispatch_cost" in df.columns:
    df["dispatch_cost_bn"] = df["dispatch_cost"] / 1e9
else:
    df["dispatch_cost_bn"] = 0.0

if "transmitted energy" in df.columns:
    df["z7_z8_energy_TWh"] = df["transmitted energy"].apply(
        lambda x: x.loc["energy_south", "z7-z8"] / 1e6
        if isinstance(x, pd.DataFrame) and "energy_south" in x.index and "z7-z8" in x.columns
        else 0.0
    )
    df["z8_z9_energy_TWh"] = df["transmitted energy"].apply(
        lambda x: x.loc["energy_south", "z8-z9"] / 1e6
        if isinstance(x, pd.DataFrame) and "energy_south" in x.index and "z8-z9" in x.columns
        else 0.0
    )
else:
    df["z7_z8_energy_TWh"] = 0.0
    df["z8_z9_energy_TWh"] = 0.0

if "curtailment" in df.columns:
    def _curtailment_to_twh(x):
        if x is None or (isinstance(x, float) and pd.isna(x)):
            return np.nan
        if isinstance(x, pd.DataFrame):
            # Use only the technology-by-zone values.  The curtailment table
            # also contains a Total row and column, which would count the
            # values again when calculating the value displayed above each bar.
            arr = x.drop(index="Total", columns="Total", errors="ignore").to_numpy(dtype=float)
        elif isinstance(x, pd.Series):
            arr = x.to_numpy(dtype=float)
        else:
            try:
                arr = np.asarray(x, dtype=float)
            except Exception:
                return np.nan
        return float(np.nansum(arr)) / 1e6

    df["curtailment_TWh"] = df["curtailment"].map(_curtailment_to_twh)
else:
    df["curtailment_TWh"] = 0.0


fossil_carriers = ['CCGT', 'OCGT', 'Gas engines', 'Diesel engines', 'Biomass', 'EfW', 'Hydroelectric', 'CHP']
if "dispatch_per_generator_bus" in df.columns:
    df["fossil_generation_TWh"] = df["dispatch_per_generator_bus"].apply(
        lambda x: x.loc[[carrier for carrier in fossil_carriers if carrier in x.index]].sum().sum()/1e6
        if isinstance(x, pd.DataFrame)
        else 0.0
    )
else:
    df["fossil_generation_TWh"] = 0.0

fossil_fuel_carriers = ['CCGT', 'OCGT', 'Gas engines', 'Diesel engines', 'CHP']
if "dispatch_per_generator_bus" in df.columns:
    df["fossil_fuel_generation_TWh"] = df["dispatch_per_generator_bus"].apply(
        lambda x: x.loc[[carrier for carrier in fossil_fuel_carriers if carrier in x.index], "Total"].sum()/1e6
        if isinstance(x, pd.DataFrame)
        else 0.0
    )
else:
    df["fossil_fuel_generation_TWh"] = 0.0

PLOT_AXIS_LABEL_SIZE = 16
PLOT_TICK_LABEL_SIZE = 14
PLOT_TITLE_SIZE = 16
plt.rcParams.update({
    'axes.labelsize': PLOT_AXIS_LABEL_SIZE,
    'xtick.labelsize': PLOT_TICK_LABEL_SIZE,
    'ytick.labelsize': PLOT_TICK_LABEL_SIZE,
    'axes.titlesize': PLOT_TITLE_SIZE,
})

# # INSTALLED CAPACITIES COMPARISON - BAR CHARTS
# plt.figure(figsize=(10, 10))

# # Floating offshore wind capacity subplot
# plt.subplot(2, 2, 1)
# scenarios = df[scenario_col]
# floating_wind_cap = df["floating_wind_cap_GW"]
# colors = plt.cm.tab10(np.arange(len(scenarios)) % 10)
# plt.bar(scenarios, floating_wind_cap, color=colors, edgecolor='black', linewidth=1.2)
# plt.ylabel('Capacity (GW)', fontsize=PLOT_AXIS_LABEL_SIZE)
# plt.title('(a) Floating offshore wind capacity', fontsize=PLOT_TITLE_SIZE, fontweight='bold')
# plt.ylim(bottom=0, top=max(floating_wind_cap) * 1.1)
# plt.xticks(rotation=30, ha='right', fontsize=PLOT_TICK_LABEL_SIZE)
# for i, (scenario, value) in enumerate(zip(scenarios, floating_wind_cap)):
#     plt.text(i, value + max(floating_wind_cap)*0.01, f'{value:.2f}', ha='center', va='bottom', fontsize=10)

# # Wave capacity subplot
# plt.subplot(2, 2, 2)
# wave_cap = df["wave_cap_GW"]
# plt.bar(scenarios, wave_cap, color=colors, edgecolor='black', linewidth=1.2)
# plt.ylabel('Capacity (GW)', fontsize=PLOT_AXIS_LABEL_SIZE)
# plt.title('(b) Wave capacity', fontsize=PLOT_TITLE_SIZE, fontweight='bold')
# plt.ylim(bottom=0, top=max(wave_cap) * 1.1)
# plt.xticks(rotation=30, ha='right', fontsize=PLOT_TICK_LABEL_SIZE)
# for i, (scenario, value) in enumerate(zip(scenarios, wave_cap)):
#     plt.text(i, value + max(wave_cap)*0.01, f'{value:.2f}', ha='center', va='bottom', fontsize=10)

# # Hybrid capacity subplot
# plt.subplot(2, 2, 3)
# hybrid_cap = df["hybrid_cap_GW"]
# plt.bar(scenarios, hybrid_cap, color=colors, edgecolor='black', linewidth=1.2)
# plt.ylabel('Capacity (GW)', fontsize=PLOT_AXIS_LABEL_SIZE)
# plt.title('(c) Hybrid offshore wind and wave capacity', fontsize=PLOT_TITLE_SIZE, fontweight='bold')
# plt.ylim(bottom=0, top=max(hybrid_cap) * 1.1)
# plt.xticks(rotation=30, ha='right', fontsize=PLOT_TICK_LABEL_SIZE)
# for i, (scenario, value) in enumerate(zip(scenarios, hybrid_cap)):
#     plt.text(i, value + max(hybrid_cap)*0.01, f'{value:.2f}', ha='center', va='bottom', fontsize=10)

# Fixed offshore wind capacity subplot
# plt.subplot(2, 2, 4)
# wind_cap = df["wind_cap_GW"]
# plt.bar(scenarios, wind_cap, color=colors, edgecolor='black', linewidth=1.2)
# plt.ylabel('Capacity (GW)', fontsize=PLOT_AXIS_LABEL_SIZE)
# plt.title('(d) Fixed offshore wind capacity', fontsize=PLOT_TITLE_SIZE, fontweight='bold')
# plt.ylim(bottom=0, top=max(wind_cap) * 1.1)
# plt.xticks(rotation=30, ha='right', fontsize=PLOT_TICK_LABEL_SIZE)
# for i, (scenario, value) in enumerate(zip(scenarios, wind_cap)):
#     plt.text(i, value + max(wind_cap)*0.01, f'{value:.2f}', ha='center', va='bottom', fontsize=10)

# plt.tight_layout()
# plt.savefig(output_plots / f"installed_capacities_4_scenarios_{celtic_zone}.svg", bbox_inches="tight")
# plt.show()

# STORAGE COMPARISON - INSTALLED POWER AND ANNUAL DISCHARGE
storage_technologies = ["Battery", "Air Storage", "Pumped Hydro", "DSF"]

def _storage_totals(table):
    if not isinstance(table, pd.DataFrame) or "Total" not in table.columns:
        return pd.Series(0.0, index=storage_technologies)
    return table["Total"].reindex(storage_technologies).fillna(0.0)

storage_results = []
for table in df["installed capacity_per_generator_bus"]:
    storage_results.append(_storage_totals(table) / 1000)

storage_capacity_gw = pd.DataFrame(storage_results,index=df.index)                      # extracts how much power storage can deliver at any given time in GW

storage_results_discharge = []
for table in df["dispatch_per_generator_bus"]:
    storage_results_discharge.append(_storage_totals(table) / 1e6)

storage_discharge_twh = pd.DataFrame(storage_results_discharge,index=df.index,)         #extracts how much energy storage delivered throughout the year in TWh

fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharex=True)
for ax, storage_values, ylabel, title in [
    (axes[0], storage_capacity_gw, "Installed storage power (GW)", "Installed storage power"),
    (axes[1], storage_discharge_twh, "Annual discharge (TWh)", "Annual storage discharge"),
]:
    bottom = np.zeros(len(df))
    for technology in storage_technologies:
        values = storage_values[technology].to_numpy(dtype=float)
        ax.bar(df[scenario_col], values, edgecolor='black', linewidth=1.0,bottom=bottom, label=technology)
        bottom += values
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontweight="bold")
    ax.set_ylim(bottom=0)
    ax.tick_params(axis="x", labelrotation=25)

for i, total in enumerate(bottom):
    ax.text(i, total + max(bottom) * 0.01, f"{total:.2f}", ha="center", va="bottom", fontsize=12)
ax.set_ylim(0, max(bottom) * 1.12)
axes[1].legend(title="Storage technology")
fig.tight_layout()
fig.savefig(output_plots / f"storage_effects_4_scenarios_{run_label}.svg", bbox_inches="tight")
plt.show()

########################################################################################################################################################################################################################################################################

# # SYSTEM COST - BAR CHART
# plt.figure(figsize=(6, 5))
# scenarios = df[scenario_col]
# system_costs = df["system_cost"]  # Already in £bn
# colors = plt.cm.tab10(np.arange(len(scenarios)) % 10)
# plt.bar(scenarios, system_costs, color=colors, edgecolor='black', linewidth=1.2)
# plt.ylabel('System cost (£bn)', fontsize=PLOT_AXIS_LABEL_SIZE)
# plt.xlabel('Scenario', fontsize=PLOT_AXIS_LABEL_SIZE)
# plt.title('Total system cost', fontsize=PLOT_TITLE_SIZE, fontweight='bold')
# plt.ylim(bottom=0, top=max(system_costs) * 1.1)
# for i, (scenario, value) in enumerate(zip(scenarios, system_costs)):
#     plt.text(i, value + max(system_costs)*0.01, f'{value:.2f}', ha='center', va='bottom', fontsize=10)
# plt.tight_layout()
# plt.savefig(output_plots / "system_cost_2_scenarios.svg", bbox_inches="tight")
# plt.show()

# COST BREAKDOWN - DISPATCH VS INVESTMENT (stacked)
plt.figure(figsize=(8, 5))
scenarios = df[scenario_col]
dispatch_cost_bn = df["dispatch_cost"]
investment_cost_bn = df["investment_cost"]
colors = plt.cm.tab10(np.arange(len(scenarios)) % 10)

plt.bar(scenarios, dispatch_cost_bn, edgecolor='black', linewidth=1.0, label='Dispatch cost')
plt.bar(scenarios, investment_cost_bn, bottom=dispatch_cost_bn, color='lightgray', edgecolor='black', linewidth=1.0, label='Investment cost')

plt.ylabel('Cost (£bn/year)', fontsize=PLOT_AXIS_LABEL_SIZE)
plt.xlabel('Scenario', fontsize=PLOT_AXIS_LABEL_SIZE)
plt.ylim(bottom=0, top=max(dispatch_cost_bn + investment_cost_bn) * 1.1)
# plt.title('System Cost Breakdown', fontsize=PLOT_TITLE_SIZE, fontweight='bold')
plt.ylim(bottom=0)
plt.xticks(rotation=30, ha='center', fontsize=PLOT_TICK_LABEL_SIZE)
plt.legend(loc='best')
for i, total in enumerate(dispatch_cost_bn + investment_cost_bn):
    plt.text(i, total + max(dispatch_cost_bn + investment_cost_bn) * 0.01, f'{total:.2f}', ha='center', va='bottom', fontsize=12)
plt.tight_layout()
plt.savefig(output_plots / f"system_cost_breakdown_4_scenarios_{run_label}.svg", bbox_inches="tight")
plt.show()

########################################################################################################################################################################################################################################################################

# # CURTAILMENT - BAR CHART
# plt.figure(figsize=(6, 5))
plot_df = df[[scenario_col, "curtailment_TWh"]].dropna(subset=["curtailment_TWh"]).copy()
scenarios = plot_df[scenario_col]
curtailment_totals = plot_df["curtailment_TWh"].tolist()
# colors = plt.cm.tab10(np.arange(len(scenarios)) % 10)
# plt.bar(scenarios, curtailment_totals, color=colors, edgecolor='black', linewidth=1.2)
# plt.ylabel('Total curtailment (TWh)', fontsize=PLOT_AXIS_LABEL_SIZE)
# plt.xlabel('Scenario', fontsize=PLOT_AXIS_LABEL_SIZE)
# plt.title('Total renewable energy curtailment', fontsize=PLOT_TITLE_SIZE, fontweight='bold')
# plt.ylim(bottom=0, top=max(curtailment_totals) * 1.1)
# plt.xticks(rotation=30, ha='right', fontsize=PLOT_TICK_LABEL_SIZE)
# for i, (scenario, value) in enumerate(zip(scenarios, curtailment_totals)):
#     plt.text(i, value + max(curtailment_totals)*0.01, f'{value:.2f}', ha='center', va='bottom', fontsize=12)
# plt.tight_layout()
# plt.savefig(output_plots / "curtailment_2_scenarios.svg", bbox_inches="tight")
# plt.show()

# CURTAILMENT BY TECHNOLOGY - STACKED BAR CHART
plt.figure(figsize=(8, 5))
techs = ["Solar PV", "Onshore Wind", "Offshore Wind", "Floating Offshore Wind", "Wave", "Hybrid Offshore Wind and Wave"]
curtailment_solar = df["curtailment"].apply(lambda x: x.loc["Solar PV","Total"]/1e6 if isinstance(x, pd.DataFrame) else 0.0)
curtailment_onshore_wind = df["curtailment"].apply(lambda x: x.loc["Onshore Wind","Total"]/1e6 if isinstance(x, pd.DataFrame) else 0.0)
curtailment_offshore_wind = df["curtailment"].apply(lambda x: x.loc["Offshore Wind","Total"]/1e6 if isinstance(x, pd.DataFrame) else 0.0)
curtailment_floating_wind = df["curtailment"].apply(lambda x: x.loc["Floating Offshore Wind", "Total"]/1e6 if isinstance(x, pd.DataFrame) and "Floating Offshore Wind" in x.index and "Total" in x.columns else 0.0)
curtailment_wave = df["curtailment"].apply(lambda x: x.loc["Wave", "Total"]/1e6 if isinstance(x, pd.DataFrame) and "Wave" in x.index and "Total" in x.columns else 0.0)
curtailment_hybrid = df["curtailment"].apply(lambda x: x.loc["Hybrid Offshore Wind and Wave", "Total"]/1e6 if isinstance(x, pd.DataFrame) and "Hybrid Offshore Wind and Wave" in x.index and "Total" in x.columns else 0.0)
colors = plt.cm.tab10(np.arange(len(techs)) % 10)
plt.bar(scenarios, curtailment_solar, color=colors[0], edgecolor='black', linewidth=1.2, label='Solar PV')
plt.bar(scenarios, curtailment_onshore_wind, bottom=curtailment_solar, color=colors[1], edgecolor='black', linewidth=1.2, label='Onshore Wind')
plt.bar(scenarios, curtailment_offshore_wind, bottom=curtailment_solar + curtailment_onshore_wind, color=colors[2], edgecolor='black', linewidth=1.2, label='Offshore Wind')
plt.bar(scenarios, curtailment_floating_wind, bottom=curtailment_solar + curtailment_onshore_wind + curtailment_offshore_wind, color=colors[3], edgecolor='black', linewidth=1.2, label='Floating Offshore Wind')
plt.bar(scenarios, curtailment_wave, bottom=curtailment_solar + curtailment_onshore_wind + curtailment_offshore_wind + curtailment_floating_wind, color=colors[4], edgecolor='black', linewidth=1.2, label='Wave')
plt.bar(scenarios, curtailment_hybrid, bottom=curtailment_solar + curtailment_onshore_wind + curtailment_offshore_wind + curtailment_floating_wind + curtailment_wave, color=colors[5], edgecolor='black', linewidth=1.2, label='Hybrid Offshore Wind and Wave')
plt.legend(techs, title='Technology', fontsize=12, title_fontsize=12)
plt.ylabel('Curtailment by technology (TWh)', fontsize=PLOT_AXIS_LABEL_SIZE)
plt.xlabel('Scenario', fontsize=PLOT_AXIS_LABEL_SIZE)
plt.title('Curtailment by technology', fontsize=PLOT_TITLE_SIZE, fontweight='bold')
plt.ylim(bottom=0, top=max(curtailment_totals) * 1.1)
# Text is now two times too high, so we need to adjust the position of the text labels to be above the top of the stacked bars.
for i, (scenario, value) in enumerate(zip(scenarios, curtailment_totals)):
    plt.text(i, value + max(curtailment_totals)*0.01, f'{value:.2f}', ha='center', va='bottom', fontsize=12)
plt.tight_layout()
plt.savefig(output_plots / f"curtailment_by_tech_{run_label}.svg", bbox_inches="tight")
plt.show()

# TRANSMITTED ENERGY AROUND THE ADDITIONAL RENEWABLE RESOURCE ZONES
resource_zone_links = {
    "z1": [("z1 -> z2", "z1-z2", 1), ("z2 -> z1", "z1-z2", -1)],
    "z6": [
        ("z6 -> z7", "z6-z7", 1),
        ("z7 -> z6", "z6-z7", -1),
        ("z6 -> z9", "z6-z9", 1),
        ("z9 -> z6", "z6-z9", -1),
    ],
}
transmission_directions = resource_zone_links[celtic_zone] + [
    ("z14 -> z13", "z13-z14", -1),
    ("z13 -> z14", "z13-z14", 1),
]
transmission_records = []
for _, result in df.iterrows():
    hourly_transmission = result["hourly_transmission"]
    if not isinstance(hourly_transmission, pd.DataFrame):
        raise ValueError(
            f"Hourly transmission results are missing for scenario '{result[scenario_col]}'. "
            "Rerun the model to save hourly_transmission."
        )

    for direction, link, flow_sign in transmission_directions:
        if link not in hourly_transmission.columns:
            raise ValueError(f"Transmission results do not contain link '{link}'.")
        flow_from_zone = hourly_transmission[link] * flow_sign
        transmission_records.append({
            scenario_col: result[scenario_col],
            "direction": direction,
            "energy_TWh": flow_from_zone.clip(lower=0).sum() / 1e6,
        })

transmission_by_direction = pd.DataFrame(transmission_records)
direction_labels = [direction for direction, _, _ in transmission_directions]
x = np.arange(len(direction_labels))
bar_width = 0.8 / len(df)
fig, ax = plt.subplots(figsize=(12, 6))
for scenario_index, scenario_label in enumerate(df[scenario_col]):
    scenario_flows = transmission_by_direction[
        transmission_by_direction[scenario_col] == scenario_label
    ].set_index("direction")["energy_TWh"]
    offset = (scenario_index - (len(df) - 1) / 2) * bar_width
    ax.bar(
        x + offset,
        scenario_flows.reindex(direction_labels).to_numpy(),
        width=bar_width,
        label=scenario_label,
    )
ax.set_xticks(x)
ax.set_xticklabels(direction_labels, rotation=25, ha="right")
ax.set_ylabel("Annual transmitted energy (TWh)")
ax.set_xlabel("Direction across each zone boundary")
ax.set_title(f"Annual energy flow near {celtic_zone} and z14")
ax.legend(title="Scenario")
ax.set_ylim(bottom=0)
fig.tight_layout()
fig.savefig(output_plots / f"transmitted_energy_{run_label}_z14.svg", bbox_inches="tight")
plt.show()

# TOTAL CURTAILMENT IN RESOURCE AND ADJACENT ZONES
resource_zone_curtailment_zones = {
    "z1": ["z1", "z2", "z13", "z14"],
    "z6": ["z6", "z7", "z9", "z13", "z14"],
}
curtailment_zones = resource_zone_curtailment_zones[celtic_zone]
curtailment_by_zone = []
for _, result in df.iterrows():
    curtailment_table = result["curtailment"]
    if not isinstance(curtailment_table, pd.DataFrame):
        raise ValueError(
            f"Curtailment results are missing for scenario '{result[scenario_col]}'."
        )
    zone_totals = (
        curtailment_table.drop(index="Total", errors="ignore")
        .reindex(columns=curtailment_zones, fill_value=0)
        .sum(axis=0)
        / 1e6
    )
    curtailment_by_zone.append(zone_totals)

curtailment_by_zone = pd.DataFrame(
    curtailment_by_zone,
    index=df.index,
    columns=curtailment_zones,
)
x = np.arange(len(curtailment_zones))
bar_width = 0.8 / len(df)
fig, ax = plt.subplots(figsize=(11, 6))
for scenario_index, scenario_label in enumerate(df[scenario_col]):
    offset = (scenario_index - (len(df) - 1) / 2) * bar_width
    ax.bar(
        x + offset,
        curtailment_by_zone.iloc[scenario_index].to_numpy(),
        width=bar_width,
        label=scenario_label,
    )
ax.set_xticks(x)
ax.set_xticklabels(curtailment_zones)
ax.set_ylabel("Annual curtailed renewable energy (TWh)")
ax.set_xlabel("Zone")
ax.set_title(f"Curtailment in {celtic_zone}, z14, and their directly connected zones")
ax.legend(title="Scenario")
ax.set_ylim(bottom=0)
fig.tight_layout()
fig.savefig(output_plots / f"curtailment_by_zone_{run_label}_z14.svg", bbox_inches="tight")
plt.show()

########################################################################################################################################################################################################################################################################

# FOSSIL FUEL GENERATION - BAR CHART
# plt.figure(figsize=(6, 5))
scenarios = df[scenario_col]
fossil_fuel_generation = df["fossil_fuel_generation_TWh"].tolist()
# colors = plt.cm.tab10(np.arange(len(scenarios)) % 10)
# plt.bar(scenarios, fossil_fuel_generation, color=colors, edgecolor='black', linewidth=1.2)
# plt.ylabel('Fossil fuel generation (TWh)', fontsize=PLOT_AXIS_LABEL_SIZE)
# plt.xlabel('Scenario', fontsize=PLOT_AXIS_LABEL_SIZE)
# plt.title('Total fossil fuel generation', fontsize=PLOT_TITLE_SIZE, fontweight='bold')
# plt.ylim(bottom=0, top=max(fossil_fuel_generation) * 1.1)
# for i, (scenario, value) in enumerate(zip(scenarios, fossil_fuel_generation)):
#     plt.text(i, value + max(fossil_fuel_generation)*0.01, f'{value:.1f}', ha='center', va='bottom', fontsize=12)
# plt.tight_layout()
# plt.savefig(output_plots / "fossil_fuel_generation_4_scenarios.svg", bbox_inches="tight")
# plt.show()

# FOSSIL FUEL GENERATION BY TYPE - STACKED BAR CHART
plt.figure(figsize=(8, 5))
fossil_fuel_types = ['CCGT', 'OCGT', 'Gas engines', 'Diesel engines', 'CHP']
gen_ccgt = df["dispatch_per_generator_bus"].apply(lambda x: x.loc["CCGT","Total"]/1e6 if isinstance(x, pd.DataFrame) and "CCGT" in x.index and "Total" in x.columns else 0.0)
gen_ocgt = df["dispatch_per_generator_bus"].apply(lambda x: x.loc["OCGT","Total"]/1e6 if isinstance(x, pd.DataFrame) and "OCGT" in x.index and "Total" in x.columns else 0.0)
gen_gas_engines = df["dispatch_per_generator_bus"].apply(lambda x: x.loc["Gas engines","Total"]/1e6 if isinstance(x, pd.DataFrame) and "Gas engines" in x.index and "Total" in x.columns else 0.0)
gen_diesel_engines = df["dispatch_per_generator_bus"].apply(lambda x: x.loc["Diesel engines","Total"]/1e6 if isinstance(x, pd.DataFrame) and "Diesel engines" in x.index and "Total" in x.columns else 0.0)
gen_chp = df["dispatch_per_generator_bus"].apply(lambda x: x.loc["CHP","Total"]/1e6 if isinstance(x, pd.DataFrame) and "CHP" in x.index and "Total" in x.columns else 0.0)
colors = plt.cm.tab10(np.arange(len(fossil_fuel_types)) % 10)
plt.bar(scenarios, gen_ccgt, color=colors[0], edgecolor='black', linewidth=1.2, label='CCGT')
plt.bar(scenarios, gen_ocgt, bottom=gen_ccgt, color=colors[1], edgecolor='black', linewidth=1.2, label='OCGT')
plt.bar(scenarios, gen_gas_engines, bottom=gen_ccgt + gen_ocgt, color=colors[2], edgecolor='black', linewidth=1.2, label='Gas Engines')
plt.bar(scenarios, gen_diesel_engines, bottom=gen_ccgt + gen_ocgt + gen_gas_engines, color=colors[3], edgecolor='black', linewidth=1.2, label='Diesel Engines')
plt.bar(scenarios, gen_chp, bottom=gen_ccgt + gen_ocgt + gen_gas_engines + gen_diesel_engines, color=colors[4], edgecolor='black', linewidth=1.2, label='CHP')
plt.legend(fossil_fuel_types, title='Generator', fontsize=12, title_fontsize=12)
plt.ylabel('Fossil fuel generation (TWh)', fontsize=PLOT_AXIS_LABEL_SIZE)
plt.xlabel('Scenario', fontsize=PLOT_AXIS_LABEL_SIZE)
plt.title('Fossil fuel generation by type', fontsize=PLOT_TITLE_SIZE, fontweight='bold')
plt.ylim(bottom=0, top=max(fossil_fuel_generation) * 1.1)
for i, (scenario, value) in enumerate(zip(scenarios, fossil_fuel_generation)):
    plt.text(i, value + max(fossil_fuel_generation)*0.01, f'{value:.3f}', ha='center', va='bottom', fontsize=12)
plt.tight_layout()
plt.savefig(output_plots / f"fossil_fuel_generation_by_type{run_label}.svg", bbox_inches="tight")
plt.show()

##net annual energy transfer
resource_transmission_links = {
    "z1": ["z1-z2"],
    "z6": ["z6-z7", "z6-z9"],
}
selected_links = resource_transmission_links[celtic_zone] + ["z13-z14"]

net_transmission = pd.DataFrame(
    [
        (table.loc["energy_south", selected_links]
         + table.loc["energy_north", selected_links]) / 1e6
        for table in df["transmitted energy"]
    ],
    index=df[scenario_col]
)

print(net_transmission)

net_transmission.T.plot(
    kind="bar",
    figsize=(10, 5),
    edgecolor="black",
    linewidth=1.2
)

plt.axhline(0, color="black", linewidth=0.8)
plt.ylabel("Net annual energy transfer (TWh)")
plt.xlabel("Transmission link")
plt.xticks(rotation=0)
plt.legend(title="Scenario")
plt.tight_layout()

plt.savefig(
    output_plots / f"net_transmission_{run_label}.svg",
    bbox_inches="tight"
)
plt.show()

# TRANSMISSION UTILISATION

congestion_results = {}

for result in results:
    flows = result["hourly_transmission"]
    capacities = result["transmission_capacity"]
    missing_links = [
        link for link in selected_links
        if link not in flows.columns or link not in capacities.index
    ]
    if missing_links:
        raise ValueError(
            f"Transmission results for '{result['scenario']}' are missing "
            f"selected link(s): {', '.join(missing_links)}."
        )

    selected_capacities = capacities.reindex(selected_links)
    if selected_capacities.isna().any() or (selected_capacities <= 0).any():
        raise ValueError(
            f"Transmission capacities for '{result['scenario']}' must be positive "
            "for every selected link."
        )
    utilisation = flows[selected_links].abs().div(selected_capacities)

    # Percentage of hours at or above 95% capacity
    congestion_results[result["scenario"]] = (
        utilisation >= 0.95
    ).mean() * 100

congestion_df = pd.DataFrame(congestion_results).reindex(selected_links)

print(congestion_df)

fig, ax = plt.subplots(figsize=(14, 6))
congestion_df.plot(
    kind="bar",
    ax=ax,
    edgecolor="black",
)
unconstrained_links = [
    link for link in selected_links
    if results[0]["transmission_capacity"][link] >= 1e9
]
if unconstrained_links:
    ax.set_title(
        "Modelled unconstrained link(s): " + ", ".join(unconstrained_links)
    )
ax.set_ylabel("Hours at or above 95% capacity (%)")
ax.set_xlabel("Transmission link")
ax.tick_params(axis="x", rotation=45)
fig.tight_layout()
fig.savefig(
    output_plots / f"transmission_utilization_{run_label}.svg",
    bbox_inches="tight",
)
plt.show()
plt.close(fig)

# CHANGE IN TRANSMISSION UTILISATION: HYBRID VERSUS FLOATING OFFSHORE WIND

comparison_scenarios = ["Hybrid", "Floating Offshore Wind"]
missing_scenarios = [
    scenario for scenario in comparison_scenarios
    if scenario not in congestion_df.columns
]
if missing_scenarios:
    raise ValueError(
        "Cannot compare transmission utilization; results are missing "
        f"scenario(s): {', '.join(missing_scenarios)}."
    )

difference = congestion_df["Hybrid"] - congestion_df["Floating Offshore Wind"]
fig, ax = plt.subplots(figsize=(12, 5))
difference.plot(
    kind="bar",
    ax=ax,
    color=np.where(difference > 0, "red", "steelblue"),
)
ax.axhline(0, color="black")
ax.set_ylabel("Change in near-capacity hours (percentage points)")
ax.set_xlabel("Transmission link")
ax.tick_params(axis="x", rotation=45)
ax.set_title("Change in transmission utilization: Hybrid - Floating Offshore Wind")
fig.tight_layout()
fig.savefig(
    output_plots / f"transmission_utilization_change_hybrid_vs_fow_{run_label}.svg",
    bbox_inches="tight",
)
plt.show()
plt.close(fig)

# TRANSMISSION DURATION CURVE

for link in selected_links:
    fig, ax = plt.subplots(figsize=(9, 6))
    link_capacity = None

    for result in results:
        flows = result["hourly_transmission"]
        capacities = result["transmission_capacity"]
        if link not in flows.columns or link not in capacities.index:
            raise ValueError(
                f"Transmission results for '{result['scenario']}' are missing "
                f"selected link '{link}'."
            )

        flow = flows[link].abs().dropna().sort_values(ascending=False)
        hours = np.linspace(0, 100, len(flow))
        ax.plot(
            hours,
            flow.to_numpy() / 1000,
            label=result["scenario"],
        )
        link_capacity = capacities[link]

    if link_capacity < 1e9:
        ax.axhline(
            link_capacity / 1000,
            color="black",
            linestyle="--",
            label="Maximum capacity",
        )
    else:
        ax.set_title(f"Transmission duration curve: {link} (modelled unconstrained)")

    ax.set_xlabel("Percentage of annual hours (%)")
    ax.set_ylabel("Transmission flow (GW)")
    if link_capacity < 1e9:
        ax.set_title(f"Transmission duration curve: {link}")
    ax.legend()
    fig.tight_layout()
    fig.savefig(
        output_plots / f"transmission_duration_{link}_{run_label}.svg",
        bbox_inches="tight",
    )
    plt.show()
    plt.close(fig)
# ########################################################################################################################################################################################################################################################################