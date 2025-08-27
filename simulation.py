import math
import random
from typing import Dict, List
import numpy as np
import pandas as pd
import simpy


def generate_exponential_service_time(random_generator: random.Random, mean_service_time: float) -> float:
    """
    Generate exponential service time in minutes (minimum 1 minute).
    
    Args:
        random_generator: Random number generator instance
        mean_service_time: Average service time in minutes
        
    Returns:
        float: Service time in minutes (minimum 1.0)
    """
    if mean_service_time <= 0:
        return 0
    return max(1.0, random_generator.expovariate(1.0 / mean_service_time))


class EmergencyDepartmentSimulation:
    """
    Emergency Department simulation environment using SimPy.
    
    This class implements a discrete-event simulation of an ED with:
    - Triage assessment by nurses
    - Two-tier doctor system (Junior and Senior doctors)
    - Patient classification (senior-only vs general)
    - Priority queuing system
    - Patience modeling (LWBS - Leave Without Being Seen)
    - Utilization tracking
    - Performance metrics collection
    
    Attributes:
        config (Dict): Simulation configuration parameters
        random_generator (random.Random): Random number generator
        environment (simpy.Environment): SimPy simulation environment
        triage_nurses (simpy.Resource): Triage nurse resource
        junior_doctors (simpy.Resource): Junior doctor resource
        senior_doctors (simpy.Resource): Senior doctor resource
        senior_only_patient_queue (simpy.Store): Queue for senior-only patients
        general_patient_queue (simpy.Store): Queue for general patients
        performance_metrics (Dict): Collected simulation metrics
    """
    
    def __init__(self, simulation_config: Dict, random_seed: int = 1):
        """
        Initialize the Emergency Department simulation environment.
        
        Args:
            simulation_config: Dictionary containing simulation parameters
            random_seed: Seed for random number generation
        """
        self.config = simulation_config
        self.random_generator = random.Random(random_seed)
        
        # Create SimPy simulation environment
        self.environment = simpy.Environment()
        
        # Initialize SimPy resources for staff
        self.triage_nurses = simpy.Resource(self.environment, capacity=simulation_config["triage_n"])
        self.junior_doctors = simpy.Resource(self.environment, capacity=simulation_config["junior_n"])
        self.senior_doctors = simpy.Resource(self.environment, capacity=simulation_config["senior_n"])
        
        # Initialize patient queues
        self.senior_only_patient_queue = simpy.Store(self.environment)
        self.general_patient_queue = simpy.Store(self.environment)
        
        # Initialize performance metrics
        self.triage_wait_times = []
        self.doctor_wait_times = []
        self.senior_only_wait_times = []
        self.length_of_stay_times = []
        self.patients_left_without_being_seen = 0
        self.patients_treated = 0
        self.total_patients_arrived = 0
        
        # Initialize staff utilization tracking
        self.triage_nurse_busy_time = 0
        self.junior_doctor_busy_time = 0
        self.senior_doctor_busy_time = 0
        
        # Generate patient arrival schedule
        self.patient_arrival_schedule = self._generate_patient_arrival_schedule()
        
    def _generate_patient_arrival_schedule(self) -> List[float]:
        """
        Generate patient arrival schedule based on hourly arrival rates.
        
        Uses exponential distribution to create realistic inter-arrival times
        for each hour based on the configured arrival rates.
        
        Returns:
            List[float]: Sorted list of arrival times in minutes
        """
        arrival_times = []
        current_time = 0.0
        
        for hour_index, hourly_arrival_rate in enumerate(self.config["arrivals_per_hour"]):
            if hourly_arrival_rate > 0:
                # Generate inter-arrival times for this hour using exponential distribution
                inter_arrival_times = [
                    self.random_generator.expovariate(hourly_arrival_rate / 60.0) 
                    for _ in range(60)
                ]
                
                for inter_arrival_time in inter_arrival_times:
                    current_time += inter_arrival_time
                    # Only include arrivals within the current hour
                    if current_time < (hour_index + 1) * 60:
                        arrival_times.append(current_time)
        
        return sorted(arrival_times)
    
    def process_patient_journey(self, patient_id: int, arrival_time: float, requires_senior_doctor: bool):
        """
        Process a single patient through the complete ED journey.
        
        Patient flow: Arrival → Triage → Doctor Queue → Treatment → Discharge
        
        Args:
            patient_id: Unique identifier for the patient
            arrival_time: Time when patient arrived (minutes)
            requires_senior_doctor: Whether patient requires senior doctor only
        """
        # Record patient arrival
        self.total_patients_arrived += 1
        
        # Phase 1: Triage Assessment
        triage_start_time = self.environment.now
        with self.triage_nurses.request() as triage_request:
            yield triage_request
            triage_wait_time = self.environment.now - triage_start_time
            self.triage_wait_times.append(triage_wait_time)
            
            # Perform triage assessment
            triage_service_time = generate_exponential_service_time(
                self.random_generator, self.config["triage_mean"]
            )
            self.triage_nurse_busy_time += triage_service_time
            yield self.environment.timeout(triage_service_time)
        
        # Check if patient has exceeded patience threshold
        total_wait_time_so_far = self.environment.now - arrival_time
        if total_wait_time_so_far > self.config["patience"]:
            self.patients_left_without_being_seen += 1
            return
        
        # Phase 2: Route to appropriate doctor queue
        patient_data = {
            'patient_id': patient_id,
            'arrival_time': arrival_time,
            'queue_entry_time': self.environment.now,
            'requires_senior_doctor': requires_senior_doctor
        }
        
        if requires_senior_doctor:
            yield self.senior_only_patient_queue.put(patient_data)
        else:
            yield self.general_patient_queue.put(patient_data)
    
    def senior_doctor_service_process(self):
        """
        Senior doctor service process - serves both senior-only and general patients.
        
        Senior doctors have priority access to senior-only patients, then serve
        general patients when no senior-only patients are waiting.
        """
        while True:
            # Prioritize senior-only patients over general patients
            if len(self.senior_only_patient_queue.items) > 0:
                patient_data = yield self.senior_only_patient_queue.get()
            elif len(self.general_patient_queue.items) > 0:
                patient_data = yield self.general_patient_queue.get()
            else:
                # Wait for patients to arrive
                yield self.environment.timeout(1)
                continue
            
            # Check if patient has exceeded patience threshold
            queue_wait_time = self.environment.now - patient_data['queue_entry_time']
            if queue_wait_time > self.config["patience"]:
                self.patients_left_without_being_seen += 1
                continue
            
            # Provide doctor treatment
            treatment_time = generate_exponential_service_time(
                self.random_generator, self.config["doctor_mean"]
            )
            self.senior_doctor_busy_time += treatment_time
            yield self.environment.timeout(treatment_time)
            
            # Record performance metrics
            total_doctor_wait_time = self.environment.now - patient_data['queue_entry_time']
            self.doctor_wait_times.append(total_doctor_wait_time)
            
            if patient_data['requires_senior_doctor']:
                self.senior_only_wait_times.append(total_doctor_wait_time)
            
            total_length_of_stay = self.environment.now - patient_data['arrival_time']
            self.length_of_stay_times.append(total_length_of_stay)
            self.patients_treated += 1
    
    def junior_doctor_service_process(self):
        """
        Junior doctor service process - serves only general patients.
        
        Junior doctors can only treat general patients (not senior-only patients).
        """
        while True:
            if len(self.general_patient_queue.items) > 0:
                patient_data = yield self.general_patient_queue.get()
                
                # Check if patient has exceeded patience threshold
                queue_wait_time = self.environment.now - patient_data['queue_entry_time']
                if queue_wait_time > self.config["patience"]:
                    self.patients_left_without_being_seen += 1
                    continue
                
                # Provide doctor treatment
                treatment_time = generate_exponential_service_time(
                    self.random_generator, self.config["doctor_mean"]
                )
                self.junior_doctor_busy_time += treatment_time
                yield self.environment.timeout(treatment_time)
                
                # Record performance metrics
                total_doctor_wait_time = self.environment.now - patient_data['queue_entry_time']
                self.doctor_wait_times.append(total_doctor_wait_time)
                
                total_length_of_stay = self.environment.now - patient_data['arrival_time']
                self.length_of_stay_times.append(total_length_of_stay)
                self.patients_treated += 1
            else:
                # Wait for patients to arrive
                yield self.environment.timeout(1)
    
    def run_simulation(self) -> Dict:
        """
        Execute the complete ED simulation.
        
        Sets up all processes, generates patients, and runs the simulation
        for the specified duration. Collects and returns performance metrics.
        
        Returns:
            Dict: Complete simulation results including performance metrics
        """
        # Start all doctor service processes
        for _ in range(self.config["senior_n"]):
            self.environment.process(self.senior_doctor_service_process())
        
        for _ in range(self.config["junior_n"]):
            self.environment.process(self.junior_doctor_service_process())
        
        # Generate and start all patient processes
        for patient_index, arrival_time in enumerate(self.patient_arrival_schedule):
            requires_senior_doctor = self.random_generator.random() < self.config["senior_only_share"]
            self.environment.process(
                self.process_patient_journey(patient_index + 1, arrival_time, requires_senior_doctor)
            )
        
        # Run simulation for specified duration
        simulation_duration_minutes = self.config["hours"] * 60
        self.environment.run(until=simulation_duration_minutes)
        
        # Calculate staff utilization rates
        total_simulation_time = simulation_duration_minutes
        triage_utilization = self.triage_nurse_busy_time / (total_simulation_time * max(1, self.config["triage_n"]))
        junior_doctor_utilization = self.junior_doctor_busy_time / (total_simulation_time * max(1, self.config["junior_n"]))
        senior_doctor_utilization = self.senior_doctor_busy_time / (total_simulation_time * max(1, self.config["senior_n"]))
        
        def calculate_mean(values: List[float]) -> float:
            """Calculate mean of a list of values, returning 0.0 if list is empty."""
            return float(np.mean(values)) if len(values) else 0.0
        
        # Compile and return comprehensive results
        return {
            'patients_total': self.total_patients_arrived,
            'patients_seen': self.patients_treated,
            'lwbs': self.patients_left_without_being_seen,
            'avg_wait_doctor': calculate_mean(self.doctor_wait_times),
            'avg_wait_doctor_senior_only': calculate_mean(self.senior_only_wait_times),
            'avg_los': calculate_mean(self.length_of_stay_times),
            'util_triage': triage_utilization,
            'util_junior': junior_doctor_utilization,
            'util_senior': senior_doctor_utilization,
        }


