import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import os

# Set style
sns.set_theme(style="whitegrid")
plt.rcParams['figure.figsize'] = (16, 10)
plt.rcParams['font.size'] = 12

def create_dashboard():
    print("Generating Visualization Board...")
    
    # 1. Load Data
    try:
        df = pd.read_csv('clean_data_for_dashboard.csv', parse_dates=['Order Date'])
        print(f"Data Loaded: {df.shape[0]} rows")
    except FileNotFoundError:
        print("Error: 'clean_data_for_dashboard.csv' not found. Run main_analysis.py first.")
        return

    # 2. Setup Dashboard Layout (2x2 Grid)
    fig = plt.figure(constrained_layout=True)
    gs = fig.add_gridspec(2, 2)
    
    # --- Panel 1: Monthly Sales Trend (Top Left) ---
    ax1 = fig.add_subplot(gs[0, 0])
    monthly_sales = df.set_index('Order Date').resample('ME')['Profit'].sum() # Using Profit as proxy for performance
    sns.lineplot(x=monthly_sales.index, y=monthly_sales.values, ax=ax1, color='teal', marker='o')
    ax1.set_title('Monthly Profit Trend', fontsize=14, fontweight='bold')
    ax1.set_ylabel('Total Profit ($)')
    ax1.set_xlabel('Date')
    
    # --- Panel 2: Profit by Region (Top Right) ---
    ax2 = fig.add_subplot(gs[0, 1])
    regional_profit = df.groupby('Region')['Profit'].sum().sort_values(ascending=False)
    sns.barplot(x=regional_profit.values, y=regional_profit.index, ax=ax2, hue=regional_profit.index, palette='viridis', legend=False)
    ax2.set_title('Profitability by Region', fontsize=14, fontweight='bold')
    ax2.set_xlabel('Total Profit ($)')
    ax2.set_ylabel('')
    
    # --- Panel 3: ML Risk Distribution (Bottom Left) ---
    ax3 = fig.add_subplot(gs[1, 0])
    if 'Predicted Delay Risk' in df.columns:
        risk_counts = df['Predicted Delay Risk'].value_counts()
        # Order logically: Low, Medium, High if possible, else automatic
        order = ['Low', 'Medium', 'High']
        order = [x for x in order if x in risk_counts.index] 
        sns.countplot(x='Predicted Delay Risk', data=df, order=order, ax=ax3, hue='Predicted Delay Risk', palette='coolwarm', legend=False)
        ax3.set_title('ML Predicted Delay Risk Distribution', fontsize=14, fontweight='bold')
        ax3.set_xlabel('Risk Level')
        ax3.set_ylabel('Number of Orders')
    else:
        ax3.text(0.5, 0.5, "ML Risk Data Not Found", ha='center')
        
    # --- Panel 4: Return Rate by Category (Bottom Right) ---
    ax4 = fig.add_subplot(gs[1, 1])
    # Calculate return rate
    df['Is_Returned'] = df['Returned'].apply(lambda x: 1 if x == 'Yes' else 0)
    return_rate = df.groupby('Category')['Is_Returned'].mean().sort_values(ascending=False) * 100
    sns.barplot(x=return_rate.values, y=return_rate.index, ax=ax4, hue=return_rate.index, palette='rocket', legend=False)
    ax4.set_title('Return Rate by Category (%)', fontsize=14, fontweight='bold')
    ax4.set_xlabel('Return Rate (%)')
    ax4.set_ylabel('')

    # Main Title
    fig.suptitle('Supply Chain Analytics - Executive Board', fontsize=20, fontweight='bold', y=1.05)
    
    # Save
    output_path = 'dashboard_board.png'
    plt.savefig(output_path, bbox_inches='tight', dpi=100)
    print(f"Dashboard saved to: {os.path.abspath(output_path)}")
    
    # Show (This opens the native window)
    plt.show()

if __name__ == "__main__":
    create_dashboard()
