import os
import io
import json
import sqlite3
import datetime
import pandas as pd
import numpy as np
import joblib
from flask import Flask, request, jsonify, render_template, send_file
from werkzeug.utils import secure_filename

# Import training functionality to support retraining dynamically
try:
    from train_model import train_and_evaluate
except ImportError:
    # Fallback if train_model.py isn't loaded correctly yet
    train_and_evaluate = None

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB limit

project_dir = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(project_dir, 'data')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Global model references
preprocessor = None
model = None
metrics = None

def get_db_connection():
    db_path = os.path.join(project_dir, 'data', 'history.db')
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    # Check if table exists and has card_number column
    cursor.execute("PRAGMA table_info(predictions)")
    columns = [c[1] for c in cursor.fetchall()]
    
    if columns and 'card_number' not in columns:
        print("Migrating predictions table: dropping old schema...")
        conn.execute("DROP TABLE predictions")
        
    conn.execute('''
        CREATE TABLE IF NOT EXISTS predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            card_number TEXT DEFAULT 'N/A',
            amount REAL,
            time_of_day INTEGER,
            merchant_category TEXT,
            transaction_type TEXT,
            customer_risk_score REAL,
            prediction INTEGER,
            probability REAL
        )
    ''')
    conn.commit()
    
    # Check if we should seed mock histories
    count = conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0]
    if count == 0:
        print("Seeding transaction history for card profiles...")
        # 1. Card: 4111-1111-1111-1111 (Genuine history)
        conn.execute('''
            INSERT INTO predictions (card_number, amount, time_of_day, merchant_category, transaction_type, customer_risk_score, prediction, probability)
            VALUES 
            ('4111-1111-1111-1111', 45.20, 12, 'Food/Dining', 'In-Store', 15.0, 0, 5.2),
            ('4111-1111-1111-1111', 12.50, 8, 'Grocery', 'In-Store', 10.0, 0, 2.1),
            ('4111-1111-1111-1111', 85.00, 19, 'Gas/Transport', 'In-Store', 18.0, 0, 4.5)
        ''');
        # 2. Card: 5222-2222-2222-2222 (Suspicious history)
        conn.execute('''
            INSERT INTO predictions (card_number, amount, time_of_day, merchant_category, transaction_type, customer_risk_score, prediction, probability)
            VALUES 
            ('5222-2222-2222-2222', 450.00, 14, 'Online Retail', 'Online', 45.0, 0, 28.5),
            ('5222-2222-2222-2222', 1200.00, 3, 'Travel', 'Transfer', 85.0, 1, 92.4)
        ''');
        conn.commit()
        
    conn.close()

def calculate_customer_risk_score(card_number, current_amount, current_time_of_day):
    conn = get_db_connection()
    rows = conn.execute('''
        SELECT amount, time_of_day, prediction FROM predictions 
        WHERE card_number = ? ORDER BY id DESC
    ''', (card_number,)).fetchall()
    conn.close()
    
    if not rows:
        # Default risk score for a new card
        return 20.0
        
    past_amounts = [r['amount'] for r in rows]
    past_frauds = [r['prediction'] for r in rows]
    
    # 1. Base score from previous fraud flags
    if sum(past_frauds) > 0:
        base_score = 75.0 + (min(sum(past_frauds), 5) * 5.0)
    else:
        base_score = 15.0
        
    # 2. Check deviation in transaction amount
    avg_amount = sum(past_amounts) / len(past_amounts)
    if current_amount > avg_amount * 3.0:
        amount_factor = min(((current_amount / avg_amount) - 3.0) * 5.0, 20.0)
        base_score += amount_factor
        
    # 3. Check time deviation
    if len(rows) >= 3:
        past_hours = [r['time_of_day'] for r in rows]
        hour_diffs = [abs(h - current_time_of_day) for h in past_hours]
        min_hour_diff = min(hour_diffs)
        if min_hour_diff > 4:
            base_score += 10.0
            
    return round(min(max(base_score, 0.0), 100.0), 1)

def load_ml_assets():
    global preprocessor, model, metrics
    prep_path = os.path.join(project_dir, 'models', 'preprocessor.joblib')
    model_path = os.path.join(project_dir, 'models', 'xgboost_model.joblib')
    metrics_path = os.path.join(project_dir, 'models', 'metrics.json')
    
    if os.path.exists(prep_path) and os.path.exists(model_path):
        try:
            preprocessor = joblib.load(prep_path)
            model = joblib.load(model_path)
            print("ML assets loaded successfully.")
        except Exception as e:
            print(f"Error loading ML assets: {e}")
    else:
        print("ML assets not found. Run train_model.py first.")
        
    if os.path.exists(metrics_path):
        try:
            with open(metrics_path, 'r') as f:
                metrics = json.load(f)
        except Exception as e:
            print(f"Error loading metrics: {e}")

