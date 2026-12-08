# globals().clear()

import pypsa, numpy as np, pandas as pd, matplotlib.pyplot as plt
import numpy as np
from openpyxl import load_workbook
from datetime import datetime
import pickle
import warnings

results = []

# %% user inputs
year = 2050

# %% load data
# %% load generation timeseries data from csv
solar_generation=pd.read_csv("solar_cfs.csv",encoding="latin1")
wind_generation=pd.read_csv("wind_cfs.csv",encoding="latin1")
tidal_generation=pd.read_csv("tidal_cfs.csv",encoding="latin1")

# %% Costs (capex+infrastructure from desnz)

                      #£/kW, 2024                                £ to $       index correction to 2025              $/MW
solar_capex_desnz  =  np.array([310+94, 430+117, 460+135])       * 1.34       *1.034                                *1000   #desnz
wind_capex_desnz   =  np.array([940+250, 1180+313, 1700+415])    * 1.34       *1.034                                *1000   #desnz
tidal_capex_desnz  =  np.array([1330, 1530, 1640])               * 1.34       *1.034                                *1000   #desnz
battery_capex_nrel =  np.array([305, 500, 860])                               *1.034                                *1000   #nrel
oil_marginal_cost  =  310                                        *1.34                *1.24                         *0.9    #Alderney paper, with *0.9 correction based on NESO 2050 'oil fuel price commercial' projection

#hurdle rates
r_solar=np.array([0.065,0.076,0.089])
r_wind=np.array([0.065,0.076,0.089])
r_tidal=np.array([0.096,0.101,0.133])
r_battery=np.array([0.065,0.076,0.089])
                 
n_solar=38
om_fixed_solar=5100 * 1.34 *1.034 
solar_capex = (solar_capex_desnz * (r_solar / (1 - ((1+r_solar)**-n_solar))) ) + om_fixed_solar

n_wind=35
om_fixed_wind= 14800 * 1.34 *1.034 
wind_capex = (wind_capex_desnz * (r_wind / (1 - ((1+r_wind)**-n_wind))) ) + om_fixed_wind

n_tidal=25
om_fixed_tidal=  43900 * 1.34 *1.034 
tidal_capex = (tidal_capex_desnz * (r_tidal / (1 - ((1+r_tidal)**-n_tidal))) ) + om_fixed_tidal

n_battery=15
battery_capex = (battery_capex_nrel * (r_battery / (1 - ((1+r_battery)**-n_battery))) )
om_fixed_battery = battery_capex * 0.04
battery_capex = battery_capex + om_fixed_battery        #this used to include fixed o&m annual cost = 4% of capex (based on nrel_2025.pdf)

emissions_target=np.linspace(0.2, 0.0, 21)


