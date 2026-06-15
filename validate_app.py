import os
import sys
import json
import unittest

class TestFraudDetectionApp(unittest.TestCase):
    
    @classmethod
    def setUpClass(cls):
        print("Starting Automated Application Verification...")
        # Add current directory to path
        cls.project_dir = os.path.dirname(os.path.abspath(__file__))
        sys.path.append(cls.project_dir)
        
    def test_01_imports(self):
        print("Checking package imports...")
        try:
            import flask
            import pandas
            import numpy
            import xgboost
            import sklearn
            import openpyxl
            import reportlab
            import joblib
            print("  [PASSED] All required python packages are successfully imported.")
        except ImportError as e:
            self.fail(f"Required package import failed: {e}")

    def test_02_model_training(self):
        print("Verifying dataset generation and training script...")
        import train_model
        
        # Run training
        df = train_model.generate_synthetic_data(num_records=200, random_state=42) # small set for fast testing
        metrics = train_model.train_and_evaluate(df, output_dir=self.project_dir)
        
        # Verify files created
        self.assertTrue(os.path.exists(os.path.join(self.project_dir, 'data', 'transactions.csv')), "CSV not created")
        self.assertTrue(os.path.exists(os.path.join(self.project_dir, 'models', 'preprocessor.joblib')), "Preprocessor not saved")
        self.assertTrue(os.path.exists(os.path.join(self.project_dir, 'models', 'xgboost_model.joblib')), "XGBoost model not saved")
        self.assertTrue(os.path.exists(os.path.join(self.project_dir, 'models', 'metrics.json')), "Metrics JSON not saved")
        
        # Verify metrics contents
        self.assertIn('accuracy', metrics)
        self.assertIn('precision', metrics)
        self.assertIn('recall', metrics)
        self.assertIn('confusion_matrix', metrics)
        print("  [PASSED] Model training and evaluation assets created successfully.")

    def test_03_flask_routes(self):
        print("Testing Flask app client and REST API endpoints...")
        from app import app, init_db, load_ml_assets
        
        # Force reload in test env
        init_db()
        load_ml_assets()
        
        # Setup test client
        app.config['TESTING'] = True
        client = app.test_client()
        
        # 1. Test Home Route
        res = client.get('/')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Credit Card Fraud Detection', res.data)
        print("  [PASSED] GET /: OK")
        
        # 2. Test Metrics Route
        res = client.get('/api/metrics')
        self.assertEqual(res.status_code, 200)
        metrics = json.loads(res.data)
        self.assertIn('accuracy', metrics)
        print("  [PASSED] GET /api/metrics: OK")
        
        # 3. Test Predict Route (Genuine Transaction Case)
        payload = {
            "amount": 45.20,
            "time_of_day": 14,
            "merchant_category": "Food/Dining",
            "transaction_type": "In-Store",
            "customer_risk_score": 15.0
        }
        res = client.post('/api/predict', json=payload)
        self.assertEqual(res.status_code, 200)
        pred_res = json.loads(res.data)
        self.assertIn('prediction', pred_res)
        self.assertIn('probability', pred_res)
        self.assertIn('recommendations', pred_res)
        print("  [PASSED] POST /api/predict (Genuine Scenario): OK")
        
        # 4. Test Predict Route (Suspicious Transaction Case)
        payload_fraud = {
            "amount": 9500.0,
            "time_of_day": 3,
            "merchant_category": "Online Retail",
            "transaction_type": "Transfer",
            "customer_risk_score": 95.0
        }
        res_f = client.post('/api/predict', json=payload_fraud)
        self.assertEqual(res_f.status_code, 200)
        pred_res_f = json.loads(res_f.data)
        self.assertEqual(pred_res_f['prediction'], 1) # Should flag as fraud
        print("  [PASSED] POST /api/predict (Fraud Scenario): OK")
        
        # Save last prediction record details for PDF test
        last_tx = {
            "id": pred_res_f['id'],
            "timestamp": pred_res_f['timestamp'],
            "amount": 9500.0,
            "time_of_day": 3,
            "merchant_category": "Online Retail",
            "transaction_type": "Transfer",
            "customer_risk_score": 95.0,
            "prediction": pred_res_f['prediction'],
            "probability": pred_res_f['probability']
        }
        
        # 5. Test History Route
        res = client.get('/api/history')
        self.assertEqual(res.status_code, 200)
        history = json.loads(res.data)
        self.assertGreaterEqual(len(history['records']), 2) # Should have at least the 2 predictions we just made
        print("  [PASSED] GET /api/history: OK")
        
        # 6. Test Excel Export
        res = client.get('/api/history/export/excel')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.mimetype, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        print("  [PASSED] GET /api/history/export/excel: OK")
        
        # 7. Test PDF Export
        res = client.post('/api/history/export/pdf', json=last_tx)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.mimetype, 'application/pdf')
        print("  [PASSED] POST /api/history/export/pdf: OK")

if __name__ == '__main__':
    unittest.main()
