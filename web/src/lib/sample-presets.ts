export interface ChatStarter {
  label: string;
  tool: string;
  prompt: string;
}

export const CHAT_STARTERS: ChatStarter[] = [
  {
    label: "UAE Scope 2 Emissions",
    tool: "GHG Accounting",
    prompt:
      "Calculate Scope 2 emissions for 120 MWh of purchased grid electricity in Dubai for 2024 using IEA emission factors.",
  },
  {
    label: "Regulatory Radar (CBAM + UAE)",
    tool: "Climate Risk",
    prompt:
      "Screen our listed aluminium smelting business operating in UAE and exporting primary aluminium to the EU (85,000 tCO2e/yr) for climate regulatory exposure.",
  },
  {
    label: "Steel Material Substitutes",
    tool: "Sustainable Materials",
    prompt:
      "Suggest lower-carbon alternatives for 1,500 tonnes/year of primary structural steel ($2M annual spend) in the UAE with under 10% cost premium.",
  },
  {
    label: "List GE³S Platform Agents",
    tool: "GE³S AI",
    prompt: "Which sustainability agents are available across the five GE3S tools?",
  },
];

export const AGENT_SAMPLE_PAYLOADS: Record<string, Record<string, unknown>> = {
  "ghg.emission_factor_selector": {
    activity_description: "Purchased electricity for Dubai logistics hub",
    fuel_type: "grid_electricity",
    region: "Dubai",
    year: 2024,
    quantity: 120,
    unit: "MWh",
    preferred_source: "IEA",
    scope_hint: "Scope 2",
  },
  "ghg.report_narrative": {
    organization_label: "Client Logistics Group A",
    reporting_year: 2024,
    base_year: 2022,
    scope_1_tco2e: 420.5,
    scope_2_tco2e: 310.0,
    scope_3_tco2e: 269.5,
    prior_year_total_tco2e: 1100.0,
    target_reduction_pct: 15.0,
    audience: "executive",
    sections: ["executive_summary", "scope_1_analysis", "scope_2_analysis"],
    breakdowns: [
      { category: "Mobile Fleet Diesel", scope: "Scope 1", tco2e: 350.0, yoy_change_pct: -6.5 },
      { category: "Warehouse Electricity", scope: "Scope 2", tco2e: 310.0, yoy_change_pct: -11.2 },
    ],
  },
  "sdm.data_normalisation": {
    records: [
      {
        "Site Code": "DXB-WH-01",
        "Billing Month": "Jan 2024",
        "Utility Metric": "Grid Power",
        Consumption: 12.5,
        Units: "Megawatt-hours",
        Location: "Dubai, UAE",
      },
      {
        "Site Code": "DXB-WH-01",
        "Billing Month": "Feb 2024",
        "Utility Metric": "Grid Power",
        Consumption: 14.0,
        Units: "Megawatt-hours",
        Location: "Dubai, UAE",
      },
    ],
  },
  "sdm.data_validation": {
    records: [
      { facility_id: "DXB-01", period: "2024-01", kpi_name: "grid_electricity", value: 10000, unit: "kwh" },
      { facility_id: "DXB-01", period: "2024-02", kpi_name: "grid_electricity", value: 10500, unit: "kwh" },
      { facility_id: "DXB-01", period: "2024-01", kpi_name: "grid_electricity", value: 10000, unit: "kwh" },
      { facility_id: "DXB-02", period: "", kpi_name: "diesel", value: -50, unit: "litre" },
    ],
  },
  "esg.gap_analysis": {
    organization_label: "Client Industrial Group B",
    reporting_year: 2024,
    industry_sector: "Logistics & Warehousing",
    frameworks: ["GRI", "ESRS"],
    pillars: ["Environmental"],
    client_responses: [
      {
        topic: "Direct Scope 1 GHG Emissions",
        disclosure_code_hint: "GRI 305-1",
        response_text:
          "Gross Scope 1 emissions in 2024 were 420.5 tCO2e covering CO2, CH4, and N2O under operational control, 2022 base year, IPCC 2019 factors.",
        evidence_refs: ["ghg_inventory_2024.xlsx"],
      },
    ],
  },
  "esg.scoring_justification": {
    organization_label: "Client Industrial Group B",
    reporting_year: 2024,
    scores: [
      {
        criterion_id: "ENV-CARBON-01",
        pillar: "Environmental",
        criterion_name: "GHG Inventory & Reduction Trajectory",
        score: 78,
        weight_pct: 60,
        evidence: [
          {
            evidence_id: "EV-GHG-01",
            document_name: "verified_ghg_inventory_2024.pdf",
            excerpt: "Scope 1 and location-based Scope 2 verified; emissions fell 9.1% YoY.",
          },
        ],
      },
    ],
  },
  "climate.risk_scenario": {
    organization_label: "Client Logistics & Metals Corp",
    scenarios: ["SSP2-4.5", "SSP5-8.5"],
    time_horizons: [2050],
    assets: [
      {
        asset_id: "UAE-PORT-01",
        asset_type: "coastal_port_terminal",
        region: "UAE",
        coastal: true,
        water_intensive: false,
        annual_tco2e: 12500,
      },
    ],
  },
  "climate.regulatory_radar": {
    client_profile: {
      organization_label: "Client Gulf Metals D",
      operating_regions: ["UAE"],
      export_markets: ["EU"],
      industry_sector: "Metals & Aluminium Smelting",
      product_categories: ["primary aluminium"],
      annual_tco2e: 85000,
      listed_entity: true,
    },
  },
  "materials.supplier_screening": {
    organization_label: "Client Procurement Group E",
    suppliers: [
      {
        supplier_id: "SUP-CLEAN-01",
        supplier_label: "GreenAlloy Manufacturing",
        country: "UAE",
        spend_category: "virgin_aluminium",
        certifications: ["ISO 14001", "ASI Performance Standard"],
        emissions_intensity_kg_co2e_per_usd: 0.65,
        safety_incidents_12m: 0,
      },
      {
        supplier_id: "SUP-RISK-02",
        supplier_label: "HeavySmelt Foundry Co",
        country: "IN",
        spend_category: "structural_steel",
        certifications: [],
        expired_certifications: ["ISO 14001"],
        emissions_intensity_kg_co2e_per_usd: 2.9,
        safety_incidents_12m: 5,
        regulatory_sanctions: ["2024 Environmental Discharge Fine"],
      },
    ],
  },
  "materials.substitution_recommender": {
    spend_category: "structural_steel",
    current_material: "Primary BF-BOF Structural Steel",
    region: "UAE",
    annual_spend_usd: 2000000,
    annual_mass_tonnes: 1500,
    max_cost_premium_pct: 10,
    top_k: 2,
  },
};

