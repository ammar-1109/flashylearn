from flask import Flask
from flask_sqlalchemy import SQLAlchemy
import os

app = Flask(__name__)
# Configure SQLite database
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(BASE_DIR, 'database.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# User Table
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    password = db.Column(db.String(100), nullable=False)

# Flashcard Table
class Flashcard(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    topic = db.Column(db.String(100), nullable=False)
    question = db.Column(db.Text, nullable=False)
    answer = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(50), default="Not Rated")  # Excellent, Good, Not Good, Bad
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))

# TopicColor Table
class TopicColor(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    topic = db.Column(db.String(100), nullable=False)
    color = db.Column(db.String(50), nullable=False, default='#FF6600')  # Default orange color
    __table_args__ = (db.UniqueConstraint('user_id', 'topic', name='unique_user_topic'),)

# Score Table
class Score(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    topic = db.Column(db.String(100), nullable=False)
    score = db.Column(db.Integer, default=0)
    date_practiced = db.Column(db.DateTime, default=db.func.current_timestamp())

# Create tables
if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        print("Database and tables created successfully!")