# =============================================================================
# %% energy system modelling
# =============================================================================
count = 0
for i in range(len(solar_generation.columns)):            #loop through all locations
#for i in [1, 14]:      # loop through sites 1 and 14 only
#for i in [1]:                                            #site 1 only
    
    #for j in range(len(solar_capex)):                   #loop through solar capex range
    for j in [1]:                                        #just use mid cost
        
        #for k in range(len(wind_capex)):                #loop through wind capex range
        for k in [1]:                                   #just use mid cost
            
            #for m in range(len(tidal_capex)):           #loop through tidal capex range
            for m in [1]:                               #just use mid cost
                
                #for n in range(len(battery_capex)):     #loop through battery capex range
                for n in [1]:                             #just use mid cost
                    
                    for q in range(len(emissions_target)):  #loop through co2 emissions target range
                    #for q in [3]:
                    #for q in [1]:
                        
                        count = count + 1
                        print(count)
                
                        # %% network
                        network = pypsa.Network()
                        
                        # %% snapshots labelled by [0,1,2,3..8759]
                        network.set_snapshots(range(8760))
                        
                        # %% create network buses
                        network.add("Bus","z1") #electricity generation
                        #network.add("Bus","z2") #hydrogen production, storage, electricity production
                        
                        # %% load - constant load = 7.3 GWh/year
                        
                        #flat demand
                        demand = pd.DataFrame({'value': [0.83] * 8760})
                        demand.index = network.snapshots
                        network.add("Load","load_z1", bus="z1", p_set=demand.squeeze())
                        
                        #alternative sine  demand
                        # demand = pd.read_excel(
                        #     "hourly_demand_profile_sine.xlsx",
                        #     usecols="B",
                        #     header=None,
                        #     skiprows=1,   # start on row 2
                        # ).iloc[:, 0]
                        
                        # demand.index = network.snapshots
                        # network.add("Load", "load_z1", bus="z1", p_set=demand)
                        
                        # %% add carriers
                        network.add("Carrier", "oil_generators", co2_emissions=0.65)    #emissions, in tonnes/MWh       
                        network.add("Carrier", "solar", co2_emissions=0)    
                        network.add("Carrier", "wind", co2_emissions=0)
                        network.add("Carrier", "tidal", co2_emissions=0)    
                        network.add("Carrier", "battery", co2_emissions=0)        
                        #network.add("Carrier", "electrolyser", co2_emissions=0)
                        #network.add("Carrier", "hydrogen_storage_tank", co2_emissions=0)
                        #network.add("Carrier", "hydrogen_turbine", co2_emissions=0)
                        
                        # %% add generators/storage
                        network.add("Generator","oil_generators", bus = "z1", carrier="oil_generators", 
                                    p_nom=8.4, marginal_cost = 355)
                        
                        # renewable generation
                        network.add("Generator","solar", bus = "z1", p_nom_extendable=True, carrier="solar",
                                    p_max_pu=np.array(solar_generation.iloc[:,i]), 
                                    marginal_cost = 0, capital_cost=solar_capex[j])
                        
                        network.add("Generator","wind", bus = "z1", p_nom_extendable=True, carrier="wind", 
                                    p_max_pu=np.array(wind_generation.iloc[:,i]), 
                                    marginal_cost = 0, capital_cost=wind_capex[j])
                        
                        network.add("Generator","tidal", bus = "z1", p_nom_extendable=True, carrier="tidal",
                                    p_max_pu=np.array(tidal_generation.iloc[:,0]), 
                                    marginal_cost = 0, capital_cost=tidal_capex[k])
                        
                        # battery storage
                        network.add("StorageUnit","battery",bus = "z1", p_nom_extendable=True, carrier="battery",
                                    max_hours=2,efficiency_store=0.9,efficiency_dispatch=0.9,state_of_charge_initial=0,
                                    marginal_cost=0, capital_cost=battery_capex[j])
                        
                        # # hydrogen
                        # network.add("Link", "electrolyser", bus0="z1", bus1="z2", p_nom_extendable=True, carrier="electrolyser",
                        #             comittable=True,
                        #             p_min_pu=0.8,             # minimum load factor when on
                        #             efficiency = 0.75, capital_cost=hydrogen_electrolyser_capex[j])
                        
                        # network.add("Store", "hydrogen_storage_tank", bus="z2", e_nom_extendable=True, carrier="hydrogen_storage_tank",  
                        #             capital_cost=hydrogen_storage_capex[j],
                        #             standing_loss=0.001)
                        
                        # network.add("Link", "hydrogen_turbine", bus0="z2", bus1="z1", p_nom_extendable=True, carrier="hydrogen_turbine",                
                        #             efficiency = 0.55, capital_cost=hydrogen_turbine_capex[j])
                        
                        # add global constraint on emissions
                        network.add("GlobalConstraint", "co2_limit", type="primary_energy", carrier_attribute="co2_emissions", sense="<=", constant=4745*emissions_target[q]) 
                        
                        # %% solve
                        network.optimize(solver_name="gurobi") 
                    
                        # =============================================================================
                        # %% POST PROCESSING
                        # =============================================================================
                        
                        # %% system cost
                        system_cost = getattr(network, "objective", None)
                        
                        # %% emissions
                        p = network.generators_t.p                                                              # generator dispatch (MW)
                        carrier_emissions = network.generators.carrier.map(network.carriers.co2_emissions)
                        total_emissions = (p.mul(carrier_emissions, axis=1)).sum().sum()                        # total emissions (units depend on how you defined co2_emissions)
                        
                        # %% installed capacities
                        installed_capacities = pd.concat([
                            network.generators.get("p_nom_opt", network.generators.p_nom),              #renewable generation
                            network.storage_units.get("p_nom_opt", network.storage_units.p_nom),        #battery storage
                            network.links.get("p_nom_opt",network.links.p_nom),                         #electrolyser/hydrogen turbine
                            network.stores.get("p_nom_opt", network.stores.e_nom),                      #hydrogen storage tank
                        ])
                        
                        # %% disptach by generator/storage unit
                        generator_dispatch = pd.concat([network.generators_t.p], axis=1).sum()
                        battery_storage_dispatch = network.storage_units_t.p.clip(lower=0).sum()
                        
                        # electricity_to_h2 = -network.links_t.p0["electrolyser"].sum()
                        
                        # h2_production = network.links_t.p1["electrolyser"].sum()
                        
                        # tank_size = network.stores.at["hydrogen_storage_tank", "e_nom_opt"]   
                        
                        # h2_use = network.links_t.p1["hydrogen_turbine"].sum()
                        
                        # electricity_from_h2 = network.links_t.p0["hydrogen_turbine"].sum()
                        
                        # %% load factors
                        generator_load_factor = generator_dispatch / (installed_capacities*8760)
                        storage_load_factor = battery_storage_dispatch / (installed_capacities*8760)
                        
                        # %% timeseries data
                        #available power
                        available_power = network.generators_t.p_max_pu * network.generators.p_nom_opt
                        
                        #dispatched power
                        dispatched_power=network.generators_t.p
                
                        gen_dispatch_solar = network.generators_t.p["solar"]
                        gen_dispatch_wind = network.generators_t.p[["wind"]]
                        gen_dispatch_tidal = network.generators_t.p[["tidal"]]
                        
                        battery_p = network.storage_units_t.p["battery"]
                        battery_charge = network.storage_units_t.p_store["battery"]
                        battery_discharge = network.storage_units_t.p_dispatch["battery"]
                        battery_soc = network.storage_units_t.state_of_charge["battery"]
                        
                        #storage levels
                        battery_storage_level=network.storage_units_t.state_of_charge["battery"]
                        
                        #curtailed power
                        curtailed_power = available_power - dispatched_power
                        
                        #load factors
                        load_factors_generators = dispatched_power.mean() / network.generators.p_nom_opt
                        load_factor_battery = battery_discharge.mean() / network.storage_units.at["battery", "p_nom_opt"]
                        
                        # %% checks 
                        
                        useful_renewable_power =(dispatched_power).sum(axis=1) # either to demand or battery
                        total_load = network.loads_t.p.sum(axis=1)
                        
                        #check_net_balance = useful_renewable_power - battery_charge + battery_discharge - electrolyser_p0 + abs(turbine_p1) - total_load
                        
                        check_net_balance = useful_renewable_power - battery_charge + battery_discharge - total_load
                        
                        tol = 1e-13
                        if (check_net_balance.abs() > tol).any():
                            max_dev = check_net_balance.abs().max()
                            warnings.warn(f"Energy balance violated! Max deviation = {max_dev:.2e}")
                        
                        
                        # check_generators = (available_power - dispatched_power - curtailed_power).sum()    # should equal 0
                        # check_storage = battery_charge.sum() - battery_discharge.sum()
                        
                        # check_net_supply_demand = (gen_dispatch_solar + gen_dispatch_wind + gen_dispatch_tidal + battery_discharge + turbine_p1) - network.loads_t.p
                        
                        # # make sure these are Series, not 1-column DataFrames
                        # gen_dispatch = (
                        #     gen_dispatch_solar.squeeze()
                        #     + gen_dispatch_wind.squeeze()
                        #     + gen_dispatch_tidal.squeeze()
                        #     + battery_discharge.squeeze()
                        #     + turbine_p1.squeeze()   # or +/− depending on your sign convention
                        #     -battery_charge.squeeze()
                        #     -electrolyser_p0.squeeze()
                        # )
                        
                        # total_load = network.loads_t.p.sum(axis=1)
                        # net_balance = gen_dispatch - total_load
                
                        # # total load as one Series
                        # total_load = network.loads_t.p.sum(axis=1)
                        
                        # check_net_balance = gen_dispatch - total_load
                        
            
                        
                        # %% store results
                        results.append({
                            "scenario": [i,j,k,m,n,q],
                            "installed capacities": installed_capacities,
                            "generator_dispatch": generator_dispatch,
                            "storage_dispatch": battery_storage_dispatch,
                            # "electricity_to_h2": electricity_to_h2,
                            # "h2_production": h2_production,
                            # "tank_size": tank_size,
                            # "electricity_from_h2": electricity_from_h2,
                            "generator_load_factor": generator_load_factor,
                            "storage_load_factor": storage_load_factor,
                            "system_cost": system_cost,
                            "emissions": total_emissions,
                            "solar timeseries": gen_dispatch_solar,
                            "wind timeseries": gen_dispatch_wind,
                            "tidal timeseries": gen_dispatch_tidal,
                            "battery charge": battery_charge,
                            "battery discharge": battery_discharge,
                            # "hydrogen turbine_p0": turbine_p0,
                            # "hydrogen turbine_p1": turbine_p1,
                            "available power": available_power,
                            "dispatched power": dispatched_power,
                            "curtailed power": curtailed_power,
                        })  
            
