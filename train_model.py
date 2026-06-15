import os
import json
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score, confusion_matrix
import xgboost as xgb
import joblib

def generate_synthetic_data(num_records=5000, random_state=42):
    np.random.seed(random_state)
    
    # 1. Class: 0 = Genuine (~95%), 1 = Fraud (~5%)
    # Let's create an imbalanced set but sufficient for training
    classes = np.random.choice([0, 1], size=num_records, p=[0.95, 0.05])
    
    # 2. Transaction Amount (USD)
    # Genuine: skewing low (median ~$50)
    # Fraud: skewing high (median ~$350)
    amounts = np.zeros(num_records)
    amounts[classes == 0] = np.random.lognormal(mean=3.8, sigma=0.8, size=sum(classes == 0))
    amounts[classes == 1] = np.random.lognormal(mean=5.8, sigma=1.0, size=sum(classes == 1))
    # Clip and round to cents
    amounts = np.clip(amounts, 1.0, 10000.0)
    amounts = np.round(amounts, 2)
    
    # 3. Transaction Time (Hour of day: 0-23)
    # Genuine: active during day (skewed towards 8 AM - 10 PM)
    # Fraud: active late night/early morning (skewed towards 11 PM - 4 AM)
    times = np.zeros(num_records, dtype=int)
    
    # Genuine hours distribution (more active during daytime 8-22)
    gen_hours = np.random.normal(loc=15.0, scale=4.0, size=sum(classes == 0))
    gen_hours = np.clip(gen_hours, 0, 23).astype(int)
    times[classes == 0] = gen_hours
    
    # Fraud hours distribution (peaks in night 0-5 and late evening 20-23)
    fraud_hours = np.random.choice(
        list(range(0, 6)) + list(range(20, 24)), 
        size=sum(classes == 1),
        p=[0.15, 0.15, 0.15, 0.10, 0.05, 0.05, 0.05, 0.10, 0.10, 0.10]
    )
    times[classes == 1] = fraud_hours
    
    # 4. Merchant Category
    # Categories: Entertainment, Food/Dining, Gas/Transport, Grocery, Health/Beauty, Online Retail, Travel, Other
    categories = ['Entertainment', 'Food/Dining', 'Gas/Transport', 'Grocery', 'Health/Beauty', 'Online Retail', 'Travel', 'Other']
    
    # Genuine probability distribution
    gen_cat_p = [0.10, 0.25, 0.15, 0.20, 0.10, 0.10, 0.05, 0.05]
    # Fraud probability distribution (heavy on Online Retail, Travel, and Entertainment)
    fraud_cat_p = [0.20, 0.05, 0.05, 0.02, 0.03, 0.45, 0.15, 0.05]
    
    merchant_cats = np.empty(num_records, dtype=object)
    merchant_cats[classes == 0] = np.random.choice(categories, size=sum(classes == 0), p=gen_cat_p)
    merchant_cats[classes == 1] = np.random.choice(categories, size=sum(classes == 1), p=fraud_cat_p)
    
    # 5. Transaction Type
    # Types: Online, In-Store, ATM, Transfer
    types = ['Online', 'In-Store', 'ATM', 'Transfer']
    gen_type_p = [0.35, 0.45, 0.15, 0.05]
    fraud_type_p = [0.70, 0.05, 0.05, 0.20] # Fraud heavily Online and Transfer
    
    tx_types = np.empty(num_records, dtype=object)
    tx_types[classes == 0] = np.random.choice(types, size=sum(classes == 0), p=gen_type_p)
    tx_types[classes == 1] = np.random.choice(types, size=sum(classes == 1), p=fraud_type_p)
    
    # 6. Customer Risk Score (0 - 100)
    # Genuine: low score (mean ~25, std ~12)
    # Fraud: high score (mean ~75, std ~15)
    risk_scores = np.zeros(num_records)
    risk_scores[classes == 0] = np.random.normal(loc=25.0, scale=12.0, size=sum(classes == 0))
    risk_scores[classes == 1] = np.random.normal(loc=78.0, scale=10.0, size=sum(classes == 1))
    risk_scores = np.clip(risk_scores, 0.0, 100.0)
    risk_scores = np.round(risk_scores, 1)
    
    df = pd.DataFrame({
        'Transaction_Amount': amounts,
        'Transaction_Time': times,
        'Merchant_Category': merchant_cats,
        'Transaction_Type': tx_types,
        'Customer_Risk_Score': risk_scores,
        'Class': classes
    })
    
    return df

