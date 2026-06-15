# AegisML - Credit Card Fraud Detection System Deployment Guide

This document outlines step-by-step instructions to deploy your Flask + XGBoost application to the web. The codebase has been pre-configured with a **Dockerfile**, **Procfile**, and **wsgi.py** wrapper.

---

## Option 1: Deploy for Free on Render (Recommended - Easiest & Most Robust)

[Render](https://render.com) is a modern cloud hosting platform. It provides free hosting for web apps and natively supports Docker containers.

### Steps:
1. **Push your code to GitHub:**
   - Create a new repository on [GitHub](https://github.com).
   - In your project folder, initialize git and push the files:
     ```bash
     git init
     git add .
     git commit -m "Initialize CC Fraud Detection System"
     git branch -M main
     git remote add origin <your-github-repo-url>
     git push -u origin main
     ```
2. **Deploy on Render:**
   - Log in or sign up at [dashboard.render.com](https://dashboard.render.com).
   - Click **New +** and select **Web Service**.
   - Connect your GitHub account and select your repository.
   - Configure the following settings:
     * **Name:** `credit-card-fraud-detection` (or any name you choose)
     * **Runtime:** Select **Docker** (Render will automatically detect the `Dockerfile` and run the model training sequence during the build).
     * **Instance Type:** Select **Free**.
   - Click **Deploy Web Service**.
3. **Accessing the app:**
   - Render will build the image, run the training scripts to initialize models, and deploy the container.
   - Once complete, you will receive a public URL (e.g. `https://credit-card-fraud-detection.onrender.com`).

---

## Option 2: Deploy for Free on PythonAnywhere (Free Python Hosting)

[PythonAnywhere](https://www.pythonanywhere.com) is a platform dedicated to hosting Python web applications. It has a free tier and does not require Docker.

### Steps:
1. **Create an account:**
   - Sign up for a free "Beginner" account at [pythonanywhere.com](https://www.pythonanywhere.com).
2. **Upload your code:**
   - Go to the **Consoles** tab and open a **Bash** terminal.
   - Clone your GitHub repository into your PythonAnywhere environment:
     ```bash
     git clone <your-github-repo-url>
     cd credit-card-fraud-detection
     ```
3. **Configure virtual environment & packages:**
   - Inside the PythonAnywhere console, build a virtual environment and install dependencies:
     ```bash
     mkvirtualenv --python=/usr/bin/python3.10 CC_env
     pip install -r requirements.txt
     ```
   - Run the initial training script to generate the models and metrics database:
     ```bash
     python train_model.py
     ```
4. **Set up Web App in Dashboard:**
   - Go to the **Web** tab in PythonAnywhere and click **Add a new web app**.
   - Select **Manual Configuration** (do not select Flask, as we've custom-configured the structure), then select your Python version.
   - Under **Virtualenv**, enter the path to your environment: `/home/<your-username>/.virtualenvs/CC_env`.
   - Under **Code**, set the Source Directory path: `/home/<your-username>/credit-card-fraud-detection`.
5. **Configure the WSGI Configuration file:**
   - Under the **Web** tab, click the link to **WSGI configuration file**.
   - Replace the entire content of that file with the following lines:
     ```python
     import sys
     import os

     # Add project directory to python path
     project_home = '/home/<your-username>/credit-card-fraud-detection'
     if project_home not in sys.path:
         sys.path.insert(0, project_home)

     # Load app
     from app import app as application
     ```
6. **Reload the web app:**
   - Go back to the **Web** tab and click **Reload <your-username>.pythonanywhere.com**.
   - Your app is now live at `http://<your-username>.pythonanywhere.com`.