def simulate_ed_two_classes(simulation_config: Dict, random_seed: int = 1) -> Dict:
    """
    Simulate Emergency Department with two-tier doctor system using SimPy.
    
    This is the main entry point for running ED simulations. It creates
    an ED simulation environment and executes the complete simulation.
    
    Args:
        simulation_config: Dictionary containing all simulation parameters
        random_seed: Seed for reproducible random number generation
        
    Returns:
        Dict: Complete simulation results with performance metrics
    """
    ed_simulation = EmergencyDepartmentSimulation(simulation_config, random_seed)
    return ed_simulation.run_simulation()


def parse_arrivals(arrival_csv_string: str, simulation_hours: int, volume_multiplier: float) -> List[float]:
    """
    Parse arrival profile from comma-separated string.
    
    Converts a CSV string of hourly arrival rates into a list of rates,
    handling cases where the CSV is shorter than the simulation duration.
    
    Args:
        arrival_csv_string: Comma-separated string of hourly arrival rates
        simulation_hours: Total simulation duration in hours
        volume_multiplier: Scaling factor for arrival rates
        
    Returns:
        List[float]: List of arrival rates for each hour
    """
    arrival_rates = [float(rate.strip()) for rate in arrival_csv_string.split(",") if rate.strip()]
    
    # Extend the list if it's shorter than simulation duration
    if len(arrival_rates) < simulation_hours:
        arrival_rates = (arrival_rates * (simulation_hours // len(arrival_rates) + 1))[:simulation_hours]
    
    # Apply volume multiplier and return rates for simulation duration
    return [rate * volume_multiplier for rate in arrival_rates[:simulation_hours]]


def run_simulation_with_replications(simulation_config: Dict, number_of_replications: int, 
                                   starting_seed: int, junior_doctor_cost: float, 
                                   senior_doctor_cost: float) -> Dict:
    """
    Run simulation with multiple replications for statistical confidence.
    
    Executes the simulation multiple times with different random seeds
    and returns aggregated results for statistical analysis.
    
    Args:
        simulation_config: Dictionary containing simulation parameters
        number_of_replications: Number of simulation runs to perform
        starting_seed: Initial seed for random number generation
        junior_doctor_cost: Cost per shift for junior doctors
        senior_doctor_cost: Cost per shift for senior doctors
        
    Returns:
        Dict: Aggregated results from all replications
    """
    # Run multiple simulation replications
    replication_results = [
        simulate_ed_two_classes(simulation_config, random_seed=starting_seed + replication_index)
        for replication_index in range(int(number_of_replications))
    ]
    
    # Aggregate results using mean values
    aggregated_results = pd.DataFrame(replication_results).mean(numeric_only=True).to_dict()
    
    # Calculate total doctor staffing cost
    aggregated_results["doctor_cost_total"] = (
        simulation_config["junior_n"] * junior_doctor_cost + 
        simulation_config["senior_n"] * senior_doctor_cost
    )
    
    return aggregated_results


def get_default_scenarios() -> List[Dict]:
    """
    Get default simulation scenarios for comparison.
    
    Returns a list of predefined staffing configurations to compare
    different ED operational strategies.
    
    Returns:
        List[Dict]: List of scenario configurations
    """
    return [
        {
            "name": "Baseline (3 Jr, 1 Sr, triage 1)", 
            "triage_n": 1, 
            "junior_n": 3, 
            "senior_n": 1
        },
        {
            "name": "Alt +1 Junior (4 Jr, 1 Sr, triage 1)", 
            "triage_n": 1, 
            "junior_n": 4, 
            "senior_n": 1
        },
        {
            "name": "Alt +1 Senior (3 Jr, 2 Sr, triage 1)", 
            "triage_n": 1, 
            "junior_n": 3, 
            "senior_n": 2
        },
    ] 