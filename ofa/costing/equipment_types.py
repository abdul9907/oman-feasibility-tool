"""Equipment types: one line per machine, with its size measure, unit size range, cost source and overall dimensions.

Two kinds of cost source, always shown to the user:
* ``O:`` a published correlation (Seider, Turton, Towler, Perry, Ulrich, DOE/NREL...) stored with its reference in
  ``data/open_correlations.csv``. The table was compiled by OpenPyTEA 3.2.3 (P. Tamarona, TU Delft, MIT licence).
* ``R:`` a screening reference cost (cost of one unit at a reference size, scaled with an exponent) for special machines
  such as kilns, paper machines or filling lines, for which no open published equation was found. These are engineering
  estimates written for this tool, labelled "Screening reference cost", to be replaced by a vendor quotation.

Line format:  id | name | 3D shape | L,W,H in m @ reference size | size unit | min unit | max unit | cost source
A duty above the largest unit is split over parallel units; below the smallest unit the smallest one is bought.
"""
from __future__ import annotations

import csv
import math
from pathlib import Path

OPEN_CSV = Path(__file__).resolve().parent / "data" / "open_correlations.csv"
REF_CE = 797.9          # CEPCI basis of the screening reference costs (annual average 2023)
# annual CEPCI for the cost year printed in the table (Chemical Engineering annual averages)
CE_BY_YEAR = {1987: 323.8, 1996: 381.7, 1997: 386.5, 2001: 394.3, 2003: 402.0, 2006: 499.6, 2007: 525.4, 2008: 575.4,
              2010: 550.8, 2011: 585.7, 2013: 567.3, 2016: 541.7}
PARAM = {"m³": "volume", "m²": "area", "m³/h": "flow", "kW": "power", "kW heat": "duty", "t/h": "throughput", "kg/h water": "evaporation",
         "m": "height", "t/d": "throughput", "kg/h": "throughput", "kg/d": "throughput", "kg/h steam": "throughput"}

