from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from models import db, User, Flashcard, Score, TopicColor
from werkzeug.security import generate_password_hash, check_password_hash
import os
from sqlalchemy import func
import json
from functools import wraps
import google.generativeai as genai

# Gemini API
API_KEY = "AIzaSyD9ioyFtOblHy8vBmvybKNNaOS1A0zWOAQ"
genai.configure(api_key=API_KEY)
model = genai.GenerativeModel('gemini-pro',
    generation_config={
        'temperature': 0.7,
        'top_p': 0.8,
        'top_k': 40,
        'max_output_tokens': 2048,
    }
)

def generate_flashcard_prompt(topic):
    return f"""Create 20 flashcards about {topic}. 
    Return ONLY a JSON array with each flashcard having a question and answer field.
    Format:
    [
        {{"question": "Question 1", "answer": "Answer 1"}},
        {{"question": "Question 2", "answer": "Answer 2"}},
        {{"question": "Question 3", "answer": "Answer 3"}}
    ]"""

# Simplified Config class
class Config:
    SECRET_KEY = 'your-secret-key-here'  # Replace with your secret key
    SQLALCHEMY_DATABASE_URI = 'sqlite:///database.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    GEMINI_API_KEY = "AIzaSyD9ioyFtOblHy8vBmvybKNNaOS1A0zWOAQ"

app = Flask(__name__)
app.config.from_object(Config)

# Initialize database
db.init_app(app)

# Create database tables
with app.app_context():
    db.create_all()

@app.route('/')
def index():
    #if 'user_id' in session:
       # return redirect(url_for('home'))
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')

        if not email or not password:
            flash('Please fill in all fields', 'error')
            return redirect(url_for('login'))

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            session['user_name'] = user.name
            session['user_email'] = user.email
            flash('Welcome back!', 'success')
            return redirect(url_for('home'))

        flash('Invalid email or password', 'error')
        return redirect(url_for('login'))

    return render_template('login.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')

        if not name or not email or not password or not confirm_password:
            flash('Please fill in all fields', 'error')
            return redirect(url_for('signup'))

        if password != confirm_password:
            flash('Passwords do not match', 'error')
            return redirect(url_for('signup'))

        hashed_password = generate_password_hash(password, method='pbkdf2:sha256')

        new_user = User(name=name, email=email, password=hashed_password)
        db.session.add(new_user)
        db.session.commit()

        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))

    return render_template('signup.html')

@app.route('/home')
def home():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_id = session['user_id']
    user = User.query.get(user_id)
    user.name = user.name.title()
    flashcards = Flashcard.query.filter_by(user_id=user_id).order_by(Flashcard.id.desc()).limit(5).all()
    
    return render_template('home.html', user=user, flashcards=flashcards)


@app.route('/generate-flashcards', methods=['POST'])
def generate_flashcards():
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'}), 401

    data = request.get_json()
    topic = data.get('topic').title()
    
    if not topic:
        return jsonify({'error': 'Topic is required'}), 400

    try:
        # Generate prompt and get response from Gemini
        response = model.generate_content(generate_flashcard_prompt(topic))
        
        # Extract the text content
        content = response.text
        
        # Clean up the response
        content = content.replace('```json', '').replace('```', '').strip()
        
        # Parse JSON
        flashcards = json.loads(content)
        
        # Validate flashcard format
        if not isinstance(flashcards, list):
            raise ValueError("Invalid response format")
            
        # Save flashcards to database
        for card in flashcards:
            new_card = Flashcard(
                user_id=session['user_id'],
                topic=topic,
                question=card['question'],
                answer=card['answer'],
                status='Not Rated'
            )
            db.session.add(new_card)
        
        db.session.commit()
        
        return jsonify({
            'message': 'Flashcards generated successfully',
            'flashcards': flashcards
        })
        
    except Exception as e:
        print(f"Error generating flashcards: {str(e)}")  # Debug log
        db.session.rollback()
        return jsonify({
            'error': 'Failed to generate flashcards. Please try again.'
        }), 500
    
@app.route('/topichome')
def topichome():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_id = session['user_id']
    
    # Get topic stats and colors
    topic_stats = db.session.query(
        Flashcard.topic,
        func.count(Flashcard.id).label('count'),
        TopicColor.color
    ).filter_by(
        user_id=user_id
    ).outerjoin(
        TopicColor,
        db.and_(
            TopicColor.topic == Flashcard.topic,
            TopicColor.user_id == Flashcard.user_id
        )
    ).group_by(
        Flashcard.topic
    ).all()
    
    topics = [
        {
            'topic': topic, 
            'count': count,
            'color': color or '#FF6600'  # Default orange if no color set
        }
        for topic, count, color in topic_stats
    ]
    
    return render_template('topicshome.html', topics=topics)

