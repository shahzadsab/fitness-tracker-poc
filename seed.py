# seed.py - Populate database with dummy fitness data

from app import app, db, User, DailyActivity
from datetime import date, timedelta
import random

# 👇 Wrap everything in the application context
with app.app_context():
    # Clear existing data
    db.session.query(DailyActivity).delete()
    db.session.query(User).delete()

    # Create a test user
    test_user = User(
        fitbit_user_id="TEST12345",
        access_token="dummy_token",
        refresh_token="dummy_refresh",
        expires_at=9999999999.0  # far future
    )
    db.session.add(test_user)
    db.session.commit()
    print(f"✅ Created test user: {test_user.id}")

    # Generate last 14 days of dummy data
    today = date.today()
    for i in range(14):
        current_date = today - timedelta(days=i)
        
        # Realistic ranges
        steps = random.randint(3000, 15000)
        calories = random.randint(1800, 3000)
        distance = round(steps / 2000, 2)  # approx 2000 steps per mile
        floors = random.randint(0, 10)
        minutes_sedentary = random.randint(500, 1200)
        minutes_lightly_active = random.randint(100, 300)
        minutes_fairly_active = random.randint(20, 80)
        minutes_very_active = random.randint(10, 60)

        activity = DailyActivity(
            user_id=test_user.id,
            date=current_date,
            steps=steps,
            calories=calories,
            distance=distance,
            floors=floors,
            minutes_sedentary=minutes_sedentary,
            minutes_lightly_active=minutes_lightly_active,
            minutes_fairly_active=minutes_fairly_active,
            minutes_very_active=minutes_very_active
        )
        db.session.add(activity)
        print(f"📅 Added data for {current_date}: {steps} steps")

    db.session.commit()
    print("🎉 Dummy data seeded successfully!")