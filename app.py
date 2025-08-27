import streamlit as st
import altair as alt
import pandas as pd
from simulation import (
    parse_arrivals, 
    run_simulation_with_replications, 
    get_default_scenarios
)


def main():
    st.set_page_config(page_title="ED Queue Simulation (Junior/Senior Doctors)", layout="wide")

    st.title("Emergency Department Queue Simulation")
    st.caption("Discrete-event simulation of ED operations with triage and two-tier doctor staffing (Junior/Senior doctors)")

    with st.expander("What this simulation does", expanded=True):
        st.markdown(
            """
            ### **Simulation Overview**
            This tool simulates an Emergency Department (ED) with the following flow:
            
            **Patient Journey:**
            1. **Arrivals** → Time-varying patient arrivals by hour
            2. **Triage** → Initial assessment by triage nurses
            3. **Routing** → Patients classified as "senior-only" or "general"
            4. **Doctor Queues** → Separate queues for different patient types
            5. **Treatment** → Service by Junior or Senior doctors
            6. **Discharge** → Patients leave after treatment
            
            **Key Features:**
            - **Two-tier staffing**: Junior and Senior doctors with different capabilities
            - **Patient classification**: Configurable percentage requiring Senior doctors only
            - **Queue management**: Multiple queues with priority rules
            - **Patience modeling**: Patients leave without being seen (LWBS) if they wait too long
            - **Cost analysis**: Doctor staffing costs and scenario comparison
            - **Statistical analysis**: Multiple replications for confidence intervals
            """
        )

    # ---- Sidebar: global parameters ----
    st.sidebar.header("Simulation Parameters")
    
    st.sidebar.subheader("Time Settings")
    hours = st.sidebar.number_input(
        "Simulation Horizon (hours)", 
        min_value=1, 
        max_value=24, 
        value=12, 
        step=1,
        help="Total simulation duration in hours"
    )
    
    st.sidebar.subheader("Patient Arrivals")
    arrivals_csv = st.sidebar.text_input(
        "Arrivals per hour (comma-separated)", 
        value="10,12,14,18,24,28,30,28,24,20,16,12",
        help="Enter arrival rates for each hour, separated by commas. Example: 10,12,14 means 10 patients in hour 1, 12 in hour 2, etc."
    )
    arrival_scale = st.sidebar.slider(
        "Arrival Volume Multiplier", 
        0.5, 2.0, 1.0, 0.01,
        help="Scale factor to adjust overall patient volume (0.5 = half volume, 2.0 = double volume)"
    )
    
    st.sidebar.subheader("Service Times")
    triage_mean = st.sidebar.number_input(
        "Triage Assessment Time (minutes)", 
        0.1, 30.0, 3.0, 0.1,
        help="Average time for triage nurses to assess a patient"
    )
    doctor_mean = st.sidebar.number_input(
        "Doctor Treatment Time (minutes)", 
        1.0, 60.0, 12.0, 0.5,
        help="Average time for doctors to treat a patient"
    )
    
    st.sidebar.subheader("Patient Classification")
    senior_only_share = st.sidebar.slider(
        "Patients Requiring Senior Doctor (%)", 
        0.0, 0.9, 0.15, 0.01,
        help="Percentage of patients who can only be treated by Senior doctors"
    )
    
    st.sidebar.subheader("Patient Patience")
    patience = st.sidebar.number_input(
        "Maximum Wait Time (minutes)", 
        10.0, 300.0, 120.0, 5.0,
        help="Time limit before patients leave without being seen (LWBS)"
    )
    
    st.sidebar.subheader("Statistical Settings")
    replications = st.sidebar.number_input(
        "Number of Replications", 
        1, 200, 20, 1,
        help="Number of simulation runs for statistical confidence (higher = more accurate but slower)"
    )
    seed0 = st.sidebar.number_input(
        "Random Seed", 
        1, 99999, 100, 1,
        help="Starting seed for random number generation (same seed = same results)"
    )

    st.sidebar.markdown("---")
    st.sidebar.subheader("Cost Settings")
    st.sidebar.caption("Cost per 12-hour shift")
    junior_cost = st.sidebar.number_input(
        "Junior Doctor Cost ($)", 
        0, 100000, 7000, 500,
        help="Cost per 12-hour shift for Junior doctors"
    )
    senior_cost = st.sidebar.number_input(
        "Senior Doctor Cost ($)", 
        0, 100000, 15000, 500,
        help="Cost per 12-hour shift for Senior doctors"
    )

    # Parse arrivals profile
    arrivals_profile = parse_arrivals(arrivals_csv, hours, arrival_scale)

    # ---- Scenarios management ----
    st.header("Staffing Scenarios")
    st.markdown("Define different staffing configurations to compare their performance.")

    if "scenarios" not in st.session_state:
        st.session_state.scenarios = get_default_scenarios()

    with st.form("add_scenario"):
        st.subheader("Add New Scenario")
        cols = st.columns(4)
        with cols[0]:
            sc_name = st.text_input("Scenario Name", "Custom scenario", help="Give your scenario a descriptive name")
        with cols[1]:
            sc_triage = st.number_input("Triage Bays", 0, 10, 1, 1, key="triage_add", help="Number of triage assessment stations")
        with cols[2]:
            sc_jr = st.number_input("Junior Doctors", 0, 25, 3, 1, key="jr_add", help="Number of Junior doctors on shift")
        with cols[3]:
            sc_sr = st.number_input("Senior Doctors", 0, 25, 1, 1, key="sr_add", help="Number of Senior doctors on shift")
        add_btn = st.form_submit_button("Add Scenario")
        if add_btn:
            st.session_state.scenarios.append(
                {"name": sc_name, "triage_n": int(sc_triage), "junior_n": int(sc_jr), "senior_n": int(sc_sr)}
            )

    # editable table
    st.subheader("Current Scenarios")
    st.caption("You can edit scenarios directly in the table below. Click on any cell to modify values.")
    df_sc = pd.DataFrame(st.session_state.scenarios)
    edited = st.data_editor(df_sc, num_rows="dynamic")
    st.session_state.scenarios = edited.to_dict(orient="records")

    # ---- Run simulation ----
    st.header("Run Simulation")
    st.markdown("Click the button below to run the simulation with all defined scenarios.")
    
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        run = st.button("Run Simulation", type="primary", use_container_width=True)
    
    if run:
        with st.spinner("Running simulation... This may take a few moments."):
            results = []
            for sc in st.session_state.scenarios:
                cfg = dict(
                    hours=hours,
                    arrivals_per_hour=arrivals_profile,
                    triage_n=int(sc["triage_n"]),
                    triage_mean=triage_mean,
                    junior_n=int(sc["junior_n"]),
                    senior_n=int(sc["senior_n"]),
                    doctor_mean=doctor_mean,
                    senior_only_share=senior_only_share,
                    patience=patience,
                )
                agg = run_simulation_with_replications(cfg, replications, seed0, junior_cost, senior_cost)
                agg["scenario"] = sc["name"]
                results.append(agg)

        res = pd.DataFrame(results)
        # deltas vs first scenario
        base_wait = res.loc[0, "avg_wait_doctor"]
        base_cost = res.loc[0, "doctor_cost_total"]
        res["delta_wait_min"] = (res["avg_wait_doctor"] - base_wait).round(2)
        res["delta_cost_$"] = (res["doctor_cost_total"] - base_cost).round(0)

        # round & pretty
        for c in ["avg_wait_doctor", "avg_wait_doctor_senior_only", "avg_los"]:
            if c in res:
                res[c] = res[c].round(2)
        for c in ["util_triage", "util_junior", "util_senior"]:
            if c in res:
                res[c] = (res[c] * 100).round(1)

        st.success("Simulation completed successfully!")
        
        # Results overview
        st.header("Simulation Results")
        st.markdown("Detailed performance metrics for each staffing scenario.")
        
        st.subheader("Results Summary Table")
        st.caption("Key performance indicators for each scenario")
        st.dataframe(
            res[
                [
                    "scenario",
                    "patients_total",
                    "patients_seen",
                    "lwbs",
                    "avg_wait_doctor",
                    "avg_wait_doctor_senior_only",
                    "avg_los",
                    "util_triage",
                    "util_junior",
                    "util_senior",
                    "doctor_cost_total",
                    "delta_cost_$",
                    "delta_wait_min",
                ]
            ],
            use_container_width=True,
        )

        st.subheader("Simulation Results - Wait Time & Cost Analysis")

        # Create two columns for side-by-side charts
        col1, col2 = st.columns(2)

        with col1:
            st.markdown("### Wait Time Analysis")
            st.caption("Comparison of wait times across different scenarios")
            
            # Create combined wait time data for grouped bar chart
            wait_data = []
            for _, row in res.iterrows():
                wait_data.extend([
                    {"scenario": row["scenario"], "patient_type": "All Patients", "wait_time": row["avg_wait_doctor"]},
                    {"scenario": row["scenario"], "patient_type": "Senior-Only Patients", "wait_time": row["avg_wait_doctor_senior_only"]}
                ])
            
            wait_df = pd.DataFrame(wait_data)
            
            # Combined wait time chart with both patient types
            chart_wait_combined = (
                alt.Chart(wait_df)
                .mark_bar()
                .encode(
                    x=alt.X("scenario:N", sort=None, title="Scenario"),
                    y=alt.Y("wait_time:Q", title="Wait Time (minutes)"),
                    color=alt.Color("patient_type:N", title="Patient Type"),
                    tooltip=[
                        alt.Tooltip("scenario", title="Scenario"),
                        alt.Tooltip("patient_type", title="Patient Type"),
                        alt.Tooltip("wait_time", title="Wait time (min)", format=".2f"),
                        alt.Tooltip("wait_time", title="Wait time (hrs)", format=".2f", aggregate="mean"),
                    ],
                )
                .properties(height=350, title="Wait Time Comparison: All Patients vs Senior-Only")
            )
            st.altair_chart(chart_wait_combined, use_container_width=True)

            # Wait time summary table
            st.markdown("#### Wait Time Summary")
            st.caption("Detailed wait time metrics in minutes and hours")
            wait_summary = res[['scenario', 'avg_wait_doctor', 'avg_wait_doctor_senior_only']].copy()
            wait_summary['avg_wait_doctor_hrs'] = (wait_summary['avg_wait_doctor'] / 60).round(2)
            wait_summary['avg_wait_doctor_senior_only_hrs'] = (wait_summary['avg_wait_doctor_senior_only'] / 60).round(2)
            wait_summary.columns = ['Scenario', 'Wait Time (min)', 'Senior-Only Wait (min)', 'Wait Time (hrs)', 'Senior-Only Wait (hrs)']
            st.dataframe(wait_summary, use_container_width=True)

        with col2:
            st.markdown("### Cost Analysis")
            st.caption("Staffing costs and cost comparisons across scenarios")
            
            # Total cost chart
            chart_total_cost = (
                alt.Chart(res)
                .mark_bar(color='#2ca02c')
                .encode(
                    x=alt.X("scenario:N", sort=None, title="Scenario"),
                    y=alt.Y("doctor_cost_total:Q", title="Total Cost ($)"),
                    tooltip=[
                        alt.Tooltip("scenario", title="Scenario"),
                        alt.Tooltip("doctor_cost_total", title="Total cost ($)", format=",.0f"),
                    ],
                )
                .properties(height=300, title="Total Doctor Staffing Cost")
            )
            st.altair_chart(chart_total_cost, use_container_width=True)

            # Cost delta vs baseline
            chart_cost_delta = (
                alt.Chart(res)
                .mark_bar(color='#d62728')
                .encode(
                    x=alt.X("scenario:N", sort=None, title="Scenario"),
                    y=alt.Y("delta_cost_$:Q", title="Cost Difference vs Baseline ($)"),
                    tooltip=[
                        alt.Tooltip("scenario", title="Scenario"),
                        alt.Tooltip("delta_cost_$", title="Δ vs baseline ($)", format=",.0f"),
                        alt.Tooltip("doctor_cost_total", title="Total cost ($)", format=",.0f"),
                    ],
                )
                .properties(height=250, title="Cost Difference vs Baseline Scenario")
            )
            st.altair_chart(chart_cost_delta, use_container_width=True)

        # Combined efficiency chart (wait time vs cost)
        st.markdown("### Efficiency Analysis: Wait Time vs Cost")
        st.caption("Scatter plot showing the trade-off between wait times and costs. Points closer to the bottom-left represent better efficiency.")
        
        # Create efficiency scatter plot with labels and colors
        chart_efficiency = (
            alt.Chart(res)
            .mark_circle(size=120, stroke='black', strokeWidth=1)
            .encode(
                x=alt.X("avg_wait_doctor:Q", title="Average Wait Time (minutes)", scale=alt.Scale(zero=False)),
                y=alt.Y("doctor_cost_total:Q", title="Total Cost ($)", scale=alt.Scale(zero=False)),
                color=alt.Color("scenario:N", title="Scenario", scale=alt.Scale(scheme='category10')),
                tooltip=[
                    alt.Tooltip("scenario", title="Scenario"),
                    alt.Tooltip("avg_wait_doctor", title="Wait time (min)", format=".2f"),
                    alt.Tooltip("doctor_cost_total", title="Total cost ($)", format=",.0f"),
                    alt.Tooltip("delta_wait_min", title="Δ Wait vs baseline (min)", format=".2f"),
                    alt.Tooltip("delta_cost_$", title="Δ Cost vs baseline ($)", format=",.0f"),
                ],
            )
            .properties(height=400, title="Efficiency Frontier: Wait Time vs Cost")
        )
        
        # Add text labels for scenarios
        text_labels = (
            alt.Chart(res)
            .mark_text(align='left', baseline='middle', dx=10, fontSize=12, fontWeight='bold')
            .encode(
                x=alt.X("avg_wait_doctor:Q"),
                y=alt.Y("doctor_cost_total:Q"),
                text=alt.Text("scenario:N"),
                color=alt.Color("scenario:N", scale=alt.Scale(scheme='category10')),
            )
        )
        
        # Combine scatter plot with labels
        final_efficiency_chart = alt.layer(chart_efficiency, text_labels)
        st.altair_chart(final_efficiency_chart, use_container_width=True)
        
        # Add explanation
        st.info("Chart Interpretation: Blue bars show wait time (left axis), red line shows cost (right axis). Lower left = better efficiency (low wait, low cost).")
        
        # Summary table for cost and wait time
        st.markdown("#### Cost & Wait Time Summary")
        st.caption("Comprehensive comparison of key metrics across all scenarios")
        summary_data = res[['scenario', 'avg_wait_doctor', 'doctor_cost_total', 'delta_wait_min', 'delta_cost_$']].copy()
        summary_data['wait_time_hrs'] = (summary_data['avg_wait_doctor'] / 60).round(2)
        summary_data['cost_thousands'] = (summary_data['doctor_cost_total'] / 1000).round(1)
        summary_data.columns = [
            'Scenario', 
            'Wait Time (min)', 
            'Total Cost ($)', 
            'Δ Wait vs Base (min)', 
            'Δ Cost vs Base ($)',
            'Wait Time (hrs)',
            'Cost (thousands $)'
        ]
        st.dataframe(summary_data, use_container_width=True)

        
        # Summary metrics in a nice format
        st.markdown("### Key Performance Indicators")
        st.caption("Quick overview of the best performing scenarios across different metrics")
        
        # Create summary cards
        summary_cols = st.columns(4)
        
        with summary_cols[0]:
            best_wait_scenario = res.loc[res['avg_wait_doctor'].idxmin(), 'scenario']
            best_wait_time = res['avg_wait_doctor'].min()
            st.metric(
                label="Best Wait Time",
                value=f"{best_wait_time:.1f} min",
                delta=f"Scenario: {best_wait_scenario}",
                help="Scenario with the lowest average wait time to see a doctor"
            )
        
        with summary_cols[1]:
            lowest_cost_scenario = res.loc[res['doctor_cost_total'].idxmin(), 'scenario']
            lowest_cost = res['doctor_cost_total'].min()
            st.metric(
                label="Lowest Cost",
                value=f"${lowest_cost:,.0f}",
                delta=f"Scenario: {lowest_cost_scenario}",
                help="Scenario with the lowest total staffing cost"
            )
        
        with summary_cols[2]:
            best_efficiency_idx = (res['avg_wait_doctor'] / res['doctor_cost_total']).idxmin()
            best_efficiency_scenario = res.loc[best_efficiency_idx, 'scenario']
            efficiency_ratio = res.loc[best_efficiency_idx, 'avg_wait_doctor'] / res.loc[best_efficiency_idx, 'doctor_cost_total']
            st.metric(
                label="Best Efficiency",
                value=f"{efficiency_ratio:.4f}",
                delta=f"Wait/Cost ratio: {best_efficiency_scenario}",
                help="Scenario with the best wait-time-to-cost ratio (lower is better)"
            )
        
        with summary_cols[3]:
            total_patients = res['patients_total'].sum()
            total_lwbs = res['lwbs'].sum()
            lwbs_rate = (total_lwbs / total_patients * 100) if total_patients > 0 else 0
            st.metric(
                label="LWBS Rate",
                value=f"{lwbs_rate:.1f}%",
                delta=f"{total_lwbs} of {total_patients} patients",
                help="Overall rate of patients who left without being seen"
            )

        st.download_button(
            "Download Results (CSV)",
            res.to_csv(index=False).encode("utf-8"),
            "ed_simulation_results.csv",
            "text/csv",
            help="Download all simulation results as a CSV file for further analysis"
        )
    else:
        st.info("Ready to Run: Set your parameters in the sidebar, configure scenarios above, then click 'Run Simulation' to generate results.")


if __name__ == "__main__":
    main() 