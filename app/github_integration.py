from github import Github
from flask import Blueprint, request, jsonify
from app.models import db, CodeReview, Issue, Repository
from ml.code_reviewer import CodeReviewer
import hmac
import hashlib
from datetime import datetime

github_bp = Blueprint('github', __name__)
reviewer = CodeReviewer()

def verify_webhook_signature(payload_body, signature_header, secret):
    """Verify GitHub webhook signature"""
    if not signature_header:
        return False
    
    hash_object = hmac.new(secret.encode('utf-8'), 
                          msg=payload_body, 
                          digestmod=hashlib.sha256)
    expected_signature = "sha256=" + hash_object.hexdigest()
    
    return hmac.compare_digest(expected_signature, signature_header)

@github_bp.route('/webhook', methods=['POST'])
def github_webhook():
    """Handle GitHub webhook events"""
    try:
        signature = request.headers.get('X-Hub-Signature-256')
        event = request.headers.get('X-GitHub-Event')
        
        payload = request.get_json()
        
        # Verify signature (in production, always verify)
        # webhook_secret = current_app.config['GITHUB_WEBHOOK_SECRET']
        # if not verify_webhook_signature(request.data, signature, webhook_secret):
        #     return jsonify({'error': 'Invalid signature'}), 401
        
        if event == 'pull_request':
            action = payload.get('action')
            
            if action in ['opened', 'synchronize', 'reopened']:
                return handle_pull_request(payload)
        
        return jsonify({'message': 'Event processed'}), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

def handle_pull_request(payload):
    """Analyze pull request files"""
    try:
        pr = payload['pull_request']
        pr_number = pr['number']
        repo_full_name = payload['repository']['full_name']
        
        # Initialize GitHub client
        from config import Config
        g = Github(Config.GITHUB_TOKEN)
        repo = g.get_repo(repo_full_name)
        pull_request = repo.get_pull(pr_number)
        
        # Get changed files
        files = pull_request.get_files()
        
        results = []
        for file in files:
            # Only analyze code files
            if not is_code_file(file.filename):
                continue
            
            # Get file content
            if file.status != 'removed':
                try:
                    content = repo.get_contents(file.filename, ref=pr['head']['sha'])
                    code = content.decoded_content.decode('utf-8')
                    
                    # Analyze code
                    analysis = reviewer.analyze_code(code, detect_language(file.filename))
                    
                    # Save review
                    review = CodeReview(
                        repository=repo_full_name,
                        pull_request_id=pr_number,
                        file_path=file.filename,
                        code_snippet=code[:10000],  # Limit size
                        language=detect_language(file.filename),
                        overall_score=analysis['scores']['overall'],
                        complexity_score=analysis['scores']['complexity'],
                        maintainability_score=analysis['scores']['maintainability'],
                        security_score=analysis['scores']['security']
                    )
                    
                    db.session.add(review)
                    db.session.flush()
                    
                    # Save issues
                    for issue_data in analysis['issues']:
                        issue = Issue(
                            review_id=review.id,
                            severity=issue_data['severity'],
                            category=issue_data['category'],
                            line_number=issue_data.get('line_number'),
                            description=issue_data['description'],
                            suggestion=issue_data.get('suggestion', ''),
                            confidence=issue_data.get('confidence', 0.5)
                        )
                        db.session.add(issue)
                    
                    results.append({
                        'file': file.filename,
                        'scores': analysis['scores'],
                        'issues_count': len(analysis['issues'])
                    })
                    
                except Exception as e:
                    print(f"Error analyzing {file.filename}: {e}")
                    continue
        
        db.session.commit()
        
        # Post comment on PR with results
        post_review_comment(pull_request, results)
        
        # Update repository last_analyzed
        repo_record = Repository.query.filter_by(name=repo_full_name).first()
        if repo_record:
            repo_record.last_analyzed = datetime.utcnow()
            db.session.commit()
        
        return jsonify({
            'message': 'Pull request analyzed',
            'files_analyzed': len(results),
            'results': results
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

def post_review_comment(pull_request, results):
    """Post analysis results as PR comment"""
    try:
        comment = "## 🤖 AI Code Review Results\n\n"
        
        if not results:
            comment += "No code files to analyze.\n"
        else:
            for result in results:
                comment += f"### 📄 `{result['file']}`\n"
                comment += f"- **Overall Score**: {result['scores']['overall']}/100\n"
                comment += f"- **Security Score**: {result['scores']['security']}/100\n"
                comment += f"- **Complexity Score**: {result['scores']['complexity']}/100\n"
                comment += f"- **Maintainability**: {result['scores']['maintainability']}/100\n"
                comment += f"- **Issues Found**: {result['issues_count']}\n\n"
            
            # Add severity breakdown
            comment += "\n---\n"
            comment += "*This review was automatically generated by AI Code Review System*\n"
        
        pull_request.create_issue_comment(comment)
        
    except Exception as e:
        print(f"Error posting comment: {e}")

def is_code_file(filename):
    """Check if file is a code file"""
    code_extensions = [
        '.py', '.js', '.ts', '.jsx', '.tsx', '.java', '.cpp', '.c', '.h',
        '.cs', '.go', '.rs', '.rb', '.php', '.swift', '.kt', '.scala'
    ]
    return any(filename.endswith(ext) for ext in code_extensions)

def detect_language(filename):
    """Detect programming language from filename"""
    extension_map = {
        '.py': 'python',
        '.js': 'javascript',
        '.ts': 'typescript',
        '.jsx': 'javascript',
        '.tsx': 'typescript',
        '.java': 'java',
        '.cpp': 'cpp',
        '.c': 'c',
        '.cs': 'csharp',
        '.go': 'go',
        '.rs': 'rust',
        '.rb': 'ruby',
        '.php': 'php',
        '.swift': 'swift',
        '.kt': 'kotlin'
    }
    
    for ext, lang in extension_map.items():
        if filename.endswith(ext):
            return lang
    
    return 'unknown'

@github_bp.route('/analyze-pr', methods=['POST'])
def analyze_pr_endpoint():
    """Manually trigger PR analysis"""
    try:
        data = request.get_json()
        
        if not data or 'repository' not in data or 'pr_number' not in data:
            return jsonify({'error': 'repository and pr_number are required'}), 400
        
        repo_name = data['repository']
        pr_number = data['pr_number']
        
        from config import Config
        g = Github(Config.GITHUB_TOKEN)
        repo = g.get_repo(repo_name)
        pull_request = repo.get_pull(pr_number)
        
        # Create synthetic payload
        payload = {
            'pull_request': {
                'number': pr_number,
                'head': {
                    'sha': pull_request.head.sha
                }
            },
            'repository': {
                'full_name': repo_name
            }
        }
        
        return handle_pull_request(payload)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500