timestamp = datetime.now().strftime("%Y_%m_%d_%H_%M")
filename = f"results_global_with_tidal_co2_emissions_range_{timestamp}.pkl"
with open(filename, "wb") as f:
    pickle.dump(results, f)

# =============================================================================
# %% PLOTTING
# =============================================================================
    
# network.links_t.p1["hydrogen_turbine"].plot(figsize=(12,4))

# network.links_t.p0["electrolyser"].plot(figsize=(12,4))

#     "scenario": i,
#     # "solar_capex": capex_data["solar_capex"][low_mid_high],
#     # "wind_capex": capex_data["wind_capex"][low_mid_high],
#     # "tidal_capex": capex_data["tidal_capex"][low_mid_high],
#     # "battery_capex": capex_data["battery_capex"][low_mid_high],
#     # "hydrogen_capex": capex_data["hydrogen_capex"][low_mid_high],
#     # convert to plain dict or DataFrame
#     "installed_capacities": installed_capacities.to_dict() if hasattr(installed_capacities, "to_dict") else installed_capacities,
#     "generator_dispatch": generator_dispatch.to_dict() if hasattr(generator_dispatch, "to_dict") else generator_dispatch,
#     "storage_dispatch": storage_dispatch.to_dict() if hasattr(storage_dispatch, "to_dict") else storage_dispatch,
#     "generator_curtailment": generator_curtailment.to_dict() if hasattr(generator_curtailment, "to_dict") else generator_curtailment,
#     "generator_load_factor": generator_load_factor.to_dict() if hasattr(generator_load_factor, "to_dict") else generator_load_factor,
#     "storage_load_factor": storage_load_factor.to_dict() if hasattr(storage_load_factor, "to_dict") else storage_load_factor,
#     "system_cost": system_cost,
#     "emissions": total_emissions
# })
    