# Initialize Database and assets
init_db()
load_ml_assets()

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/api/metrics', methods=['GET'])
def get_metrics():
    global metrics
    load_ml_assets()  # reload metrics in case retraining occurred
    if metrics:
        return jsonify(metrics)
    else:
        return jsonify({"error": "Metrics not found. Run model training."}), 404

@app.route('/api/card/<card_number>', methods=['GET'])
def get_card_profile(card_number):
    conn = get_db_connection()
    rows = conn.execute('SELECT amount, prediction FROM predictions WHERE card_number = ?', (card_number,)).fetchall()
    conn.close()
    
    total_tx = len(rows)
    if total_tx == 0:
        return jsonify({
            "total_transactions": 0,
            "avg_amount": 0.0,
            "total_frauds": 0,
            "risk_profile": "Normal",
            "calculated_risk_score": 20.0
        })
        
    avg_amount = round(sum(r['amount'] for r in rows) / total_tx, 2)
    total_frauds = sum(1 for r in rows if r['prediction'] == 1)
    
    # Calculate risk score preview
    preview_risk = 20.0
    if total_frauds > 0:
        preview_risk = min(75.0 + (total_frauds * 5.0), 100.0)
        risk_profile = "High Risk"
    else:
        # Check if they have high average transaction amount as a mild risk indicator
        if avg_amount > 500.0:
            preview_risk = 35.0
            risk_profile = "Moderate Risk"
        else:
            risk_profile = "Normal"
            
    return jsonify({
        "total_transactions": total_tx,
        "avg_amount": avg_amount,
        "total_frauds": total_frauds,
        "risk_profile": risk_profile,
        "calculated_risk_score": preview_risk
    })

@app.route('/api/predict', methods=['POST'])
def predict():
    global preprocessor, model
    
    # Reload models in case they were retrained
    if preprocessor is None or model is None:
        load_ml_assets()
        if preprocessor is None or model is None:
            return jsonify({"error": "ML model is not loaded. Train the model first."}), 500
            
    try:
        data = request.get_json()
        
        # Extract inputs
        amount = float(data.get('amount'))
        time_of_day = int(data.get('time_of_day'))
        merchant_category = str(data.get('merchant_category'))
        transaction_type = str(data.get('transaction_type'))
        
        card_number = str(data.get('card_number', 'N/A')).strip()
        if not card_number:
            card_number = 'N/A'
            
        override_risk = data.get('customer_risk_score')
        
        # Validation checks
        if amount <= 0:
            return jsonify({"error": "Amount must be greater than 0"}), 400
        if not (0 <= time_of_day <= 23):
            return jsonify({"error": "Time of day must be between 0 and 23"}), 400
            
        # Calculate dynamic risk score if not overridden
        if override_risk is not None and str(override_risk).strip() != "":
            customer_risk_score = float(override_risk)
        else:
            customer_risk_score = calculate_customer_risk_score(card_number, amount, time_of_day)
            
        if not (0 <= customer_risk_score <= 100):
            return jsonify({"error": "Customer risk score must be between 0 and 100"}), 400
            
        # Create input DataFrame (must match features in train_model.py)
        input_df = pd.DataFrame([{
            'Transaction_Amount': amount,
            'Transaction_Time': time_of_day,
            'Merchant_Category': merchant_category,
            'Transaction_Type': transaction_type,
            'Customer_Risk_Score': customer_risk_score
        }])
        
        # Transform inputs using fitted preprocessor
        input_processed = preprocessor.transform(input_df)
        
        # Run inference
        prediction = int(model.predict(input_processed)[0])
        probability = float(model.predict_proba(input_processed)[0][1])  # probability of class 1 (Fraud)
        
        # Convert to percentage
        prob_pct = round(probability * 100, 2)
        
        # Save to SQLite prediction history
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO predictions (card_number, amount, time_of_day, merchant_category, transaction_type, customer_risk_score, prediction, probability)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (card_number, amount, time_of_day, merchant_category, transaction_type, customer_risk_score, prediction, prob_pct))
        conn.commit()
        prediction_id = cursor.lastrowid
        conn.close()
        
        # Recommendations
        recommendations = []
        if prediction == 1:
            recommendations.append("Flagged transaction for immediate verification.")
            recommendations.append("Temporarily restrict further high-value online transactions on this card.")
            recommendations.append("Send interactive OTP validation SMS to cardholder.")
        else:
            if prob_pct > 30.0:
                recommendations.append("Transaction approved but exhibits moderate anomalies. Monitor customer pattern.")
            else:
                recommendations.append("Transaction cleared. No anomalies detected.")
                
        return jsonify({
            "id": prediction_id,
            "card_number": card_number,
            "prediction": prediction,
            "probability": prob_pct,
            "customer_risk_score": customer_risk_score,
            "recommendations": recommendations,
            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })
        
    except ValueError as ve:
        return jsonify({"error": f"Invalid input format: {str(ve)}"}), 400
    except Exception as e:
        return jsonify({"error": f"Prediction failed: {str(e)}"}), 500