@app.route('/update_topic_color', methods=['POST'])
def update_topic_color():
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'}), 401
        
    data = request.get_json()
    topic = data.get('topic')
    color = data.get('color')
    
    if not topic or not color:
        return jsonify({'error': 'Missing required data'}), 400
        
    topic_color = TopicColor.query.filter_by(
        user_id=session['user_id'],
        topic=topic
    ).first()
    
    if topic_color:
        topic_color.color = color
    else:
        topic_color = TopicColor(
            user_id=session['user_id'],
            topic=topic,
            color=color
        )
        db.session.add(topic_color)
    
    db.session.commit()
    return jsonify({'success': True})

@app.route('/stream/<topic>')
def stream(topic):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    flashcards = Flashcard.query.filter_by(
        user_id=session['user_id'],
        topic=topic
    ).all()
    
    if not flashcards:
        flash('No flashcards available for this topic', 'error')
        return redirect(url_for('topichome'))
    
    # Convert flashcards to JSON-serializable format
    flashcards_data = []
    for card in flashcards:
        flashcards_data.append({
            'id': card.id,
            'question': card.question,
            'answer': card.answer,
            'status': card.status
        })
    
    return render_template('stream.html', 
                         topic=topic,
                         flashcards=flashcards_data)

@app.route('/save_stream_status', methods=['POST'])
def save_stream_status():
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'}), 401
        
    data = request.get_json()
    card_id = data.get('card_id')
    status = data.get('status')
    
    if not card_id or not status:
        return jsonify({'error': 'Missing required data'}), 400
        
    flashcard = Flashcard.query.filter_by(
        id=card_id, 
        user_id=session['user_id']
    ).first_or_404()
    
    flashcard.status = status
    db.session.commit()
    
    return jsonify({'success': True})

@app.route('/save_score', methods=['POST'])
def save_score():
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'}), 401
        
    data = request.get_json()
    topic = data.get('topic')
    score = data.get('score')
    
    if not topic or score is None:
        return jsonify({'error': 'Missing required data'}), 400
        
    new_score = Score(
        user_id=session['user_id'],
        topic=topic,
        score=score
    )
    
    db.session.add(new_score)
    db.session.commit()
    
    return jsonify({'success': True})

@app.route('/flashcard/<int:card_id>')
def show_flashcard(card_id):
    flashcard = Flashcard.query.get_or_404(card_id)
    return render_template('card.html', flashcard=flashcard)


@app.route('/streamall')
def streamall():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # Get all flashcards for the user
    flashcards = Flashcard.query.filter_by(
        user_id=session['user_id']
    ).all()
    
    if not flashcards:
        flash('No flashcards available', 'error')
        return redirect(url_for('topichome'))
    
    # Convert flashcards to list and shuffle them
    import random
    flashcards = list(flashcards)
    random.shuffle(flashcards)
    
    # Convert flashcards to JSON-serializable format
    flashcards_data = []
    for card in flashcards:
        flashcards_data.append({
            'id': card.id,
            'question': card.question,
            'answer': card.answer,
            'status': card.status
        })
    
    return render_template('stream.html', 
                         flashcards=flashcards_data,
                         is_random=True) 

@app.route('/classroomindex')
def classroomindex():
    return render_template('classroomindex.html')


@app.route('/topic/<topic_name>')
def view_topic(topic_name):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    flashcards = Flashcard.query.filter_by(user_id=session['user_id'], topic=topic_name).all()

    # Calculate progress
    total_cards = len(flashcards)
    if total_cards > 0:
        excellent = sum(1 for card in flashcards if card.status == "Excellent")
        good = sum(1 for card in flashcards if card.status == "Good")
        progress_percentage = ((excellent * 2 + good) / (total_cards * 2)) * 100
    else:
        progress_percentage = 0

    return render_template('topic.html', topic=topic_name, flashcards=flashcards, progress_percentage=int(progress_percentage))

@app.route('/newcard')
def newcard():
    return render_template('new_card.html')

@app.route('/savecard', methods=['POST'])
def savecard():
    if 'user_id' not in session:
        flash("You must be logged in to create flashcards.", "error")
        return redirect(url_for('login'))

    question = request.form.get('question')
    answer = request.form.get('answer')
    topic = request.form.get('topic').title()

    if not question or not answer or not topic:
        flash("All fields are required!", "error")
        return redirect(url_for('newcard'))

    try:
        new_flashcard = Flashcard(
            user_id=session['user_id'],
            question=question.strip(),
            answer=answer.strip(),
            topic=topic.strip()
        )
        db.session.add(new_flashcard)
        db.session.commit()
        flash("Flashcard saved successfully!", "success")
        return redirect(url_for('home'))
    except Exception as e:
        db.session.rollback()
        flash(f"Error saving flashcard: {e}", "error")
        return redirect(url_for('newcard'))

