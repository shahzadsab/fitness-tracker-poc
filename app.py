from flask import Flask, redirect, url_for, session, request, render_template, jsonify
import requests
import os
import base64
from config import Config
from models import db, User, DailyActivity
import json
from datetime import datetime, timedelta
import pytz
from urllib.parse import urlencode

import matplotlib
matplotlib.use('Agg')  # 👈 MUST be before pyplot is imported

import matplotlib.pyplot as plt
import seaborn as sns
import pandas as pd
import os
from datetime import datetime, timedelta
import pytz
from urllib.parse import urlencode

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)

# Create tables
with app.app_context():
    db.create_all()

FITBIT_AUTH_URL = "https://www.fitbit.com/oauth2/authorize"
FITBIT_TOKEN_URL = "https://api.fitbit.com/oauth2/token"
FITBIT_API_BASE = "https://api.fitbit.com/1/user/-/"

# Redirect URL
# http://localhost:5000/callback
# OAuth 2.0: Authorization URI
# https://www.fitbit.com/oauth2/authorize
# OAuth 2.0: Access/Refresh Token Request URI
# https://api.fitbit.com/oauth2/token

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login')
def login():
    params = {
        'client_id': app.config['FITBIT_CLIENT_ID'],
        'response_type': 'code',
        'redirect_uri': app.config['REDIRECT_URI'],
        'scope': 'activity profile',
        'expires_in': 604800
    }
    url = f"{FITBIT_AUTH_URL}?{urlencode(params)}"
    return redirect(url)

@app.route('/test_login')
def test_login():
    # Auto-login the seeded test user
    test_user = User.query.filter_by(fitbit_user_id="TEST12345").first()
    if test_user:
        session['user_id'] = test_user.id
        return redirect(url_for('dashboard'))
    else:
        return "Test user not found. Run the seeder first!"

@app.route('/callback')
def callback():
    code = request.args.get('code')
    if not code:
        return "Authorization failed."

    # Exchange code for tokens
    # code = "a6910126a4ff948e263b480ebcfa2d7214c90e73"
    # return f"code {code}"
    client_creds = f"{app.config['FITBIT_CLIENT_ID']}:{app.config['FITBIT_CLIENT_SECRET']}"
    encoded_creds = base64.b64encode(client_creds.encode()).decode()  # encode to bytes, then decode back to string

    response = requests.post(
        FITBIT_TOKEN_URL,
        data={  
            'client_id': app.config['FITBIT_CLIENT_ID'],
            'grant_type': 'authorization_code',
            'redirect_uri': app.config['REDIRECT_URI'],
            'code': code
        },
        headers={
        'Authorization': 'Basic ' + encoded_creds,
        'Content-Type': 'application/x-www-form-urlencoded'
    }
        # auth=(app.config['FITBIT_CLIENT_ID'], app.config['FITBIT_CLIENT_SECRET'])
    )
    # return response
    if response.status_code != 200:
        return f"Error: {response.text}"

    token_data = response.json()
    # return f"token data {token_data}"
    user_id = token_data['user_id']
    access_token = token_data['access_token']
    refresh_token = token_data['refresh_token']
    expires_at = token_data['expires_in'] + datetime.now().timestamp()

    # Save or update user
    user = User.query.filter_by(fitbit_user_id=user_id).first()
    if user:
        user.access_token = access_token
        user.refresh_token = refresh_token
        user.expires_at = expires_at
    else:
        user = User(
            fitbit_user_id=user_id,
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=expires_at
        )
        db.session.add(user)
    db.session.commit()

    session['user_id'] = user.id
    return redirect(url_for('dashboard'))

def get_authenticated_headers(user):
    if datetime.now().timestamp() > user.expires_at:
        # Refresh token
        response = requests.post(
            FITBIT_TOKEN_URL,
            data={
                'grant_type': 'refresh_token',
                'refresh_token': user.refresh_token
            },
            auth=(app.config['FITBIT_CLIENT_ID'], app.config['FITBIT_CLIENT_SECRET'])
        )
        if response.status_code == 200:
            token_data = response.json()
            user.access_token = token_data['access_token']
            user.refresh_token = token_data['refresh_token']
            user.expires_at = token_data['expires_in'] + datetime.now().timestamp()
            db.session.commit()
    
    return {'Authorization': f'Bearer {user.access_token}'}