TYPES_TEXT = """
# ---- storage
tank_cs|Storage tank, cone roof, carbon steel|tank|v|m³|10|4000|O:cone_roof_tank_towler_2010
tank_float|Storage tank, floating roof|tank|v|m³|100|10000|O:floating_roof_tank_towler_2010
tank_ss|Storage tank, stainless steel|tank|v|m³|10|500|O:cone_roof_tank_towler_2010*fm1.7
tank_frp|Storage tank, fibreglass|tank|v|m³|3.8|113|O:open_tank_fiberglass_seider_2013*264.17
tank_day|Day tank, stainless steel, agitated|tank_mix|v|m³|0.1|30|C:mix_tank
bullet|Pressurised storage bullet (18 bar)|bullet|v|m³|10|200|H:18
bullet_lp|Horizontal vessel (5 bar)|bullet|v|m³|1|200|H:5
sphere|Storage sphere|sphere|v|m³|200|3700|O:spherical_tank_low_p_seider_2013*264.17
cryo_tank|Vacuum-insulated cryogenic tank|cryo|v|m³|5|300|R:50,230e3,.65
refrig_tank|Refrigerated storage tank, double wall|tank|v|m³|2000|60000|R:20000,14e6,.65
gas_holder|Gas holder|dome|v|m³|100|11000|O:gas_holder_seider_2013*35.315
silo|Silo / bin, steel|silo|v|m³|0.5|2800|O:bins_seider_2013*35.315
silo_conc|Concrete silo|silo_c|v|m³|1000|15000|R:5000,1.3e6,.7
hopper|Feed hopper|hopper|v|m³|0.5|200|O:bins_seider_2013*35.315
warehouse|Warehouse|building|v|m³|200|60000|U:
stockpile|Covered stockpile|pile|v|m³|100|60000|U:
yard|Open storage yard|yard|v|m³|50|60000|U:
cold_store|Cold store, insulated, with refrigeration|coldroom|v|m³|100|30000|R:5000,850e3,.8
# ---- pressure vessels, reactors, columns
drum|Process drum / separator (10 bar)|vessel_v|v|m³|0.3|120|V:10
drum_hp|High-pressure separator (100 bar)|vessel_v|v|m³|0.3|60|V:100
vessel_ss|Process vessel, stainless steel|vessel_v|v|m³|0.3|120|V:4*fm1.7
reactor|Stirred jacketed reactor|reactor|v|m³|0.5|100|O:jacketed_agitated_reactor_towler_2010
reactor_ss|Stirred jacketed reactor, stainless steel|reactor|v|m³|0.5|60|O:jacketed_agitated_reactor_towler_2010*fm1.4
reactor_gl|Stirred reactor, glass lined|reactor|v|m³|0.5|25|O:jacketed_agitated_glass_lined_reactor_towler_2010
autoclave_r|High-pressure autoclave reactor, stainless|reactor|v|m³|0.11|7.6|O:autoclave_stainless_steel_seider_2013*264.17
reactor_fix|Fixed-bed catalytic reactor (30 bar)|vessel_v|v|m³|0.5|150|V:30*fm1.6
reactor_hp|High-pressure converter (150 bar)|vessel_v|v|m³|0.5|80|V:150*fm2.1
reactor_mt|Multitubular reactor, salt cooled|multitube|v|m³|2|120|R:30,1.9e6,.65
reactor_fluid|Fluidised-bed reactor|fluidbed|v|m³|1|800|O:indirect_fluidbed_ulrich_2003
fermenter|Fermenter, sterile, stainless|fermenter|v|m³|0.5|35|O:fermenter_reactor_turton_2001*fm1.6
fermenter_big|Fermentation tank, large|fermenter|v|m³|35|3800|P:3785,844e3,.5,521.9,NREL biorefinery design (Humbird et al. 2011) as coded in BioSTEAM 2.56.1
column|Distillation / absorption column (2 bar)|column|v|m³|2|500|K:2
column_ss|Distillation / absorption column, stainless|column|v|m³|2|300|K:2*fm1.7
column_hp|High-pressure column (25 bar)|column|v|m³|2|400|K:25
absorber|Packed absorber / scrubber tower|column_p|v|m³|1|400|K:1
spray_tower|Spray-drying tower for powders|spray|v|m³|50|3000|R:800,1.6e6,.65
extractor|Liquid-liquid extraction column|column_p|v|m³|1|200|K:2*fm1.7
crystalliser|Crystalliser, forced circulation|cryst|2.8,2.8,9@5|t/h|0.4|38|O:forced_circulation_crystallizer_seider_2013*26.455
crystalliser_b|Batch crystalliser|reactor|v|m³|1.5|30|O:batch_crystallizer_turton_2001
settler|Settler / decanter vessel|bullet|v|m³|1|200|H:2
saturator|Dissolving tank with agitator|tank_mix|v|m³|0.5|100|R:20,95e3,.55
vat_wood|Agitated process tank, lined|tank_mix|v|m³|1|400|R:100,190e3,.6
digester_p|Pulp digester|vessel_v|v|m³|20|400|R:200,2.6e6,.65
# ---- fluid machinery
pump|Process pumps|pump|1.8,.8,1.1@50|m³/h|0.7|450|O:single_stage_centrifugal_pump_towler_2010*0.27778
pump_hp|High-pressure pump|pump|3,1.2,1.4@200|kW|8|670|O:reciprocating_plunger_pump_seider_2013*1.341
comp_centr|Centrifugal compressor|compressor|7,3.5,3.5@3000|kW|75|30000|O:centrifugal_compressor_towler_2010
comp_recip|Reciprocating compressor|compressor|6,3.5,3@1000|kW|93|16800|O:reciprocating_compressor_towler_2010
comp_screw|Screw compressor|compressor|3,1.8,2.2@200|kW|7.5|560|O:screw_compressor_electric_motor_seider_2013*1.341
blower|Air / gas blower|blower|2.6,1.8,2@200|kW|3.7|745|O:centrifugal_turbo_blower_seider_2013*1.341
fan|Process fan|blower|2.6,2,2.6@40000|m³/h|1700|170000|O:centrifugal_backward_curved_fan_head_9-15_seider_2013*0.5886
vacuum|Vacuum pump set|pump|2.2,1.2,1.6@300|m³/h|85|595|O:liquid_ring_vacuum_pump_seider_2013*0.5886
turbine_st|Steam turbine generator|compressor|9,4,4@5000|kW|200|60000|R:5000,2.6e6,.7
gas_engine|Gas engine generator|genset|10,3,3.2@1500|kW|200|4500|R:1500,1.1e6,.85
# ---- heat transfer
hx|Shell-and-tube heat exchangers|hx|a|m²|14|1100|O:shell_tube_fixed_head_seider_2013*10.764
hx_ss|Shell-and-tube heat exchangers, stainless|hx|a|m²|14|1100|O:shell_tube_fixed_head_seider_2013*10.764*fm1.8
hx_plate|Plate heat exchanger|plate_hx|2,.9,1.8@60|m²|14|1390|O:plate_frame_hx_seider_2013*10.764
hx_air|Air-cooled exchanger|aircooler|8,4,4@400|m²|10|5000|O:air_cooler_hx_turton_2001
reboiler|Kettle reboilers|hx|a|m²|14|1100|O:shell_tube_kettle_vaporized_seider_2013*10.764
fired_heater|Fired heater|furnace|6,4,18@10000|kW heat|300|140000|C:fired_heater
reformer|Steam reformer furnace|reformer|18,12,16@50000|kW heat|3000|100000|O:reformer_furnace_turton_2001
cracker|Cracking furnace|reformer|14,8,35@50000|kW heat|3000|100000|O:pyrolysis_furnace_turton_2001
oil_heater|Thermal-oil heater|furnace_s|6,2.6,3@3000|kW heat|150|20000|O:dowtherm_a_heater_seider_2013*3412.1
boiler_wh|Waste-heat boiler|boiler|8,3.2,4@10000|kW heat|200|60000|R:10000,1.1e6,.65
evaporator|Evaporators, multiple effect|evap|a3|m²|14|740|O:forced_circulation_evaporator_seider_2013*10.764
evap_film|Falling-film evaporator, stainless|evap|a3|m²|14|370|O:falling_film_evaporator_turton_2001*fm1.6
evap_wiped|Wiped-film evaporator|vessel_v|2,2,7@8|m²|0.5|12|O:agitated_falling_film_evaporator_towler_2010
chiller|Water chiller|chiller|5,2.2,2.4@500|kW|20|3000|R:500,140e3,.8
refrig|Ammonia refrigeration plant|chiller|7,3,3.2@1000|kW|50|6000|R:1000,650e3,.7
coldbox|Cryogenic cold box with columns|coldbox|6,6,38@20|t/h|0.5|150|R:20,9e6,.65
preheater_k|Kiln preheater tower with cyclones|preheater|16,16,75@125|t/h|8|450|R:125,11e6,.65
# ---- kilns, furnaces, metal
kiln_rot|Rotary kiln|kiln|60,4.4,9@125|t/h|0.5|420|R:125,14e6,.62
kiln_shaft|Shaft kiln|shaftkiln|7,7,38@12|t/h|1.5|25|R:12,6.5e6,.65
mannheim_f|Mannheim muffle furnace|furnace_s|9,9,5@2|t/h|0.3|4|R:2,1.3e6,.6
kiln_tunnel|Tunnel kiln|tunnel|95,6,4.5@8|t/h|0.5|20|R:8,2.6e6,.7
kiln_roller|Roller kiln|tunnel|120,4,3@8|t/h|0.5|14|R:8,3.2e6,.75
calciner|Flash / kettle calciner|fluidbed|6,6,20@15|t/h|0.5|80|R:15,2.4e6,.6
cooler|Rotary / grate cooler|kiln_s|22,4,5@125|t/h|1|420|R:125,5e6,.6
furnace_glass|Glass melting furnace, regenerative|glassfurn|24,12,9@10|t/h|0.8|34|R:10,9.5e6,.65
bath_float|Tin bath and annealing lehr|tunnel|180,8,4@25|t/h|8|38|R:25,38e6,.6
is_machine|Bottle forming (IS) machines|press_line|10,6,5@4|t/h|0.8|8|R:4,3.4e6,.8
lehr|Annealing lehr|tunnel|30,4,2.5@8|t/h|0.3|15|R:8,900e3,.7
eaf|Electric arc furnace|eaf|12,10,12@100|t/h|10|200|R:100,17e6,.65
ind_furnace|Induction melting furnace|ladle|4,4,3.5@5|t/h|0.2|20|R:5,1.3e6,.7
ladle_furnace|Ladle furnace|ladle|8,6,8@100|t/h|5|200|R:100,6e6,.6
caster|Continuous caster|caster|22,12,14@100|t/h|10|250|R:100,13e6,.65
reheat|Reheating furnace, walking beam|tunnel|24,10,5@80|t/h|2|250|R:80,6e6,.65
mill_bar|Bar and section rolling mill|rolling|110,10,5@80|t/h|4|180|R:80,24e6,.68
mill_strip|Cold rolling mill|rolling|30,8,7@40|t/h|1|150|R:40,24e6,.7
mill_hot|Hot strip / plate mill|rolling|160,14,8@200|t/h|20|600|R:200,140e6,.65
galv_line|Continuous galvanising / coating line|galv|140,10,25@30|t/h|2|60|R:30,24e6,.68
galv_bath|Hot-dip galvanising line, batch|bathline|45,8,8@6|t/h|0.5|15|R:6,1.9e6,.65
tube_mill|Welded tube mill|rolling|60,5,3@10|t/h|0.5|30|R:10,2.8e6,.7
wire_line|Wire drawing machines|drawline|14,3,2.5@2|t/h|0.1|4|R:2,650e3,.75
press_ext|Metal extrusion press with handling|extpress|45,8,5@2|t/h|0.2|6|R:2,3.6e6,.78
furnace_al|Melting and holding furnace|furnace_s|9,7,5@5|t/h|0.2|20|R:5,950e3,.65
potline|Reduction cell line|potline|300,25,14@20|t/h|2|60|R:20,240e6,.9
saf|Submerged arc furnace|eaf|16,16,20@8|t/h|1|20|R:8,15e6,.72
dri_shaft|Direct-reduction shaft furnace|shaftkiln|12,12,90@150|t/h|30|320|R:150,75e6,.65
smelter|Smelting furnace with gas offtake|furnace|20,10,14@30|t/h|0.5|120|R:30,48e6,.68
converter|Converter / refining furnace|ladle|10,6,8@30|t/h|0.5|120|R:30,14e6,.65
cells_ew|Electrowinning / electrorefining cells|cells|60,20,3@6|t/h|0.1|50|R:6,15e6,.85
diecast|Die-casting machines|press|6,2.5,3@.15|t/h|0.02|0.35|R:.15,420e3,.75
mould_line|Sand moulding and pouring line|press_line|30,8,6@5|t/h|0.3|20|R:5,2.6e6,.68
forge_press|Forging press|press|6,5,8@2|t/h|0.1|10|R:2,1.9e6,.7
heat_treat|Heat-treatment furnace|furnace_s|10,3,3.5@2|t/h|0.05|10|R:2,480e3,.65
shot_blast|Shot-blasting machine|box_m|8,3,5@8|t/h|0.2|25|R:8,240e3,.6
cnc|CNC machining centres|cnc|4,3,2.8@.05|t/h|0.005|0.1|R:.05,170e3,.7
sheet_line|Sheet-metal cutting, punching and bending line|press_line|18,6,3@.8|t/h|0.05|3|R:.8,900e3,.7
weld_line|Welding and fitting stations|weld|12,6,3@1.5|t/h|0.05|5|R:1.5,330e3,.75
paint_line|Surface treatment and powder-coating line|tunnel|45,6,4@1.5|t/h|0.05|6|R:1.5,750e3,.6
can_line|Can body and end making line|press_line|40,8,4@1.5|t/h|0.1|4|R:1.5,4.2e6,.75
# ---- size reduction and solids handling
jaw|Jaw crusher|crusher|4,3,3.5@150|t/h|2|180|O:jaw_crushers_seider_2013*1.1023
cone|Cone crusher|crusher|3.5,3.5,4@150|t/h|18|270|O:cone_crushers_seider_2013*1.1023
hammer|Hammer mill|crusher|2.4,2,2.6@20|t/h|0.5|180|C:hammer_mill
ball_mill|Ball mill|ballmill|9,4,4.5@20|t/h|0.6|54|O:ball_mill_towler_2010
mill_vrm|Vertical roller mill with classifier|vrm|14,12,24@150|t/h|2|450|R:150,8.5e6,.62
mill_jet|Jet mill|vessel_v|1.6,1.6,4@2|t/h|0.2|4.5|O:jet_mills_seider_2013*1.1023
mill_bead|Bead mill (wet fine grinding)|beadmill|2.6,1.2,2@1|t/h|0.1|3|R:1,150e3,.6
mill_pin|Pulveriser / pin mill|crusher|2,1.6,2.6@1|t/h|0.2|4|O:pulverizer_towler_2010*1000
mill_roller|Roller mill floor (grain)|rollerfloor|28,8,3@10|t/h|0.5|40|R:10,1.9e6,.72
cutter|Granulator / cutting mill|crusher|2.4,2,2.8@1|t/h|0.1|5|R:1,75e3,.6
shredder|Shredder|crusher|5,3,4@5|t/h|0.3|60|R:5,380e3,.6
screen|Vibrating screens|screen|4,2,2.4@10|m²|1|18|C:vibrating_screen
sifter|Plansifter / sieving machine|box_m|3,3,2.8@5|t/h|0.1|40|R:5,85e3,.6
air_class|Air classifier|classifier|4,4,7@10|t/h|0.3|150|R:10,230e3,.6
magsep|Magnetic separator|box_m|3,2,2.2@50|t/h|1|350|P:333.3,533.5e3,.6,576,Humbird et al. 2011 as coded in BioSTEAM 2.56.1
sorter|Optical sorter|box_m|3.5,2.2,3@5|t/h|0.2|30|R:5,280e3,.75
gravity|Gravity / heavy-media separation|jig|6,4,5@40|t/h|1|300|R:40,420e3,.62
flotation|Flotation cell bank|flotation|18,4,4@80|t/h|2|600|R:80,1.3e6,.65
washer|Drum / log washer|kiln_s|8,3,3.5@50|t/h|1|300|R:50,300e3,.6
conveyor|Belt conveyors|conveyor|14,1.2,5@50|m³/h|2|1000|O:belt_conveyor_05m_towler_2010*L25
screwconv|Screw conveyors / feeders|screwc|5,.6,1.6@10|m³/h|0.5|280|C:screw_feeder
elevator|Bucket elevator|elevator|1.4,1.4,20@50|t/h|1|400|R:50,62e3,.5
pneumatic|Pneumatic conveying system|pneu|5,3,6@5|t/h|0.2|60|R:5,140e3,.6
doser|Automatic weighing and dosing system|doser|6,3,5@10|t/h|0.1|150|R:10,130e3,.5
bagdump|Big-bag and sack emptying stations|hopper_s|2,2,4@2|t/h|0.1|20|R:2,45e3,.5
stacker|Stacker and reclaimer|conveyor|45,8,14@300|t/h|50|2500|R:300,4.2e6,.6
# ---- dust and gas cleaning
bagfilter|Bag filter with fan|baghouse|6,4,9@40000|m³/h|3000|3000000|O:bag_filters_seider_2013*0.5886
cyclone|Cyclones|cyclone|2,2,6@20000|m³/h|340|170000|O:cyclones_seider_2013*0.5886
esp|Electrostatic precipitator|baghouse|14,8,14@200000|m³/h|17000|3000000|O:electrostatic_precipitators_seider_2013*0.5886
scrubber|Wet scrubber|column_p|1.8,1.8,8@20000|m³/h|500|200000|P:17640,215e3,.6,522,NREL biorefinery design (Humbird et al. 2011) vent scrubber as coded in BioSTEAM 2.56.1
oxidiser|Thermal oxidiser|furnace_s|8,3,4@20000|m³/h|1000|100000|R:20000,650e3,.6
carbon_bed|Activated-carbon adsorbers|vessel_v|2.4,2.4,5@10000|m³/h|500|100000|R:10000,120e3,.6
flare|Flare|flare|2,2,35@50|t/h|0.1|1000|R:50,650e3,.45
# ---- mixing, granulation, drying
ribbon|Ribbon blender|ribbon|4,1.8,2.6@5|m³|0.7|11|O:ribbon_blender_turton_2001
vblend|Tumbling blender (double cone)|drumblend|3.4,2.6,3.8@3|m³|1.4|7.6|O:tumbler_double_cone_seider_2013*35.315
mix_paddle|High-speed solids mixer|ribbon|3.5,1.8,2.8@20|t/h|0.3|200|R:20,150e3,.55
kneader|Kneader / planetary mixer|planetary|2.4,1.8,3@1|m³|0.14|3|O:kneader_blender_turton_2001
disperser|High-speed disperser with vessel|disperser|2.4,1.8,4.2@5|m³|0.3|15|R:5,95e3,.5
emulsifier|Vacuum emulsifying vessel|disperser|3,2.2,3.6@2|m³|0.1|10|R:2,130e3,.55
drum_gran|Drum granulator / coater|kiln_s|9,3,4.5@20|t/h|0.4|109|O:drum_agglomerators_seider_2013*2204.6
pan_gran|Pan granulator|pan|4,3.5,4.5@10|t/h|0.4|36|O:disk_agglomerators_seider_2013*2204.6
pelletmill|Pellet mill with conditioner|pelletmill|3.5,2,4@8|t/h|0.4|36|R:8,170e3,.6
roll_press|Roll press / briquetting|box_m|3.5,2.5,3@20|t/h|3.6|63|O:roll_type_presses_seider_2013*2204.6
prill|Prilling tower|prill|16,16,60@50|t/h|3|100|R:50,9e6,.6
flaker|Drum flaker|drumdryer|3.5,2,2.6@3|t/h|0.2|10|R:3,140e3,.6
dryer_rot|Rotary dryer|kiln_s|r|m²|18|280|O:direct_heat_rotary_dryer_seider_2013*10.764
dryer_fb|Fluid-bed dryer / cooler|fbd|7,2.4,4@1000|kg/h water|20|8000|R:1000,320e3,.6
dryer_flash|Flash dryer|flash|8,5,16@1500|kg/h water|100|15000|R:1500,420e3,.6
dryer_belt|Belt / tunnel dryer|tunnel|20,3.5,3.5@1000|kg/h water|50|8000|R:1000,360e3,.65
dryer_spray|Spray dryer|spray|7,7,15@1000|kg/h water|100|8000|O:spray_dryer_towler_2010
dryer_drum|Drum dryer|drumdryer|4,2.6,2.8@15|m²|5.6|44|O:drum_dryer_seider_2013*10.764
dryer_freeze|Freeze dryer|autoclave|9,3,3.2@100|kg/h water|5|500|R:100,1.7e6,.75
dryer_vac|Vacuum dryer|drumblend|4,2.4,3@200|kg/h water|10|1500|R:200,220e3,.6
dryer_tray|Tray dryer / drying room|box_m|4,2.5,2.6@100|kg/h water|5|1500|R:100,70e3,.7
granulator_hs|High-shear granulator (GMP)|disperser|2.8,2,3@200|kg/h|10|1500|R:200,260e3,.55
fbd_gmp|Fluid-bed granulator / dryer (GMP)|fbd_v|2.8,2.8,5.5@200|kg/h|10|1500|R:200,420e3,.55
# ---- solid-liquid separation, membranes
filterpress|Filter press|filterpress|5,1.8,2.2@50|m²|12|74|O:plate_frame_filter_seider_2013*10.764
filter_rvd|Rotary vacuum drum filter|drumfilter|4.5,3.5,3.4@30|m²|1|74|O:rotary_drum_vacuum_filter_seider_2013*10.764
filter_leaf|Pressure leaf filter|bullet_s|3,1.6,2.4@40|m²|3|230|O:pressure_leaf_filter_seider_2013*10.764
filter_belt|Belt filter|conveyor_f|14,3,3@30|m²|0.9|300|O:disc_n_drum_filter_turton_2001
filter_cart|Cartridge / bag filters|cartridge|1.6,1,1.8@30|m²|15|200|O:cartridge_filter_turton_2001
centrifuge|Centrifuge (pusher / basket)|centrifuge|2.6,1.8,2@5|t/h|0.9|18|O:continuous_reciprocating_pusher_seider_2013*1.1023
decanter|Decanter centrifuge|decanter|4.5,1.6,1.8@5|t/h|0.5|36|O:continuous_scroll_solid_bowl_seider_2013*1.1023
separator_c|Disc separator (cream, oil)|centrifuge|1.8,1.6,2.2@10|m³/h|0.5|60|R:10,210e3,.6
screwpress|Screw press / expeller|screwpress|4,1.6,2.8@3|t/h|0.07|5.4|O:screw_presses_expression_seider_2013*2204.6
clarifier|Clarifier / thickener|clarifier|a_circ|m²|7|700|C:clarifier
ro_sea|Seawater reverse-osmosis plant|ro|14,6,3@300|m³/h|20|8000|R:300,4.2e6,.85
ro_pack|Reverse-osmosis skid|ro|6,2,2.4@20|m³/h|0.5|400|R:20,130e3,.75
uf|Ultrafiltration / nanofiltration unit|ro|6,2,2.4@200|m²|20|5000|O:ultrafiltration_high_seider_2013*10.764
ionex|Ion-exchange / softening columns|vessel_pair|3.5,1.6,3.5@20|m³/h|0.5|500|R:20,110e3,.65
sandfilter|Media filters|vessel_pair|4,1.8,3.2@50|m³/h|1|1000|R:50,75e3,.6
wfi|Water-for-injection still|vessel_pair|2.5,1.6,3.4@2|m³/h|0.1|12|R:2,420e3,.6
pasteur|Pasteuriser skid with holding tube|plate_hx|4,2,2.4@10|m³/h|0.3|50|R:10,220e3,.6
uht|UHT steriliser|plate_hx|7,2.6,3.2@10|m³/h|1|40|R:10,850e3,.6
homogen|High-pressure homogeniser|pump|2.4,1.6,1.8@10|m³/h|0.3|40|R:10,210e3,.6
electrolyser|Water electrolysis plant|electrolyser|a_el|kg/h|1|25000|D:pem
cells_ca|Membrane electrolysis cells|electrolyser|40,8,4@12|t/h|0.2|60|R:12,28e6,.85
rectifier|Transformer and rectifier|transformer|7,3.5,4@10000|kW|200|100000|R:10000,1.2e6,.75
eto|Ethylene-oxide / steam steriliser|autoclave|7,2.4,2.8@20|m³|0.3|60|R:20,420e3,.6
retort|Retort autoclaves|autoclave|5,2,2.4@2|t/h|0.1|4|R:2,240e3,.65
autoclave_b|Curing autoclaves|autoclave|30,3.2,3.6@12|t/h|1|20|R:12,850e3,.7
# ---- polymer machines
extr_pipe|Pipe / profile extrusion line|extruder|32,2.4,3@.6|t/h|0.05|1.8|R:.6,420e3,.72
extr_comp|Twin-screw compounding extruder|extruder|14,2.2,3.2@1|t/h|0.05|8|R:1,620e3,.68
extr_big|Pelletising extruder train|extruder|22,5,6@25|t/h|3|70|R:25,17e6,.65
film_blow|Blown-film line|filmtower|9,7,13@.35|t/h|0.05|1.2|R:.35,480e3,.8
film_cast|Cast / biaxial film line|tunnel|75,8,5@3|t/h|0.2|6|R:3,16e6,.75
sheet_extr|Sheet extrusion and forming line|extruder|24,3,3@.5|t/h|0.05|3|R:.5,520e3,.72
imm|Injection moulding machines|imm|6,1.7,2.3@.08|t/h|0.005|0.3|R:.08,115e3,.8
blow_mould|Blow moulding machines|blowm|4,3,3.4@.12|t/h|0.01|0.6|R:.12,190e3,.75
preform|PET preform moulding system|imm|11,3,3.2@.8|t/h|0.05|1.8|R:.8,1.8e6,.8
moulds|Moulds and dies|box_s|2,1.5,1.2@.5|t/h|0.005|100|R:.5,600e3,.75
rotomould|Rotational moulding machines with oven|furnace_s|9,6,4.5@.3|t/h|0.03|0.6|R:.3,420e3,.65
stamp_form|Stamping and forming machines|press_line|8,2.6,2.6@.3|t/h|0.02|3|R:.3,120e3,.7
pulp_mould|Pulp moulding machines|press_line|9,4.5,4@.4|t/h|0.05|1.5|R:.4,430e3,.7
print_flexo|Printing press|printer|12,5,4.5@.5|t/h|0.03|3|R:.5,900e3,.7
converting|Slitting, bag-making and converting machines|converting|10,3,2.2@.4|t/h|0.02|4|R:.4,260e3,.75
loom|Circular / flat looms|loom|3.4,3.2,3@.02|t/h|0.002|0.06|R:.02,32e3,.9
foam_line|Foaming line|tunnel|35,4,3.5@1|t/h|0.05|4|R:1,950e3,.68
eps_line|Pre-expander and block moulding|vessel_pair|7,4,5@.5|t/h|0.05|4|R:.5,480e3,.65
winder|Filament winding / GRP moulding stations|winder|12,4,3.5@.4|t/h|0.02|3|R:.4,420e3,.72
banbury|Internal mixer with mills|planetary|8,4,6@2|t/h|0.1|8|R:2,1.5e6,.68
cure_press|Curing presses|press|3,2.6,3.6@.15|t/h|0.005|0.6|R:.15,170e3,.8
tyre_build|Tyre building machines|winder|9,6,3.6@.6|t/h|0.1|1.5|R:.6,2.6e6,.85
calender|Calender line|rolling|16,5,4.5@2|t/h|0.1|8|R:2,3e6,.7
dip_line|Dipping line|tunnel|90,6,8@.4|t/h|0.03|1|R:.4,1.9e6,.75
wash_line|Plastic / glass washing line|washline|28,5,5@2|t/h|0.2|8|R:2,1.5e6,.68
# ---- paper, wood, textile
pulper|Pulper|pulper|5,5,4@10|t/h|0.5|50|R:10,420e3,.6
stockprep|Stock cleaning and refining|cartridge|10,5,4@10|t/h|0.5|50|R:10,2.6e6,.65
paper_m|Paper machine|paperm|90,9,9@12|t/h|0.5|60|R:12,32e6,.72
tissue_m|Tissue machine|paperm|24,8,9@3|t/h|0.5|9|R:3,11e6,.7
corrugator|Corrugator|paperm|85,5,4@8|t/h|0.5|20|R:8,4.2e6,.68
carton_conv|Printing, die-cutting and gluing machines|converting|16,4,2.6@3|t/h|0.1|8|R:3,850e3,.7
tissue_conv|Tissue converting line|converting|28,4,3@1|t/h|0.05|4|R:1,1.4e6,.7
chipper|Chipper / flaker|crusher|5,3,3.6@15|t/h|0.5|80|R:15,420e3,.6
hotpress|Hot press with forming line|hotpress|40,6,7@20|t/h|0.3|60|R:20,17e6,.7
saw_line|Sawing and planing line|conveyor_f|26,6,3@8|t/h|0.2|40|R:8,1.1e6,.68
joinery|Joinery machines (cutting, edging, drilling)|converting|16,6,2.4@1|t/h|0.03|6|R:1,480e3,.75
spin_prep|Blow room and carding|spinprep|35,14,4@1|t/h|0.05|5|R:1,3.1e6,.8
spinning|Ring / rotor spinning frames|loomrow|40,2.2,2.4@.1|t/h|0.01|0.25|R:.1,900e3,.92
weaving|Weaving machines|loomrow|24,5,2.4@.1|t/h|0.005|0.3|R:.1,820e3,.92
knitting|Knitting machines|loom|3,3,3@.02|t/h|0.002|0.05|R:.02,75e3,.9
dye_jet|Dyeing machines|bullet_s|6,2.6,3.4@.1|t/h|0.01|0.6|R:.1,190e3,.7
stenter|Stenter / finishing range|tunnel|32,4,3@.6|t/h|0.03|1.5|R:.6,750e3,.65
sewing|Cutting and sewing lines|assembly|24,5,1.6@.03|t/h|0.002|0.08|R:.03,130e3,.9
nonwoven|Nonwoven / spunbond line|paperm|60,8,9@1.5|t/h|0.1|4|R:1.5,10e6,.72
fibre_spin|Fibre melt-spinning line|filmtower|24,8,18@2|t/h|0.1|12|R:2,8.5e6,.72
tufting|Tufting and backing line|paperm|45,6,4@.8|t/h|0.05|3|R:.8,2.8e6,.7
tan_drum|Tanning drums|drumblend|4,3.5,4@.2|t/h|0.02|0.6|R:.2,65e3,.75
# ---- food machines
prep_line|Washing, sorting and cutting line|washline|16,3,2.6@3|t/h|0.1|25|R:3,320e3,.65
date_line|Date washing, pitting and grading line|washline|20,4,2.8@2|t/h|0.1|8|R:2,480e3,.68
slaughter|Slaughter and evisceration line|overhead|45,9,4.5@4|t/h|0.2|20|R:4,2.8e6,.68
deboner|Deboning, mincing and forming machines|deboner|8,3,2.4@1.5|t/h|0.05|8|R:1.5,380e3,.68
fish_line|Fish gutting and filleting line|washline|18,4,2.4@1.5|t/h|0.1|8|R:1.5,420e3,.68
cooker|Cooking kettles / continuous cooker|kettle|3,2.2,2.6@2|t/h|0.05|25|R:2,120e3,.6
fryer|Continuous fryer|tunnel|8,2.4,2.6@1|t/h|0.05|4|R:1,420e3,.65
oven|Tunnel baking oven|tunnel|32,3.4,2.4@1.2|t/h|0.05|4|R:1.2,620e3,.68
dough|Dough mixing, forming and proofing line|dough|16,5,3@1.2|t/h|0.05|6|R:1.2,520e3,.68
pasta_ext|Pasta / snack extruder|extruder_s|7,2,3.2@1|t/h|0.05|6|R:1,460e3,.68
dryer_pasta|Pasta / noodle dryer|tunnel|28,4,4.5@1|t/h|0.1|6|R:1,900e3,.68
rice_mill|Hulling, whitening and polishing machines|rollerfloor|14,6,4@5|t/h|0.2|30|R:5,420e3,.7
seed_prep|Seed cleaning, cracking and flaking|rollerfloor|14,7,6@15|t/h|0.5|150|R:15,850e3,.65
solvent_ext|Solvent extractor and desolventiser|solvext|22,7,12@40|t/h|2|250|R:40,5.2e6,.65
deodoriser|Vacuum deodoriser|column|2.6,2.6,16@10|t/h|0.4|60|R:10,1.7e6,.6
bleacher|Bleaching and neutralising vessels|reactor_m|3.5,3.5,6@10|t/h|0.4|60|R:10,650e3,.6
juice_ext|Juice extractors / pulpers|cooker_m|4,2,2.8@8|t/h|0.2|40|R:8,320e3,.65
cheese_vat|Cheese vats and moulding line|vatline|14,4,3@6|m³/h|0.2|30|R:6,850e3,.68
churn|Continuous butter maker / ghee kettle|cooker_m|4,2,2.6@1|t/h|0.05|8|R:1,320e3,.62
ice_freezer|Ice-cream freezer and moulding line|cooker_m|10,3,2.6@1|t/h|0.05|5|R:1,750e3,.68
incubator|Culture and incubation tanks|tank_mix|v|m³|0.5|60|R:15,65e3,.6
roaster|Roaster|roaster|5,3,5@1|t/h|0.03|6|R:1,260e3,.62
conche|Refiner and conche|cooker_m|7,3,3@1|t/h|0.03|6|R:1,650e3,.68
candy|Confectionery cooking and depositing line|dough|18,3,2.6@1|t/h|0.05|4|R:1,850e3,.7
iqf|IQF tunnel freezer|tunnel|12,5,4.5@2|t/h|0.1|12|R:2,780e3,.68
blast_fr|Blast freezers|coldroom_s|8,4,4@1|t/h|0.05|8|R:1,280e3,.7
egg_line|Egg breaking and grading machine|washline|8,3,2@1|t/h|0.05|6|R:1,420e3,.65
sugar_pan|Vacuum pans and sugar centrifuges|cryst|5,5,10@30|t/h|1|150|R:30,6.5e6,.65
steeping|Steeping, degermination and starch separation|tankrow|30,10,9@20|t/h|1|120|R:20,9e6,.66
ice_mach|Block / tube ice machine|cooker_m|5,3,3.5@2|t/h|0.1|10|R:2,260e3,.7
smokehouse|Smoke and cooking chambers|box_m|4,2.6,3@.5|t/h|0.03|4|R:.5,130e3,.65
# ---- pharma and small dose
tablet|Tablet press|tabletpress|1.6,1.4,2.1@150|kg/h|10|400|R:150,260e3,.6
capsule|Capsule filling machine|tabletpress|1.6,1.4,2.1@80|kg/h|5|250|R:80,300e3,.6
coater|Film-coating pan|drumblend|2.4,1.8,2.6@200|kg/h|10|900|R:200,240e3,.55
blister|Blister packing line|packline|9,1.6,2@80|kg/h|5|250|R:80,480e3,.65
vial_line|Vial / ampoule washing, filling and closing line|packline|12,2.4,2.4@150|kg/h|5|800|R:150,2.4e6,.6
ffs_ster|Sterile form-fill-seal machine|bfs|6,3.5,4@1500|kg/h|100|4000|R:1500,2.6e6,.6
isolator|Cleanroom and air handling|ahu|10,6,3.5@500|m²|50|6000|R:500,900e3,.85
chroma|Chromatography and UF skids|ro|4,2,2.6@1|kg/h|0.001|50|R:1,900e3,.45
assembly_med|Automatic assembly and packing machines|assembly|10,4,2.2@.1|t/h|0.005|0.6|R:.1,650e3,.7
# ---- filling and packing
fill_bottle|Bottle filling, capping and labelling line|bottling|30,8,3@9|t/h|0.2|36|R:9,2.3e6,.65
fill_blow|Blow-fill-cap PET line|bottling|36,10,4@18|t/h|1|45|R:18,4.6e6,.68
fill_can|Beverage can / glass filling line|bottling|40,12,4@15|t/h|1|45|R:15,4.8e6,.68
fill_carton|Aseptic carton filling line|bottling|24,8,5@6|t/h|0.5|12|R:6,2.9e6,.75
fill_jar|Jar / tin filling and seaming line|packline|18,4,2.4@3|t/h|0.1|15|R:3,650e3,.65
fill_drum|Drum, can and pail filling line|packline|14,3,2.4@4|t/h|0.1|30|R:4,280e3,.6
fill_tube|Tube / cosmetic filling line|packline|10,2.4,2.2@.4|t/h|0.02|3|R:.4,320e3,.62
fill_pouch|Pouch / sachet form-fill-seal machines|vffs|4,2,3.6@1|t/h|0.03|6|R:1,190e3,.7
fill_aero|Aerosol filling and gassing line|packline|16,4,2.4@.6|t/h|0.05|3|R:.6,750e3,.65
fill_cyl|Cylinder filling station|cylrack|12,4,2.4@1|t/h|0.02|60|R:1,280e3,.6
bagging|Bagging and palletising line|bagging|14,5,5@30|t/h|0.3|120|R:30,650e3,.5
packer|Case packer and palletiser|palletiser|9,6,3.4@5|t/h|0.05|40|R:5,260e3,.5
loadout|Bulk loading station|loadbay|8,4,8@100|t/h|1|2000|R:100,220e3,.45
# ---- building materials
batch_plant|Batching and mixing plant|batchplant|18,10,16@100|t/h|3|300|R:100,520e3,.55
block_m|Block-making machine with handling|blockm|22,8,5@20|t/h|1|50|R:20,950e3,.65
cure_ch|Curing chambers and racks|racks|30,12,6@20|t/h|1|100|R:20,420e3,.6
press_tile|Hydraulic presses and glazing line|press_line|55,8,6@8|t/h|0.3|25|R:8,3.4e6,.72
polish_tile|Tile sorting, polishing and squaring|washline|45,5,2.6@8|t/h|0.3|25|R:8,1.8e6,.7
cast_san|Slip casting benches and moulds|benches|30,14,2@1.2|t/h|0.05|5|R:1.2,1.1e6,.72
glaze|Glazing booths|box_m|6,4,3@1.5|t/h|0.05|10|R:1.5,230e3,.62
brick_ext|Brick extruder and cutter|extruder_s|12,4,4@15|t/h|1|45|R:15,900e3,.62
board_line|Board forming line|tunnel|180,6,3@25|t/h|2|60|R:25,9e6,.68
hatschek|Fibre-cement sheet (Hatschek) machine|paperm|30,7,6@8|t/h|0.5|20|R:8,3.8e6,.68
gang_saw|Stone gang saws and block cutters|gangsaw|9,4.5,5@3|t/h|0.2|8|R:3,520e3,.78
polish_st|Stone polishing and cutting line|washline|24,3.5,2.4@3|t/h|0.2|15|R:3,480e3,.72
asphalt_pl|Asphalt drum mixer|kiln_s|22,3.6,8@120|t/h|10|400|R:120,900e3,.55
spinner_w|Fibre spinner and collecting chamber|fluidbed|14,7,8@4|t/h|0.3|12|R:4,4.2e6,.68
bushing|Glass-fibre bushings and winders|loomrow|24,8,6@2|t/h|0.1|8|R:2,6.5e6,.78
temper|Cutting, tempering and laminating line|tunnel|40,5,3@3|t/h|0.1|10|R:3,1.5e6,.68
bitumen_l|Membrane impregnation line|paperm|60,4,5@4|t/h|0.3|10|R:4,1.7e6,.62
precast_m|Precast moulds and casting beds|benches|80,14,2@20|t/h|1|100|R:20,1.6e6,.68
crane|Overhead crane|crane|18,3,8@10|t/h|0.2|1000|R:10,150e3,.35
# ---- electrical and assembly
stringer|Cell stringing and lay-up line|assembly|28,8,2.4@2|t/h|0.1|6|R:2,3.2e6,.8
laminator|Laminators|press|9,3.4,2@2|t/h|0.1|5|R:2,1.5e6,.8
electrode|Electrode mixing, coating and calendering line|paperm|60,6,4@.8|t/h|0.02|4|R:.8,26e6,.8
cell_asm|Cell assembly in dry room|assembly|36,12,3@.8|t/h|0.02|4|R:.8,24e6,.82
formation|Formation and testing racks|racks|24,10,5@.8|t/h|0.02|30|R:.8,14e6,.85
plate_line|Grid casting and pasting line|press_line|26,6,3.6@3|t/h|0.2|8|R:3,2.4e6,.72
cable_line|Insulation and sheathing extrusion line|extruder|60,3,2.6@1.5|t/h|0.05|6|R:1.5,1.1e6,.7
strander|Stranding / armouring machines|winder|22,4,3@2|t/h|0.1|8|R:2,850e3,.68
coil_wind|Coil / motor winding machines|winder|5,3,2.6@.3|t/h|0.01|2|R:.3,260e3,.75
core_cut|Core cutting and stacking line|press_line|22,5,3@.8|t/h|0.03|4|R:.8,950e3,.68
smt|Electronics (SMT) assembly line|assembly|20,3,2@.05|t/h|0.001|0.4|R:.05,900e3,.72
asm_line|Assembly line|assembly|50,6,3@.5|t/h|0.01|6|R:.5,650e3,.7
test_bay|Test bay|box_m|8,6,4@1|t/h|0.02|20|R:1,420e3,.6
robot_w|Robotic welding cells|robot|7,6,3.4@.5|t/h|0.02|4|R:.5,420e3,.75
# ---- environment and energy
aer_basin|Aeration basin with blowers|basin|b|m³|20|30000|R:1000,260e3,.7
digester|Anaerobic digester|dome|v|m³|50|8000|R:3000,1.3e6,.68
daf|Dissolved-air flotation unit|clar_rect|7,2.8,3@40|m³/h|1|400|R:40,190e3,.6
intake|Sea or raw water intake|basin|b|m³|50|20000|R:1000,350e3,.65
windrow|Composting windrows with turner|windrow|w|m³|100|100000|R:5000,420e3,.55
incinerator|Incinerator with flue-gas cleaning|furnace_s|18,8,14@2|t/h|0.05|30|R:2,6.5e6,.7
pyrolyser|Pyrolysis reactor with condensers|kiln_s|14,4,5@1|t/h|0.1|6|R:1,950e3,.7
baler|Baler|baler|8,2.6,3@8|t/h|0.3|40|R:8,230e3,.55
sort_line|Waste sorting line|conveyor_f|32,6,6@15|t/h|0.5|80|R:15,1.7e6,.66
dismantle|Dismantling and separation line|washline|20,6,4@2|t/h|0.1|20|R:2,850e3,.68
pond|Evaporation ponds|pond|p|m²|1000|5000000|R:100000,900e3,.9
pond_salt|Solar salt pans, compacted earth|pond|p|m²|5000|20000000|R:1000000,2.2e6,.95
landfill|Process residue area|pond|p|m²|500|500000|U:
# ---- utilities (drawn; their cost is inside the service-facilities factor)
u_boiler|Steam boiler house|boiler_h|9,5,5@5000|kW heat|100|200000|U:
u_oilheat|Thermal-oil heater|furnace_s|6,2.6,3@3000|kW heat|100|50000|U:
u_cooling|Cooling tower|cooling|c|m³/h|5|60000|U:
u_chiller|Chilled-water plant|chiller|6,2.4,2.6@800|kW|20|60000|U:
u_air|Compressed-air station|compressor_s|4,2.4,2.4@200|kW|5|20000|U:
u_power|Electrical substation|transformer|7,5,3.6@3000|kW|50|1000000|U:
u_water|Water treatment and tank|vessel_pair|6,3,3.6@50|m³/h|0.5|20000|U:
u_effluent|Effluent treatment|basin|b|m³|10|30000|U:
u_flare|Flare|flare|2,2,35@50|t/h|0.1|1000|U:
u_nitrogen|Nitrogen unit|cryo|2.4,2.4,7@20|t/h|0.1|1000|U:
"""


