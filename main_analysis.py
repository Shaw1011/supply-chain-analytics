import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from statsmodels.tsa.statespace.sarimax import SARIMAX
from sklearn.metrics import mean_squared_error, mean_absolute_error, classification_report, confusion_matrix
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder
import warnings
import os

warnings.filterwarnings('ignore')

# Setup
INPUT_FILE = 'retail_supply_chain_data.csv'
OUTPUT_CLEAN_FILE = 'clean_data_for_dashboard.csv'
OUTPUT_DIR = 'outputs'

os.makedirs(OUTPUT_DIR, exist_ok=True)

def load_and_clean_data():
    print("Loading data...")
    df = pd.read_csv(INPUT_FILE)
    
    # 1. Handle Duplicates
    initial_len = len(df)
    df.drop_duplicates(inplace=True)
    print(f"Removed {initial_len - len(df)} duplicate rows.")
    
    # 2. Handle Missing Values
    # Drop rows where critical info is missing
    df.dropna(subset=['Supplier Name', 'Delivery Date'], inplace=True)
    
    # 3. Type Conversion
    date_cols = ['Order Date', 'Ship Date', 'Delivery Date']
    for col in date_cols:
        df[col] = pd.to_datetime(df[col])
        
    return df

def engineer_features(df):
    print("Engineering features...")
    
    # Lead Time (Actual)
    df['Actual Lead Time'] = (df['Delivery Date'] - df['Order Date']).dt.days
    
    # Delay Calculation
    df['Delay (Days)'] = df['Actual Lead Time'] - df['Estimated Lead Time']
    df['Delivery Status'] = df['Delay (Days)'].apply(lambda x: 'Delayed' if x > 0 else 'On Time/Early')
    
    df['Gross Revenue'] = df['Quantity'] * df['Unit Price']
    df['Net Sales'] = df['Gross Revenue'] * (1 - df['Discount'])
    df['Profit Margin'] = np.where(df['Net Sales'] != 0, df['Profit'] / df['Net Sales'], 0)
    
    # Return Logic
    df['Is Returned'] = df['Returned'].apply(lambda x: 1 if x == 'Yes' else 0)
    
    # Date Parts
    df['Order Month'] = df['Order Date'].dt.to_period('M')
    df['Order Year'] = df['Order Date'].dt.year
    df['Month_Num'] = df['Order Date'].dt.month
    
    return df

def perform_eda(df):
    print("Performing EDA...")
    
    # 1. Monthly Demand Trend (Enhanced)
    monthly_stats = df.groupby('Order Month').agg({'Quantity': 'sum', 'Profit': 'sum'})
    
    fig, ax1 = plt.subplots(figsize=(12, 6))
    ax1.set_xlabel('Month')
    ax1.set_ylabel('Quantity', color='tab:blue')
    ax1.plot(monthly_stats.index.astype(str), monthly_stats['Quantity'], color='tab:blue', marker='o', label='Quantity')
    ax1.tick_params(axis='y', labelcolor='tab:blue')
    
    ax2 = ax1.twinx()
    ax2.set_ylabel('Profit', color='tab:green')
    ax2.plot(monthly_stats.index.astype(str), monthly_stats['Profit'], color='tab:green', marker='x', linestyle='--', label='Profit')
    ax2.tick_params(axis='y', labelcolor='tab:green')
    
    plt.title('Monthly Demand vs Profit Trend')
    plt.xticks(rotation=45)
    plt.savefig(f'{OUTPUT_DIR}/monthly_demand_profit_trend.png')
    plt.close()
    
    # 2. Profit by Region
    plt.figure(figsize=(10, 6))
    regional_profit = df.groupby('Region')['Profit'].sum().sort_values(ascending=False)
    sns.barplot(x=regional_profit.index, y=regional_profit.values, palette='viridis')
    plt.title('Total Profit by Region')
    plt.savefig(f'{OUTPUT_DIR}/profit_by_region.png')
    plt.close()
    
    # 3. Return Rate by Category
    plt.figure(figsize=(12, 6))
    return_rates = df.groupby('Category')['Is Returned'].mean() * 100
    sns.barplot(x=return_rates.index, y=return_rates.values, color='salmon')
    plt.title('Return Rate % by Category')
    plt.ylabel('Return Rate (%)')
    plt.savefig(f'{OUTPUT_DIR}/return_rate_by_category.png')
    plt.close()
    
    # 4. Supplier Delays
    plt.figure(figsize=(12, 6))
    sns.boxplot(x='Supplier Name', y='Delay (Days)', data=df)
    plt.title('Delay Distribution by Supplier')
    plt.savefig(f'{OUTPUT_DIR}/supplier_delays.png')
    plt.close()

