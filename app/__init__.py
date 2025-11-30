from flask import Flask
from flask_cors import CORS
from config import config
from app.models import db

def create_app(config_name='default'):
    app = Flask(__name__)
    app.config.from_object(config[config_name])
    
    # Initialize extensions
    db.init_app(app)
    CORS(app)
    
    # Register blueprints
    from app.routes import api
    from app.github_integration import github_bp
    
    app.register_blueprint(api, url_prefix='/api')
    app.register_blueprint(github_bp, url_prefix='/api/github')
    
    # Create tables
    with app.app_context():
        db.create_all()
    
    return app