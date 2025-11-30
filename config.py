import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-secret-key-change-in-production'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'postgresql://username:password@localhost/code_review_db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # GitHub API
    GITHUB_TOKEN = os.environ.get('GITHUB_TOKEN')
    
    # Model settings
    MODEL_NAME = 'microsoft/codebert-base'
    MAX_CODE_LENGTH = 512
    
    # Analysis thresholds
    COMPLEXITY_THRESHOLD = 10
    MAINTAINABILITY_THRESHOLD = 65
    
class DevelopmentConfig(Config):
    DEBUG = True

class ProductionConfig(Config):
    DEBUG = False

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}