#     # del network
    
# # # results_df = pd.DataFrame(results)

# # with open("results_global.pkl", "wb") as f:
# #     pickle.dump(results, f)


















# # %% plotting
# df = pd.DataFrame(results)

# # #generation capex vs. tidal installed capacity ###########################################################################################
# #plots:
# plt.subplot(2, 3, 1)  # 3 rows, 1 column, 1st plot
# for i in range(len(results)):
#     plt.plot(results[i]["solar_capex"],results[i]["installed capacities"]["tidal"],marker="o",label=f"Index {i}")
# plt.xlabel("Solar capex")
# plt.ylabel("Tidal capacity (MW)")
# plt.grid(True)

# plt.subplot(2, 3, 2)  # 3 rows, 1 column, 1st plot
# for i in range(len(results)):
#     plt.plot(
#         results[i]["wind_capex"],results[i]["installed capacities"]["tidal"],marker="o",label=f"Index {i}")
# plt.xlabel("Wind capex")
# plt.ylabel("Tidal capacity (MW)")
# plt.grid(True)

# plt.subplot(2, 3, 3)  # 3 rows, 1 column, 1st plot
# for i in range(len(results)):
#     plt.plot(results[i]["tidal_capex"],results[i]["installed capacities"]["tidal"],marker="o",label=f"Index {i}")
# plt.xlabel("Tidal capex")
# plt.ylabel("Tidal capacity (MW)")
# plt.grid(True)

