"""Published / indicative factors used by the impact engine.

Every number the user sees is derived from these constants, so they are kept in one
place with their provenance. Values are screening-level estimates, not clinical advice.
"""

# Berkeley Earth (2015): breathing 22 µg/m³ PM2.5 for a day ≈ smoking one cigarette.
CIGARETTE_EQUIV_UG_M3 = 22.0

# --- Breathing (ventilation) rates, m³ of air per hour (US EPA Exposure Factors Handbook) ---
VENT_SLEEP = 0.30
VENT_REST = 0.50
VENT_SEATED_TRAVEL = 0.60
VENT_ACTIVE_TRAVEL = 1.50  # walking / cycling
VENT_EXERCISE = 2.50

# --- Indoor mass-balance model: C_in = (P·a·C_out + G/V) / (a + k + CADR/V) ---
PENETRATION = 0.8  # fraction of outdoor PM2.5 that survives entry through gaps
DEPOSITION_PER_H = 0.2  # indoor surface deposition rate of PM2.5, 1/h
ACH_TYPICAL = 0.8  # air changes/hour, typical Indian urban home, windows mostly shut
ACH_TIMED_VENTILATION_FACTOR = 0.75  # keep shut during smog peaks, air out in clean window
ACH_SEALED_FACTOR = 0.6  # weather-stripping doors/windows
OFFICE_INDOOR_RATIO = 0.6

HOME_VOLUME_M3 = {"one_room": 40, "1bhk": 90, "2bhk": 150, "3bhk": 210, "house": 300}
BEDROOM_VOLUME_M3 = 35
SLEEP_HOURS = 8
WORK_HOURS = 8
WORK_DAYS_PER_YEAR = 220
WINTER_DAYS = 100

# CADR (clean air delivery rate) for DIY / budget options, m³/h (conservative).
DIY_FILTER_FAN_CADR = 300  # MERV-13 / HEPA-grade filter strapped to a box/table fan
BUDGET_PURIFIER_CADR = 300

# --- Indoor PM2.5 source strengths, mg emitted per day at home (indicative) ---
SOURCE_MG_PER_DAY = {
    "incense_or_coils": 60,  # a coil ≈ 75-137 cigarettes of PM (Liu et al. 2003)
    "biomass_cooking": 2000,  # traditional chulha
    "gas_frying_no_exhaust": 25,
    "coal_or_wood_heating": 1500,  # angithi / brazier indoors
    "kerosene_heating": 200,
}
KITCHEN_EXHAUST_REMAINING = 0.3  # an exhaust/chimney removes ~70% of cooking particles

# --- Commute: microenvironment factor vs. ambient, door-to-door speed, emission factors ---
# factor: in-vehicle / roadside PM2.5 relative to background (Delhi & global commuter studies)
MODE_EXPOSURE_FACTOR = {
    "walk": 1.2,
    "cycle": 1.2,
    "two_wheeler": 1.5,
    "auto_rickshaw": 1.5,
    "car": 0.7,
    "bus": 1.1,
    "metro": 0.6,
    "wfh": 0.0,
}
CAR_RECIRCULATION_FACTOR = 0.45  # windows up + AC on recirculation
MODE_SPEED_KMH = {
    "walk": 5,
    "cycle": 12,
    "two_wheeler": 25,
    "auto_rickshaw": 20,
    "car": 22,
    "bus": 15,
    "metro": 25,
    "wfh": 1,
}
ACTIVE_MODES = {"walk", "cycle"}
# Per passenger-km for shared modes, per vehicle-km otherwise (ICCT / ARAI indicative,
# PM includes non-exhaust brake/tyre/road-dust; India grid ≈ 0.71 kg CO2/kWh for metro).
MODE_CO2_G_PER_KM = {
    "walk": 0,
    "cycle": 0,
    "two_wheeler": 45,
    "auto_rickshaw": 75,
    "car": 160,
    "bus": 50,
    "metro": 25,
    "wfh": 0,
}
MODE_PM25_MG_PER_KM = {
    "walk": 0,
    "cycle": 0,
    "two_wheeler": 30,
    "auto_rickshaw": 25,
    "car": 25,
    "bus": 8,
    "metro": 1,
    "wfh": 0,
}
MASK_EFFICIENCY = {"none": 0.0, "n95": 0.7}  # fit-adjusted real-world N95 / FFP2