def _open_rows() -> dict:
    with OPEN_CSV.open(encoding="utf-8") as f:
        return {r["key"]: r for r in csv.DictReader(f)}


def _f(r, k):
    v = (r.get(k) or "").strip()
    return float(v) if v else 0.0


def open_cost(r: dict, s: float) -> tuple[float, str]:
    """Cost in USD of the correlation's cost year and the formula with its numbers."""
    form = r["form"]
    if form == "offset power-law":
        a, b, n = _f(r, "a"), _f(r, "b"), _f(r, "n")
        return a + b * s ** n, f"{a:g} + {b:g}·S^{n:g}" if a else f"{b:g}·S^{n:g}"
    if form == "power-sizing":
        c0, s0, f = _f(r, "c0"), _f(r, "s0"), _f(r, "f")
        return c0 * (s / s0) ** f, f"{c0:,.0f}·(S/{s0:g})^{f:g}"
    if form in ("log-log quadratic", "ln-ln quadratic"):
        ten = form.startswith("log")
        x = math.log10(s) if ten else math.log(s)
        ks = [_f(r, f"K{i}") for i in range(1, 6)]
        y = sum(k * x ** i for i, k in enumerate(ks))
        txt = " + ".join(f"{k:g}" + (f"·x^{i}" if i > 1 else "·x" if i else "") for i, k in enumerate(ks) if k)
        return (10 ** y if ten else math.exp(y)), f"{'10' if ten else 'e'}^({txt}), x = {'log10' if ten else 'ln'} S"
    if form == "exponential":
        a, b = _f(r, "a"), _f(r, "b")
        return a * math.exp(b * s), f"{a:g}·e^({b:g}·S)"
    raise ValueError(form)


