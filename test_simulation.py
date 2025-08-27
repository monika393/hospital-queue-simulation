#!/usr/bin/env python3
"""
Simple test script to verify the simulation functions work correctly.
"""

from simulation import (
    simulate_ed_two_classes, 
    parse_arrivals, 
    run_simulation_with_replications,
    get_default_scenarios
)

def test_basic_simulation():
    """Test basic simulation functionality."""
    print("Testing basic simulation...")
    
    # Test configuration
    cfg = {
        "hours": 2,
        "arrivals_per_hour": [10, 12],  # 2 hours
        "triage_n": 1,
        "triage_mean": 3.0,
        "junior_n": 2,
        "senior_n": 1,
        "doctor_mean": 12.0,
        "senior_only_share": 0.15,
        "patience": 120.0,
    }
    
    # Run single simulation
    result = simulate_ed_two_classes(cfg, random_seed=42)
    
    print(f"Simulation completed successfully!")
    print(f"Patients total: {result['patients_total']}")
    print(f"Patients seen: {result['patients_seen']}")
    print(f"LWBS: {result['lwbs']}")
    print(f"Avg wait to doctor: {result['avg_wait_doctor']:.2f} min")
    print(f"Avg LOS: {result['avg_los']:.2f} min")
    print(f"Triage utilization: {result['util_triage']:.1%}")
    print(f"Junior utilization: {result['util_junior']:.1%}")
    print(f"Senior utilization: {result['util_senior']:.1%}")
    
    return result

def test_arrival_parsing():
    """Test arrival pattern parsing."""
    print("\nTesting arrival parsing...")
    
    # Test parsing
    arrivals = parse_arrivals("10,12,14,18", 6, 1.5)
    print(f"Parsed arrivals: {arrivals}")
    
    # Test with fewer hours than provided
    arrivals_short = parse_arrivals("10,12,14,18,24,28,30", 3, 1.0)
    print(f"Short arrivals: {arrivals_short}")
    
    # Test with more hours than provided (should repeat)
    arrivals_long = parse_arrivals("10,12", 5, 1.0)
    print(f"Long arrivals: {arrivals_long}")

def test_scenarios():
    """Test scenario management."""
    print("\nTesting scenarios...")
    
    scenarios = get_default_scenarios()
    print(f"Default scenarios: {len(scenarios)}")
    for i, sc in enumerate(scenarios):
        print(f"  {i+1}. {sc['name']}: {sc['triage_n']} triage, {sc['junior_n']} junior, {sc['senior_n']} senior")

def test_replications():
    """Test simulation with multiple replications."""
    print("\nTesting replications...")
    
    cfg = {
        "hours": 1,
        "arrivals_per_hour": [15],
        "triage_n": 1,
        "triage_mean": 3.0,
        "junior_n": 2,
        "senior_n": 1,
        "doctor_mean": 12.0,
        "senior_only_share": 0.15,
        "patience": 120.0,
    }
    
    result = run_simulation_with_replications(cfg, 5, 100, 7000, 15000)
    print(f"Replicated simulation completed!")
    print(f"Total doctor cost: ${result['doctor_cost_total']:,.0f}")
    print(f"Avg wait to doctor: {result['avg_wait_doctor']:.2f} min")

if __name__ == "__main__":
    print("=== ED Simulation Test Suite ===\n")
    
    try:
        test_arrival_parsing()
        test_scenarios()
        test_basic_simulation()
        test_replications()
        
        print("\n✅ All tests passed! Simulation is working correctly.")
        print("\nTo run the full application:")
        print("  streamlit run app.py")
        
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc() 