@app.route('/api/history', methods=['GET'])
def get_history():
    search = request.args.get('search', '').strip()
    class_filter = request.args.get('class', '')
    limit = int(request.args.get('limit', 50))
    offset = int(request.args.get('offset', 0))
    
    conn = get_db_connection()
    
    query = 'SELECT * FROM predictions WHERE 1=1'
    params = []
    
    if search:
        query += ' AND (merchant_category LIKE ? OR transaction_type LIKE ? OR card_number LIKE ?)'
        params.extend([f'%{search}%', f'%{search}%', f'%{search}%'])
        
    if class_filter in ['0', '1']:
        query += ' AND prediction = ?'
        params.append(int(class_filter))
        
    # Get total count before limit/offset
    count_query = query.replace('SELECT *', 'SELECT COUNT(*)')
    total_count = conn.execute(count_query, params).fetchone()[0]
    
    # Get filtered records
    query += ' ORDER BY id DESC LIMIT ? OFFSET ?'
    params.extend([limit, offset])
    
    rows = conn.execute(query, params).fetchall()
    conn.close()
    
    records = []
    for r in rows:
        records.append({
            "id": r["id"],
            "timestamp": r["timestamp"],
            "amount": r["amount"],
            "time_of_day": r["time_of_day"],
            "merchant_category": r["merchant_category"],
            "transaction_type": r["transaction_type"],
            "customer_risk_score": r["customer_risk_score"],
            "prediction": r["prediction"],
            "probability": r["probability"]
        })
        
    return jsonify({
        "records": records,
        "total": total_count,
        "limit": limit,
        "offset": offset
    })

@app.route('/api/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({"error": "No file part in the request"}), 400
        
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
        
    if not file.filename.endswith('.csv'):
        return jsonify({"error": "Invalid file format. Only CSV allowed."}), 400
        
    try:
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], 'transactions.csv') # Overwrite the active CSV
        file.save(filepath)
        
        # Verify schema
        df = pd.read_csv(filepath)
        required_cols = ['Transaction_Amount', 'Transaction_Time', 'Merchant_Category', 'Transaction_Type', 'Customer_Risk_Score', 'Class']
        missing_cols = [c for c in required_cols if c not in df.columns]
        
        if missing_cols:
            return jsonify({"error": f"Uploaded CSV is missing required columns: {', '.join(missing_cols)}"}), 400
            
        return jsonify({
            "message": "Dataset uploaded and validated successfully.",
            "records": len(df),
            "columns": list(df.columns)
        })
    except Exception as e:
        return jsonify({"error": f"Failed to parse CSV file: {str(e)}"}), 500

@app.route('/api/retrain', methods=['POST'])
def retrain_model():
    if train_and_evaluate is None:
        return jsonify({"error": "Training script functions not importable."}), 500
        
    csv_path = os.path.join(project_dir, 'data', 'transactions.csv')
    if not os.path.exists(csv_path):
        return jsonify({"error": "No transaction dataset CSV found to retrain. Upload a dataset first."}), 400
        
    try:
        df = pd.read_csv(csv_path)
        new_metrics = train_and_evaluate(df, output_dir=project_dir)
        load_ml_assets() # Reload assets in-memory
        
        return jsonify({
            "message": "Model retrained successfully.",
            "metrics": new_metrics
        })
    except Exception as e:
        return jsonify({"error": f"Retraining failed: {str(e)}"}), 500