# --- Idling ---
IDLE_MINUTES_PER_DAY = 10
IDLE_FUEL_L_PER_H = {"car": 0.6, "two_wheeler": 0.15, "auto_rickshaw": 0.3}
PETROL_CO2_KG_PER_L = 2.31

# --- Burning: emission factors per kg burned (Wiedinmyer et al. 2014; Akagi et al. 2011) ---
WASTE_BURNED_KG_PER_WEEK = 1.0
WASTE_PM25_G_PER_KG = 10.0
WASTE_CO2_KG_PER_KG = 1.5
COAL_HEATING_KG_PER_NIGHT = 2.0
COAL_PM25_G_PER_KG = 10.0
COAL_CO2_KG_PER_KG = 2.42
KEROSENE_L_PER_NIGHT = 1.0
KEROSENE_PM25_G_PER_L = 2.0
KEROSENE_CO2_KG_PER_L = 2.5
ELECTRIC_HEATER_KWH_PER_NIGHT = 5.0
GRID_CO2_KG_PER_KWH = 0.71
BIOMASS_COOKING_KG_PER_DAY = 5.0
BIOMASS_PM25_G_PER_KG = 8.0

# --- Indicative one-time costs (INR) ---
COST_INR = {
    "n95_month": 300,
    "diy_filter_fan": 2500,
    "budget_purifier": 9000,
    "weather_strip": 600,
    "kitchen_exhaust": 1800,
    "mosquito_net": 400,
}

# =====================================================================================
# Time-resolved model (v2)
# =====================================================================================
STEP_H = 0.25  # 15-minute simulation step
SPINUP_DAYS = 2  # repeat the day so indoor levels reach a periodic steady state

# Breathing rates by person type, m³/h (US EPA Exposure Factors Handbook, ch. 6).
VENT = {
    "adult": {"sleep": 0.30, "rest": 0.50, "seated": 0.60, "active": 1.50, "exercise": 2.50},
    "child": {"sleep": 0.27, "rest": 0.40, "seated": 0.45, "active": 1.00, "exercise": 1.80},
    "elderly": {"sleep": 0.28, "rest": 0.45, "seated": 0.50, "active": 1.10, "exercise": 1.60},
}
SLEEP_START = {"adult": 22.0, "child": 21.0, "elderly": 22.0}
SLEEP_LENGTH = {"adult": 8.0, "child": 10.0, "elderly": 8.0}

SCHOOL_START, SCHOOL_END = 8.0, 14.0
SCHOOL_TRAVEL_H = 1 / 3  # 20 minutes each way
SCHOOL_TRAVEL_FACTOR = 1.2  # roadside walk / school van
SCHOOL_INDOOR_RATIO = 0.8  # classrooms are usually well ventilated

AIRING_HOURS = 0.5  # how long windows are opened wide
AIRING_ACH = 4.0  # air changes/hour with windows wide open

# When each indoor source is emitted: (start hour, duration h, share of daily mass).
SOURCE_SCHEDULE = {
    "cooking": ((7.5, 0.5, 0.3), (13.0, 0.5, 0.3), (20.0, 0.5, 0.4)),
    "incense_or_coils": ((18.5, 0.5, 0.4), (20.0, 4.0, 0.6)),
    "heating": ((19.0, 5.0, 1.0),),
}

# Sensitivity analysis: leakier / tighter homes and stronger / weaker indoor sources.
MODEL_PARAMS = {
    "low": {"penetration": 0.6, "ach_scale": 0.6, "source_scale": 0.7},
    "central": {"penetration": PENETRATION, "ach_scale": 1.0, "source_scale": 1.0},
    "high": {"penetration": 1.0, "ach_scale": 1.5, "source_scale": 1.3},
}

# Reference lines for charts
WHO_PM25_24H_GUIDELINE = 15.0
INDIA_NAAQS_PM25_24H = 60.0
