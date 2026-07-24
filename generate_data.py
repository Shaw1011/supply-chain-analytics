import pandas as pd
import numpy as np
import random
from datetime import datetime, timedelta

def generate_data(num_records=50000):
    np.random.seed(42)
    random.seed(42)

    # 1. Product & Category Setup
    categories = ['Electronics', 'Fashion', 'Home & Garden', 'Sports', 'Beauty', 'Toys']
    products = {
        'Electronics': ['Smartphone', 'Laptop', 'Headphones', 'Smartwatch', 'Tablet', 'Monitor'],
        'Fashion': ['T-Shirt', 'Jeans', 'Sneakers', 'Jacket', 'Dress', 'Handbag'],
        'Home & Garden': ['Plant Pot', 'Lamp', 'Chair', 'Desk', 'Cushion', 'Rug'],
        'Sports': ['Yoga Mat', 'Dumbbells', 'Running Shoes', 'Bicycle', 'Tennis Racket'],
        'Beauty': ['Lipstick', 'Foundation', 'Perfume', 'Skincare Set', 'Hair Dryer'],
        'Toys': ['Action Figure', 'Board Game', 'Doll', 'Puzzle', 'Lego Set']
    }
    
    product_ids = {cat: [f"PROD-{cat[:3].upper()}-{i:03d}" for i in range(len(prods))] for cat, prods in products.items()}
    
    suppliers = [f"Supplier_{chr(65+i)}" for i in range(10)] # Supplier_A to Supplier_J
    warehouses = ['North', 'South', 'East', 'West', 'Central']
    
    # Customer Data
    segments = ['Consumer', 'Corporate', 'Home Office']
    regions = ['North', 'South', 'East', 'West', 'Central']
    cities = {
        'North': ['New York', 'Boston', 'Philadelphia'],
        'South': ['Miami', 'Atlanta', 'Houston'],
        'East': ['Washington', 'Charlotte', 'Orlando'],
        'West': ['Los Angeles', 'Seattle', 'San Francisco'],
        'Central': ['Chicago', 'Detroit', 'St. Louis']
    }
    
    # Order Details
    priorities = ['Critical', 'High', 'Medium', 'Low']
    ship_modes = ['Standard Class', 'Second Class', 'First Class', 'Same Day']
    payment_methods = ['Credit Card', 'PayPal', 'Debit Card', 'COD']

    data = []
    
    start_date = datetime(2023, 1, 1)
    end_date = datetime(2024, 12, 31)
    
    print(f"Generating {num_records} records...")
    
    for i in range(num_records):
        # Product Info
        category = random.choice(categories)
        product_name = random.choice(products[category])
        product_id = product_ids[category][products[category].index(product_name)]
        
        # Customer Info
        cust_id = f"CUST-{random.randint(1000, 9999)}"
        segment = random.choice(segments)
        region = random.choice(regions)
        city = random.choice(cities[region])
        state = "USA" # Simplified
        
        # Order Dates
        order_date = start_date + timedelta(days=random.randint(0, (end_date - start_date).days))
        
        # Logistics (Moved Up for Causal Logic)
        supplier = random.choice(suppliers)
        warehouse = random.choice(warehouses)
        priority = random.choice(priorities)
        ship_mode = random.choice(ship_modes)
        payment = random.choice(payment_methods)

        # Lead Time & Delays Simulation (Refined for Realism)
        # 1. Processing Time (0-2 days)
        processing_time = random.randint(0, 2)
        ship_date = order_date + timedelta(days=processing_time)
        
        # 2. Transit Time (1-10 days depending on Ship Mode roughly)
        transit_time = random.randint(1, 10)
        
        # 3. Estimated Lead Time (What the customer is promised)
        estimated_lead_time = processing_time + transit_time
        estimated_delivery_date = order_date + timedelta(days=estimated_lead_time)
        
        # 4. Actual Delivery (Real World Chaos with CAUSALITY)
        # Base delay probability
        delay_prob = 0.05
        
        # Causal Factors (So ML can learn!)
        if supplier == 'Supplier_C': delay_prob += 0.50  # Unreliable supplier
        if ship_mode == 'Standard Class': delay_prob += 0.15 # Slower shipping risks
        if region == 'West': delay_prob += 0.10 # Regional logistics issue
        if priority == 'Critical': delay_prob -= 0.05 # Priority handling
        
        is_delayed = random.random() < delay_prob 
        delay_days = random.randint(1, 4) if is_delayed else 0
        
        # If delayed, it arrives AFTER expected date.
        actual_lead_time = estimated_lead_time + delay_days
        delivery_date = order_date + timedelta(days=actual_lead_time)
        
        # Order Financials
        quantity = random.randint(1, 50)
        unit_price = round(random.uniform(10, 1000), 2)
        if category == 'Electronics': unit_price *= 2
        
        discount = round(random.uniform(0, 0.3), 2) if random.random() < 0.2 else 0
        shipping_cost = round(random.uniform(5, 50), 2)
        sales = quantity * unit_price * (1 - discount)
        profit = sales * random.uniform(0.05, 0.25) - shipping_cost # Simplified profit logic
        
        # Data Issues
        if random.random() < 0.005: delivery_date = pd.NaT
        if random.random() < 0.005: supplier = None
        
        # Returns
        returned = 'Yes' if random.random() < 0.08 else 'No'
        return_reason = random.choice(['Defective', 'Wrong Item', 'Late Delivery', 'Changed Mind']) if returned == 'Yes' else None

        data.append([
            product_id, category, product_name, 
            cust_id, segment, city, state, region,
            order_date, ship_date, delivery_date, 
            priority, ship_mode, payment,
            quantity, unit_price, discount, shipping_cost, profit,
            supplier, warehouse, estimated_lead_time, returned, return_reason
        ])
        
    df = pd.DataFrame(data, columns=[
        'Product ID', 'Category', 'Product Name', 
        'Customer ID', 'Segment', 'City', 'State', 'Region',
        'Order Date', 'Ship Date', 'Delivery Date',
        'Order Priority', 'Ship Mode', 'Payment Method', 
        'Quantity', 'Unit Price', 'Discount', 'Shipping Cost', 'Profit',
        'Supplier Name', 'Warehouse', 'Estimated Lead Time', 'Returned', 'Return Reason'
    ])
    
    # Introduce duplicates
    df = pd.concat([df, df.sample(n=100, random_state=42)])
    
    return df

if __name__ == "__main__":
    df = generate_data(50000)
    output_path = 'retail_supply_chain_data.csv'
    df.to_csv(output_path, index=False)
    print(f"Data generated successfully: {output_path}")
    print(df.head())
    print(df.info())
