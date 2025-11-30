from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class CodeReview(db.Model):
    __tablename__ = 'code_reviews'
    
    id = db.Column(db.Integer, primary_key=True)
    repository = db.Column(db.String(255), nullable=False)
    pull_request_id = db.Column(db.Integer)
    file_path = db.Column(db.String(500), nullable=False)
    code_snippet = db.Column(db.Text, nullable=False)
    language = db.Column(db.String(50))
    
    # Analysis results
    overall_score = db.Column(db.Float)
    complexity_score = db.Column(db.Float)
    maintainability_score = db.Column(db.Float)
    security_score = db.Column(db.Float)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    issues = db.relationship('Issue', backref='review', lazy=True, cascade='all, delete-orphan')

class Issue(db.Model):
    __tablename__ = 'issues'
    
    id = db.Column(db.Integer, primary_key=True)
    review_id = db.Column(db.Integer, db.ForeignKey('code_reviews.id'), nullable=False)
    
    severity = db.Column(db.String(20))  # critical, high, medium, low
    category = db.Column(db.String(50))  # bug, security, performance, style
    line_number = db.Column(db.Integer)
    description = db.Column(db.Text)
    suggestion = db.Column(db.Text)
    confidence = db.Column(db.Float)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Repository(db.Model):
    __tablename__ = 'repositories'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), unique=True, nullable=False)
    github_url = db.Column(db.String(500))
    webhook_secret = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, default=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_analyzed = db.Column(db.DateTime)