@app.route('/fetch_data')
def fetch_data():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])
    headers = get_authenticated_headers(user)

    # Fetch recent 7 days of activity
    today = datetime.now().strftime('%Y-%m-%d')
    seven_days_ago = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')

    # Get activity log list
    activities_url = f"{FITBIT_API_BASE}activities/list.json?afterDate={seven_days_ago}&sort=asc&limit=20"
    response = requests.get(activities_url, headers=headers)
    
    if response.status_code != 200:
        return f"Error fetching activities: {response.text}"

    data = response.json()
    for log in data.get('activities', []):
        log_date = datetime.strptime(log['date'], '%Y-%m-%d').date()
        existing = DailyActivity.query.filter_by(user_id=user.id, date=log_date).first()
        if not existing:
            activity = DailyActivity(
                user_id=user.id,
                date=log_date,
                steps=log.get('steps'),
                calories=log.get('calories'),
                distance=log.get('distance'),
                floors=log.get('elevation'),
                minutes_sedentary=log.get('minutesSedentary'),
                minutes_lightly_active=log.get('minutesLightlyActive'),
                minutes_fairly_active=log.get('minutesFairlyActive'),
                minutes_very_active=log.get('minutesVeryActive')
            )
            db.session.add(activity)

    db.session.commit()
    return redirect(url_for('dashboard'))




import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
import os

@app.route('/analyze')
def analyze():
    if 'user_id' not in session:
        test_user = User.query.filter_by(fitbit_user_id="TEST12345").first()
        if test_user:
            user = test_user
        else:
            return redirect(url_for('login'))
    else:
        user = User.query.get(session['user_id'])
        if not user:
            return redirect(url_for('login'))

    activities = DailyActivity.query.filter_by(user_id=user.id).all()
    if not activities:
        return "No data available. Run the seeder first."

    df = pd.DataFrame([{
        'date': a.date,
        'steps': a.steps,
        'calories': a.calories,
        'distance': a.distance,
        'active_minutes': (a.minutes_fairly_active or 0) + (a.minutes_very_active or 0),
    } for a in activities])

    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date')

    # Generate plot
    plt.figure(figsize=(10, 6))
    sns.set_style("whitegrid")
    sns.lineplot(data=df, x='date', y='steps', marker='o', label='Steps')
    
    ax2 = plt.gca().twinx()
    sns.lineplot(data=df, x='date', y='calories', marker='s', label='Calories', color='orange', ax=ax2)
    
    plt.title("Daily Steps & Calories Over Time")
    plt.xlabel("Date")
    ax2.set_ylabel("Calories")
    plt.ylabel("Steps")
    plt.xticks(rotation=45)
    plt.legend().set_visible(False)
    plt.tight_layout()

    # Save to file
    plot_dir = "static/plots"
    os.makedirs(plot_dir, exist_ok=True)
    plot_path = os.path.join(plot_dir, "steps_calories.png")
    plt.savefig(plot_path)
    plt.close()  # 👈 Important: close figure to free memory

    return render_template('dashboard.html', plot_url='plots/steps_calories.png')

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('index'))

    user = User.query.get(session['user_id'])
    if not user:
        return redirect(url_for('login'))

    # Fetch recent activity data (last 7 days)
    recent_activities = DailyActivity.query.filter_by(user_id=user.id) \
                                          .order_by(DailyActivity.date.desc()) \
                                          .limit(7).all()

    # Optional: Convert to a format easier for templates
    activity_data = []
    for act in recent_activities:
        activity_data.append({
            'date': act.date.strftime('%Y-%m-%d'),
            'steps': act.steps or 0,
            'calories': act.calories or 0,
            'distance': round(act.distance, 2) if act.distance else 0.0,
            'active_minutes': (act.minutes_fairly_active or 0) + (act.minutes_very_active or 0),
            'sedentary_minutes': act.minutes_sedentary or 0
        })

    return render_template('dashboard.html', user=user, activities=activity_data)