@app.route('/api/history/export/excel', methods=['GET'])
def export_excel():
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    except ImportError:
        return jsonify({"error": "openpyxl library not installed on backend."}), 500
        
    conn = get_db_connection()
    rows = conn.execute('SELECT * FROM predictions ORDER BY id DESC').fetchall()
    conn.close()
    
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Prediction History"
    
    # Headers
    headers = [
        "Record ID", "Timestamp", "Card Number", "Amount ($)", "Time of Day (Hour)", 
        "Merchant Category", "Transaction Type", "Customer Risk Score (0-100)", 
        "Prediction Status", "Fraud Probability (%)"
    ]
    ws.append(headers)
    
    # Styling
    navy_fill = PatternFill(start_color="0B192F", end_color="0B192F", fill_type="solid")
    white_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    center_align = Alignment(horizontal="center", vertical="center")
    
    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_num)
        cell.fill = navy_fill
        cell.font = white_font
        cell.alignment = center_align
        
    # Append Data
    thin_border = Border(
        left=Side(style='thin', color='D3D3D3'),
        right=Side(style='thin', color='D3D3D3'),
        top=Side(style='thin', color='D3D3D3'),
        bottom=Side(style='thin', color='D3D3D3')
    )
    
    green_fill = PatternFill(start_color="D4EDDA", end_color="D4EDDA", fill_type="solid")
    red_fill = PatternFill(start_color="F8D7DA", end_color="F8D7DA", fill_type="solid")
    
    for row_num, r in enumerate(rows, 2):
        pred_label = "Fraudulent" if r["prediction"] == 1 else "Genuine"
        ws.append([
            r["id"],
            r["timestamp"],
            r["card_number"],
            r["amount"],
            r["time_of_day"],
            r["merchant_category"],
            r["transaction_type"],
            r["customer_risk_score"],
            pred_label,
            r["probability"]
        ])
        
        # Apply borders and alignment
        for col_num in range(1, len(headers) + 1):
            cell = ws.cell(row=row_num, column=col_num)
            cell.border = thin_border
            
            # Align number fields
            if col_num in [1, 3, 4, 7, 9]:
                cell.alignment = Alignment(horizontal="right")
            elif col_num in [2, 8]:
                cell.alignment = Alignment(horizontal="center")
                
            # Color prediction cells
            if col_num == 8:
                cell.fill = red_fill if pred_label == "Fraudulent" else green_fill
                cell.font = Font(bold=True, color="721C24" if pred_label == "Fraudulent" else "155724")
                
    # Auto-fit columns
    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = openpyxl.utils.get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 3, 12)
        
    # Output to buffer
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    
    return send_file(
        output,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name="Fraud_Detection_History.xlsx"
    )