def train_and_evaluate(df, output_dir='.'):
    # Ensure directories exist
    os.makedirs(os.path.join(output_dir, 'data'), exist_ok=True)
    os.makedirs(os.path.join(output_dir, 'models'), exist_ok=True)
    
    # Save dataset to CSV
    csv_path = os.path.join(output_dir, 'data', 'transactions.csv')
    df.to_csv(csv_path, index=False)
    print(f"Dataset saved to {csv_path}")
    
    # Split features and target
    X = df.drop('Class', axis=1)
    y = df['Class']
    
    # Split train/test
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    
    # Preprocessing pipeline
    numerical_cols = ['Transaction_Amount', 'Transaction_Time', 'Customer_Risk_Score']
    categorical_cols = ['Merchant_Category', 'Transaction_Type']
    
    preprocessor = ColumnTransformer(
        transformers=[
            ('num', StandardScaler(), numerical_cols),
            ('cat', OneHotEncoder(handle_unknown='ignore', sparse_output=False), categorical_cols)
        ]
    )
    
    # Preprocess training data to fit XGBoost and handle class weights
    X_train_processed = preprocessor.fit_transform(X_train)
    X_test_processed = preprocessor.transform(X_test)
    
    # Handle Class Imbalance with scale_pos_weight
    # ratio of negative (genuine) to positive (fraud) cases
    num_neg = sum(y_train == 0)
    num_pos = sum(y_train == 1)
    scale_pos_weight = num_neg / num_pos if num_pos > 0 else 1.0
    
    # Define XGBoost model
    model = xgb.XGBClassifier(
        n_estimators=100,
        max_depth=5,
        learning_rate=0.1,
        scale_pos_weight=scale_pos_weight,
        random_state=42,
        eval_metric='logloss'
    )
    
    # Fit model
    model.fit(X_train_processed, y_train)
    
    # Predictions
    y_pred = model.predict(X_test_processed)
    y_proba = model.predict_proba(X_test_processed)[:, 1]
    
    # Calculate metrics
    accuracy = accuracy_score(y_test, y_pred)
    precision = precision_score(y_test, y_pred, zero_division=0)
    recall = recall_score(y_test, y_pred, zero_division=0)
    f1 = f1_score(y_test, y_pred, zero_division=0)
    roc_auc = roc_auc_score(y_test, y_proba)
    
    tn, fp, fn, tp = confusion_matrix(y_test, y_pred).ravel()
    
    metrics = {
        'accuracy': float(accuracy),
        'precision': float(precision),
        'recall': float(recall),
        'f1_score': float(f1),
        'roc_auc': float(roc_auc),
        'confusion_matrix': {
            'tn': int(tn),
            'fp': int(fp),
            'fn': int(fn),
            'tp': int(tp)
        },
        'data_stats': {
            'total_records': int(len(df)),
            'genuine_records': int(sum(df['Class'] == 0)),
            'fraud_records': int(sum(df['Class'] == 1)),
            'fraud_percentage': float(sum(df['Class'] == 1) / len(df) * 100)
        }
    }
    
    # Save the pipeline components
    joblib.dump(preprocessor, os.path.join(output_dir, 'models', 'preprocessor.joblib'))
    joblib.dump(model, os.path.join(output_dir, 'models', 'xgboost_model.joblib'))
    
    # Save metrics JSON
    metrics_path = os.path.join(output_dir, 'models', 'metrics.json')
    with open(metrics_path, 'w') as f:
        json.dump(metrics, f, indent=4)
        
    print("Model trained and metrics saved successfully!")
    print(f"Metrics: {json.dumps(metrics, indent=2)}")
    
    return metrics

if __name__ == '__main__':
    project_dir = os.path.dirname(os.path.abspath(__file__))
    df = generate_synthetic_data(num_records=5000)
    train_and_evaluate(df, output_dir=project_dir)