export const PIPELINE_CLEAN_PRESET = {
  organization_label: "Client Gulf Logistics A",
  reporting_year: 2024,
  audience: "executive" as const,
  records: [
    {
      "Site Code": "DXB-WH-01",
      "Billing Month": "Jan 2024",
      "Utility Metric": "Grid Power",
      Consumption: 12.5,
      Units: "Megawatt-hours",
      Location: "Dubai, UAE",
    },
    {
      "Site Code": "DXB-WH-01",
      "Billing Month": "Feb 2024",
      "Utility Metric": "Grid Power",
      Consumption: 14.0,
      Units: "Megawatt-hours",
      Location: "Dubai, UAE",
    },
  ],
};

export const PIPELINE_DIRTY_PRESET = {
  organization_label: "Client Gulf Logistics A",
  reporting_year: 2024,
  audience: "executive" as const,
  records: [
    {
      "Site Code": "DXB-WH-01",
      "Billing Month": "Jan 2024",
      "Utility Metric": "Grid Power",
      Consumption: 12.5,
      Units: "Megawatt-hours",
      Location: "Dubai, UAE",
    },
    {
      "Site Code": "DXB-WH-01",
      "Billing Month": "Jan 2024",
      "Utility Metric": "Grid Power",
      Consumption: -5.0,
      Units: "Megawatt-hours",
      Location: "Dubai, UAE",
    },
  ],
};