def predict_delivery_delays(df):
    print("Training Delivery Delay Prediction Model (Random Forest)...")
    
    # Prepare Data
    features = ['Ship Mode', 'Segment', 'Region', 'Quantity', 'Unit Price', 'Estimated Lead Time', 'Month_Num', 'Warehouse']
    target = 'Delivery Status' # Delayed vs On Time/Early
    
    ml_df = df[features + [target]].copy()
    
    # Encode Categorical
    le_dict = {}
    for col in ml_df.select_dtypes(include=['object']).columns:
        if col != target:
            le = LabelEncoder()
            ml_df[col] = le.fit_transform(ml_df[col])
            le_dict[col] = le
    
    X = ml_df[features]
    y = ml_df[target].apply(lambda x: 1 if x == 'Delayed' else 0)
    
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    
    # Train Model (Balanced to handle minority class of Delays)
    rf_model = RandomForestClassifier(n_estimators=100, random_state=42, class_weight='balanced')
    rf_model.fit(X_train, y_train)
    
    # Evaluate
    y_pred = rf_model.predict(X_test)
    print("\nClassification Report:")
    print(classification_report(y_test, y_pred))
    
    # Feature Importance
    importances = rf_model.feature_importances_
    indices = np.argsort(importances)[::-1]
    
    plt.figure(figsize=(10, 6))
    plt.title("Feature Importance - Delivery Delay")
    plt.bar(range(X.shape[1]), importances[indices], align="center")
    plt.xticks(range(X.shape[1]), [features[i] for i in indices], rotation=45)
    plt.tight_layout()
    plt.savefig(f'{OUTPUT_DIR}/feature_importance_delays.png')
    plt.close()

    # Confusion Matrix
    cm = confusion_matrix(y_test, y_pred)
    plt.figure(figsize=(6,5))
    sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', xticklabels=['On Time', 'Delayed'], yticklabels=['On Time', 'Delayed'])
    plt.title('Confusion Matrix - Delay Prediction')
    plt.ylabel('Actual')
    plt.xlabel('Predicted')
    plt.savefig(f'{OUTPUT_DIR}/confusion_matrix_delays.png')
    plt.close()
    
    # Add Predictions to Prediction DataFrame (Predict for all rows for dashboard usage)
    # Note: In real world, we would only predict for open orders. Here we simulate 'Risk Score'.
    # We need to encode the full dataset using the same encoders
    full_X = df[features].copy()
    for col, le in le_dict.items():
        # Handle unseen labels carefully or just map known ones
        full_X[col] = full_X[col].map(lambda s: le.transform([s])[0] if s in le.classes_ else -1)
    
    # Predict Probabilities
    delay_probs = rf_model.predict_proba(full_X)[:, 1] # Probability of Class 1 (Delayed)
    df['Delay Risk Score'] = delay_probs
    df['Predicted Delay Risk'] = df['Delay Risk Score'].apply(lambda x: 'High' if x > 0.7 else ('Medium' if x > 0.3 else 'Low'))
    
    return df

def forecast_demand(df):
    print("Forecasting Demand (SARIMA)...")
    
    # Aggregating monthly demand
    monthly_data = df.groupby('Order Date').agg({'Quantity': 'sum'}).resample('ME').sum()
    
    # Train/Test Split
    train_size = int(len(monthly_data) * 0.8)
    train, test = monthly_data.iloc[:train_size], monthly_data.iloc[train_size:]
    
    # Fit SARIMA
    try:
        model = SARIMAX(train['Quantity'], order=(1, 1, 1), seasonal_order=(1, 1, 1, 12))
        model_fit = model.fit(disp=False)
        
        # Forecast 12 months (Test set + Future)
        future_steps = 12
        forecast = model_fit.get_forecast(steps=len(test) + future_steps)
        forecast_index = pd.date_range(start=test.index[0], periods=len(test) + future_steps, freq='M')
        forecast_series = pd.Series(forecast.predicted_mean.values, index=forecast_index)
        conf_int = forecast.conf_int()
        conf_int.index = forecast_index
        
        # Metrics
        y_true = test['Quantity']
        y_pred = forecast_series[:len(test)]
        
        mae = mean_absolute_error(y_true, y_pred)
        rmse = np.sqrt(mean_squared_error(y_true, y_pred))
        mape = np.mean(np.abs((y_true - y_pred) / y_true.replace(0, np.nan))) * 100
        
        print(f"Forecast Metrics:\nMAE: {mae:.2f}\nRMSE: {rmse:.2f}\nMAPE: {mape:.2f}%")
        
        # Plotting
        plt.figure(figsize=(14, 7))
        plt.plot(monthly_data.index, monthly_data['Quantity'], label='Historical Actuals')
        plt.plot(forecast_series.index, forecast_series, label='Forecast (inc. Future)', color='red', linestyle='--')
        plt.fill_between(forecast_series.index, 
                         conf_int.iloc[:, 0], 
                         conf_int.iloc[:, 1], color='pink', alpha=0.3)
        plt.axvline(x=test.index[0], color='gray', linestyle=':', label='Forecast Start')
        plt.title(f'Demand Forecast (SARIMA) - Next 12 Months\nMAPE: {mape:.2f}%')
        plt.legend()
        plt.grid(True, alpha=0.3)
        plt.savefig(f'{OUTPUT_DIR}/demand_forecast_advanced.png')
        plt.close()

    except Exception as e:
        print(f"Forecasting failed: {e}")

if __name__ == "__main__":
    # Pipeline
    df = load_and_clean_data()
    df = engineer_features(df)
    
    perform_eda(df)
    
    # ML Classification
    df = predict_delivery_delays(df)
    
    # ML Forecasting
    forecast_demand(df)
    
    # Export for Power BI
    print(f"Exporting processed data with predictions to {OUTPUT_CLEAN_FILE}...")
    df.to_csv(OUTPUT_CLEAN_FILE, index=False)
    print("Analysis Complete.")