# plt.subplot(2, 3, 4)  # 3 rows, 1 column, 1st plot
# for i in range(len(results)):
#     plt.plot(results[i]["battery_capex"],results[i]["installed capacities"]["tidal"],marker="o",label=f"Index {i}")
# plt.xlabel("Battery capex")
# plt.ylabel("Tidal capacity (MW)")
# plt.grid(True)

# plt.subplot(2, 3, 5)  # 3 rows, 1 column, 1st plot
# for i in range(len(results)):
#     plt.plot(results[i]["hydrogen_capex"],results[i]["installed capacities"]["tidal"],marker="o",label=f"Index {i}")
# plt.xlabel("Hydrogen capex")
# plt.ylabel("Tidal capacity (MW)")
# plt.grid(True)
# plt.show()


# # #generation capex vs. system cost ###########################################################################################

# plt.subplot(2, 3, 1)  # 3 rows, 1 column, 1st plot
# for i in range(len(results)):
#     plt.plot(results[i]["solar_capex"],results[i]["system_cost"],marker="o",label=f"Index {i}")
# plt.xlabel("Solar capex")
# plt.ylabel("System cost (£)")
# plt.grid(True)

# plt.subplot(2, 3, 2)  # 3 rows, 1 column, 1st plot
# for i in range(len(results)):
#     plt.plot(
#         results[i]["wind_capex"],results[i]["system_cost"],marker="o",label=f"Index {i}")
# plt.xlabel("Wind capex")
# plt.ylabel("System cost (£)")
# plt.grid(True)

# plt.subplot(2, 3, 3)  # 3 rows, 1 column, 1st plot
# for i in range(len(results)):
#     plt.plot(results[i]["tidal_capex"],results[i]["system_cost"],marker="o",label=f"Index {i}")
# plt.xlabel("Tidal capex")
# plt.ylabel("System cost (£)")
# plt.grid(True)

# plt.subplot(2, 3, 4)  # 3 rows, 1 column, 1st plot
# for i in range(len(results)):
#     plt.plot(results[i]["battery_capex"],results[i]["system_cost"],marker="o",label=f"Index {i}")
# plt.xlabel("Battery capex")
# plt.ylabel("System cost (£)")
# plt.grid(True)

# plt.subplot(2, 3, 5)  # 3 rows, 1 column, 1st plot
# for i in range(len(results)):
#     plt.plot(results[i]["hydrogen_capex"],results[i]["system_cost"],marker="o",label=f"Index {i}")
# plt.xlabel("Hydrogen capex")
# plt.ylabel("System cost (£)")
# plt.grid(True)
# plt.show()























# PLOT
# techs = ['oil_generator', 'solar', 'wind', 'tidal', 'battery', 'hydrogen']

# # Legend labels (oil removed)
# legend_labels = [
#     'Solar',
#     'Wind',
#     'Tidal',
#     'Battery',
#     'Hydrogen'
# ]

# pastel_colors = [
#     '#D0708A',  # oil_generator
#     '#D9B24C',  # solar
#     '#78B87A',  # wind
#     '#6FB6BC',  # tidal
#     '#9A8EC4',  # battery
#     '#F2A1A1'   # hydrogen (light pastel red)
# ]

# plt.rcParams.update({
#     'font.size': 14,
#     'axes.titlesize': 15,
#     'axes.labelsize': 15,
#     'xtick.labelsize': 13,
#     'ytick.labelsize': 13,
#     'legend.fontsize': 12
# })















# capacity_by_tech = {
#     tech: [
#         results[i]["installed_capacities"].get(tech, 0)
#         for i in range(len(results))
#     ]
#     for tech in techs
# }

# # x positions (scenario index)
# x = np.arange(len(results))

# # percentage labels from 95% to 100%
# x_labels = np.linspace(95, 100, len(results))

# plt.figure(figsize=(10, 6))

# plt.stackplot(
#     x,
#     [capacity_by_tech[tech] for tech in techs],
#     labels=techs,
#     alpha=0.85
# )

# plt.xlabel("Carbon emissions reduction (%)")
# plt.ylabel("Installed capacity (MW)")




# # reduce x-tick frequency by half
# step = 2
# plt.xticks(
#     x[::step],
#     [f"{v:.0f}%" for v in x_labels[::step]]
# )

# plt.legend(loc="upper left")
# plt.grid(axis="y", alpha=0.3)
# plt.tight_layout()
# plt.show()