@app.route('/api/history/export/pdf', methods=['POST'])
def export_pdf():
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib import colors
    except ImportError:
        return jsonify({"error": "reportlab library not installed on backend."}), 500
        
    try:
        data = request.get_json()
        
        tx_id = data.get('id', 'N/A')
        timestamp = data.get('timestamp', datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        card_number = data.get('card_number', 'N/A')
        amount = float(data.get('amount', 0))
        time_of_day = int(data.get('time_of_day', 0))
        merchant_category = str(data.get('merchant_category', 'N/A'))
        transaction_type = str(data.get('transaction_type', 'N/A'))
        customer_risk_score = float(data.get('customer_risk_score', 0))
        prediction = int(data.get('prediction', 0))
        probability = float(data.get('probability', 0))
        
        pdf_buffer = io.BytesIO()
        doc = SimpleDocTemplate(pdf_buffer, pagesize=letter, rightMargin=54, leftMargin=54, topMargin=54, bottomMargin=54)
        story = []
        
        # Styles Setup
        styles = getSampleStyleSheet()
        
        # Custom styles
        title_style = ParagraphStyle(
            'DocTitle',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=22,
            leading=26,
            textColor=colors.HexColor('#0B192F'),
            spaceAfter=15
        )
        
        subtitle_style = ParagraphStyle(
            'DocSub',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=11,
            leading=14,
            textColor=colors.HexColor('#555555'),
            spaceAfter=25
        )
        
        h2_style = ParagraphStyle(
            'H2',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=14,
            leading=18,
            textColor=colors.HexColor('#0B192F'),
            spaceBefore=15,
            spaceAfter=10
        )
        
        body_style = ParagraphStyle(
            'Body',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=10,
            leading=14,
            textColor=colors.HexColor('#333333'),
            spaceAfter=8
        )
        
        # Title
        story.append(Paragraph("Credit Card Fraud Risk Analysis Certificate", title_style))
        story.append(Paragraph(f"Generated on {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Report ID: TX-#{tx_id}", subtitle_style))
        story.append(Spacer(1, 10))
        
        # Result Header Card (Genuine vs Fraud)
        result_color = '#D32F2F' if prediction == 1 else '#388E3C'
        result_label = 'SUSPICIOUS / FRAUDULENT' if prediction == 1 else 'SECURE / GENUINE'
        result_sub = f"This transaction has been flagged as high risk with a fraud probability of {probability}%." if prediction == 1 else f"This transaction has been verified as safe with a fraud probability of {probability}%."
        
        res_style = ParagraphStyle(
            'ResTitle',
            fontName='Helvetica-Bold',
            fontSize=16,
            leading=20,
            textColor=colors.HexColor('#FFFFFF'),
            alignment=1
        )
        
        res_sub_style = ParagraphStyle(
            'ResSub',
            fontName='Helvetica',
            fontSize=11,
            leading=14,
            textColor=colors.HexColor('#FFFFFF'),
            alignment=1
        )
        
        result_table_data = [
            [Paragraph(result_label, res_style)],
            [Paragraph(result_sub, res_sub_style)]
        ]
        
        result_table = Table(result_table_data, colWidths=[500])
        result_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), colors.HexColor(result_color)),
            ('PADDING', (0,0), (-1,-1), 15),
            ('ALIGN', (0,0), (-1,-1), 'CENTER'),
            ('BOTTOMPADDING', (0,0), (-1,0), 5),
            ('TOPPADDING', (0,1), (-1,1), 5),
        ]))
        
        story.append(result_table)
        story.append(Spacer(1, 20))
        
        # Transaction Parameters
        story.append(Paragraph("Transaction Metadata", h2_style))
        
        meta_data = [
            [Paragraph("<b>Transaction Parameter</b>", body_style), Paragraph("<b>Input Value</b>", body_style)],
            [Paragraph("Card Number", body_style), Paragraph(card_number, body_style)],
            [Paragraph("Transaction Amount", body_style), Paragraph(f"${amount:,.2f}", body_style)],
            [Paragraph("Time of Transaction (Hour)", body_style), Paragraph(f"{time_of_day}:00", body_style)],
            [Paragraph("Merchant Category", body_style), Paragraph(merchant_category, body_style)],
            [Paragraph("Transaction Type", body_style), Paragraph(transaction_type, body_style)],
            [Paragraph("Customer Risk Score", body_style), Paragraph(f"{customer_risk_score}/100", body_style)]
        ]
        
        meta_table = Table(meta_data, colWidths=[250, 250])
        meta_table.setStyle(TableStyle([
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#D3D3D3')),
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#F8F9FA')),
            ('PADDING', (0,0), (-1,-1), 8),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ]))
        story.append(meta_table)
        story.append(Spacer(1, 20))
        
        # Recommendations Section
        story.append(Paragraph("Risk Response Recommendations", h2_style))
        if prediction == 1:
            story.append(Paragraph("• <b>Immediate Hold</b>: Contact the customer immediately to verify this transaction. Hold any further fund transfers or high-value online authorizations.", body_style))
            story.append(Paragraph("• <b>Out-of-band Verification</b>: Issue a security challenge (SMS OTP/Bank App Push notification) requiring validation.", body_style))
            story.append(Paragraph("• <b>Account Audit</b>: Review this customer's account activity logs over the past 48 hours for other anomalous logins.", body_style))
        else:
            if probability > 30.0:
                story.append(Paragraph("• <b>Watchlist Flag</b>: Although approved, the high customer risk score triggers a watch status. Monitor subsequent transactions for structural shifts.", body_style))
            else:
                story.append(Paragraph("• <b>Standard Flow</b>: Transaction successfully approved. Auto-authorized based on low anomaly score.", body_style))
                
        # Footer
        story.append(Spacer(1, 40))
        story.append(Paragraph("<font color='#888888'>This analysis was generated by the Antigravity Machine Learning Engine leveraging a trained XGBoost Classifier. The fraud probability is mathematically computed from transaction characteristics relative to standard customer profiles.</font>", ParagraphStyle('Foot', parent=body_style, fontSize=8, leading=11)))
        
        doc.build(story)
        pdf_buffer.seek(0)
        
        return send_file(
            pdf_buffer,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"Transaction_Report_TX-{tx_id}.pdf"
        )
        
    except Exception as e:
        return jsonify({"error": f"Failed to generate PDF: {str(e)}"}), 500

if __name__ == '__main__':
    # Running in debug mode for development
    app.run(host='127.0.0.1', port=5000, debug=True)