@app.route('/profile')
def profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']
    user = User.query.get(user_id)
    user.name = user.name.title()
    flashcards = Flashcard.query.filter_by(user_id=user_id).all()
    total_cards = len(flashcards)

    excellent_count = sum(1 for card in flashcards if getattr(card, 'status', None) == 'Excellent')
    good_count = sum(1 for card in flashcards if getattr(card, 'status', None) == 'Good')
    not_good_count = sum(1 for card in flashcards if getattr(card, 'status', None) == 'Not Good')
    bad_count = sum(1 for card in flashcards if getattr(card, 'status', None) == 'Bad')

    if total_cards > 0:
        excellent_percentage = round((excellent_count / total_cards) * 100, 2)
        good_percentage = round((good_count / total_cards) * 100, 2)
        not_good_percentage = round((not_good_count / total_cards) * 100, 2)
        bad_percentage = round((bad_count / total_cards) * 100, 2)
    else:
        excellent_percentage = good_percentage = not_good_percentage = bad_percentage = 0

    return render_template(
        'profile.html',
        user=user,
        total_cards=total_cards,
        excellent_percentage=excellent_percentage,
        good_percentage=good_percentage,
        not_good_percentage=not_good_percentage,
        bad_percentage=bad_percentage
    )

@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out successfully", "success")
    return redirect(url_for('login'))

@app.route('/view_card/<int:card_id>')
def view_card(card_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    flashcard = Flashcard.query.filter_by(id=card_id, user_id=session['user_id']).first_or_404()
    topic_color = TopicColor.query.filter_by(
        user_id=session['user_id'],
        topic=flashcard.topic
    ).first()
    
    return render_template('card.html', 
                         flashcard=flashcard, 
                         card_color=topic_color.color if topic_color else '#FF6600')


@app.route('/update_status/<int:card_id>', methods=['POST'])
def update_status(card_id):
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'}), 401

    status = request.form.get('status')
    if status not in ['Excellent', 'Good', 'Not Good', 'Bad']:
        return jsonify({'error': 'Invalid status'}), 400

    flashcard = Flashcard.query.filter_by(id=card_id, user_id=session['user_id']).first_or_404()
    flashcard.status = status
    db.session.commit()

    return jsonify({'success': True})

@app.route('/aboutus')
def aboutus():
    return render_template('aboutus.html') 

@app.route('/delete_card/<int:card_id>', methods=['DELETE'])
def delete_card(card_id):
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'}), 401

    flashcard = Flashcard.query.filter_by(id=card_id, user_id=session['user_id']).first_or_404()
    
    try:
        db.session.delete(flashcard)
        db.session.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500
    
# Add this to models.py
class Bookmark(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    flashcard_id = db.Column(db.Integer, db.ForeignKey('flashcard.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())
    
    # Relationships
    user = db.relationship('User', backref=db.backref('bookmarks', lazy=True))
    flashcard = db.relationship('Flashcard', backref=db.backref('bookmarks', lazy=True))

# Add these routes to your main app.py
@app.route('/bookmarks')
def bookmarks():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    bookmarked_cards = db.session.query(Flashcard).join(Bookmark).filter(
        Bookmark.user_id == session['user_id']
    ).all()
    
    return render_template('bookmark.html', flashcards=bookmarked_cards)

@app.route('/add_bookmark/<int:card_id>', methods=['POST'])
def add_bookmark(card_id):
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'}), 401
    
    # Check if flashcard exists and belongs to user
    flashcard = Flashcard.query.filter_by(
        id=card_id, 
        user_id=session['user_id']
    ).first_or_404()
    
    # Check if already bookmarked
    existing_bookmark = Bookmark.query.filter_by(
        user_id=session['user_id'],
        flashcard_id=card_id
    ).first()
    
    if existing_bookmark:
        return jsonify({'error': 'Already bookmarked'}), 400
    
    try:
        bookmark = Bookmark(
            user_id=session['user_id'],
            flashcard_id=card_id
        )
        db.session.add(bookmark)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Bookmark added successfully'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/remove_bookmark/<int:card_id>', methods=['DELETE'])
def remove_bookmark(card_id):
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'}), 401
    
    bookmark = Bookmark.query.filter_by(
        user_id=session['user_id'],
        flashcard_id=card_id
    ).first_or_404()
    
    try:
        db.session.delete(bookmark)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Bookmark removed successfully'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500
if __name__ == '__main__':
    app.run(debug=True)