def _cyl(v: float, ratio: float) -> tuple[float, float]:
    d = (4 * v / (math.pi * ratio)) ** (1 / 3)
    return d, ratio * d


def build(Correlation, vertical, horizontal, column, base: dict) -> list:
    """Correlation objects for every type line (called once by ``correlations``)."""
    from .cepci import CEPCI
    rows, out = _open_rows(), []
    for line in TYPES_TEXT.strip().splitlines():
        if line.startswith("#"):
            continue
        tid, name, shape, dims, unit, lo, hi, src = [x.strip() for x in line.split("|")]
        lo, hi = float(lo), float(hi)
        key = PARAM[unit]
        code, _, spec = src.partition(":")
        fm = 1.0
        if "*fm" in spec:
            spec, _, t = spec.partition("*fm")
            fm = float(t)
        fmt = f" × {fm:g} for stainless steel or alloy" if fm != 1 else ""
        ce, where, basis, ref = REF_CE, "", "published", ""
        if code == "O":
            k, _, conv = spec.partition("*")
            r = rows[k]
            ce = CE_BY_YEAR[int(r["cost_year"])]
            if int(r["cost_year"]) in CEPCI:
                ce = CEPCI[int(r["cost_year"])]
            if conv.startswith("L"):        # cost per metre of length: the size sets the throughput, the length is fixed
                length = float(conv[1:])

                def func(p, r=r, length=length, fm=fm, key=key):
                    c, t = open_cost(r, length)
                    f = max(p[key] / 180.0, 1.0) ** 0.5
                    return c * fm * f, length, f"{t}, S = {length:g} m belt of 0.5 m width; wider belt above 180 m³/h × (flow/180)^0.5"
            else:
                cv = float(conv) if conv else 1.0

                def func(p, r=r, cv=cv, fm=fm, key=key, fmt=fmt):
                    s = p[key] * cv
                    c, t = open_cost(r, s)
                    return c * fm, s, f"{t}, S = {s:,.4g} {r['units']}{fmt}"
            ref = r["source"] + (f", {r['doi / link']}" if r["doi / link"] else "") + "; table compiled by OpenPyTEA 3.2.3 (MIT licence)"
            where = f"open_correlations.csv: {k}"
        elif code == "P":
            s0, c0, n, ce, ref = spec.split(",", 4)
            s0, c0, n, ce = float(s0), float(c0), float(n), float(ce)

            def func(p, s0=s0, c0=c0, n=n, key=key, unit=unit):
                return c0 * (p[key] / s0) ** n, p[key], f"{c0:,.0f}·(S/{s0:g})^{n:g}, S = {p[key]:,.4g} {unit}"
            where = "BioSTEAM source code"
        elif code == "R":
            s0, c0, n = (float(x) for x in spec.split(","))
            basis = "screening"

            def func(p, s0=s0, c0=c0, n=n, key=key, unit=unit):
                return c0 * (p[key] / s0) ** n, p[key], f"{c0:,.0f} USD at {s0:g} {unit}, scaled ^{n:g}; S = {p[key]:,.4g} {unit}"
            ref = "Screening reference cost written for this tool (engineering estimate, no open published equation found)"
            where = "ofa/costing/equipment_types.py"
        elif code == "C":           # reuse a correlation that is already in the list
            c0 = base[spec]
            k0 = c0.params[0][0]

            def func(p, c0=c0, k0=k0, key=key, fm=fm, fmt=fmt):
                c, s, t = c0.func({k0: p[key]})
                return c * fm, s, t + fmt
            ce, ref, where = c0.base_ce, c0.source, c0.where
        elif code in ("V", "H"):    # pressure vessel from its volume: length = 3 diameters
            bar = float(spec)
            fn = vertical if code == "V" else horizontal

            def func(p, bar=bar, fn=fn, fm=fm, code=code, fmt=fmt, key=key):
                d, h = _cyl(p[key], 3.0)
                c, s, t = fn({"diameter": d, "height": h, "length": h, "pressure": bar})
                return c * fm, s, f"{t}{fmt}; {p[key]:,.1f} m³, length = 3 × diameter, {bar:g} barg"
            c0 = base["vessel_vertical" if code == "V" else "vessel_horizontal"]
            ce, ref, where = c0.base_ce, c0.source, c0.where
        elif code == "K":           # column from its shell volume: height = 12 diameters, trays every 0.6 m
            bar = float(spec)

            def func(p, bar=bar, fm=fm, fmt=fmt, key=key):
                d, h = _cyl(p[key], 12.0)
                h = min(max(h, 6.0), 60.0)
                d = math.sqrt(4 * p[key] / (math.pi * h))
                c, s, t = column({"diameter": d, "height": h, "pressure": bar, "trays": max(int((h - 4) / 0.6), 4)})
                return c * fm, s, f"{t}{fmt}; shell {p[key]:,.0f} m³, {bar:g} barg"
            c0 = base["column_trayed"]
            ce, ref, where = c0.base_ce, c0.source, c0.where
        elif code == "D":           # PEM electrolyser: DOE current case, kg/day
            r = rows["electrolyzer_pem_current_doe_2016"]
            ce = CEPCI[2016]

            def func(p, r=r, key=key):
                s = p[key] * 24
                c, t = open_cost(r, s)
                return c, s, f"{t}, S = {s:,.0f} kg H₂/day"
            ref, where = r["source"] + f", {r['doi / link']}; table compiled by OpenPyTEA 3.2.3 (MIT licence)", "open_correlations.csv"
        else:                       # U: utility or civil item, inside the plant factors
            basis = "factor"

            def func(p, key=key):
                return 0.0, p[key], "Covered by the capital-cost factors"
            ref = "Drawn only: its cost is inside the buildings, yard and service-facilities factors (Peters et al. 2003, Table 6-9)"
        c = Correlation(tid, name, shape, {"published": "Published equation", "screening": "Screening reference",
                                           "factor": "Inside plant factors"}[basis],
                        [(key, "Size", unit, (lo * hi) ** 0.5)], func, ce, ref, where, None, unit, "")
        c.basis, c.dims, c.unit_range = basis, dims, (lo, hi)
        out.append(c)
    return out
