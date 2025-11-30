from flask import Blueprint, request, jsonify
from app.models import db, CodeReview, Issue, Repository
from ml.code_reviewer import CodeReviewer
from datetime import datetime

api = Blueprint('api', __name__)
reviewer = CodeReviewer()

@api.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy', 'timestamp': datetime.utcnow().isoformat()})

@api.route('/analyze', methods=['POST'])
def analyze_code():
    """Analyze code snippet"""
    try:
        data = request.get_json()
        
        if not data or 'code' not in data:
            return jsonify({'error': 'Code is required'}), 400
        
        code = data['code']
        language = data.get('language', 'python')
        repository = data.get('repository', 'manual')
        file_path = data.get('file_path', 'snippet.py')
        
        # Run analysis
        results = reviewer.analyze_code(code, language)
        
        # Save to database
        review = CodeReview(
            repository=repository,
            file_path=file_path,
            code_snippet=code,
            language=language,
            overall_score=results['scores']['overall'],
            complexity_score=results['scores']['complexity'],
            maintainability_score=results['scores']['maintainability'],
            security_score=results['scores']['security']
        )
        
        db.session.add(review)
        db.session.flush()
        
        # Save issues
        for issue_data in results['issues']:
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
        
        db.session.commit()
        
        return jsonify({
            'review_id': review.id,
            'scores': results['scores'],
            'complexity': results['complexity'],
            'issues': results['issues'],
            'total_issues': len(results['issues'])
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@api.route('/reviews', methods=['GET'])
def get_reviews():
    """Get all reviews with pagination"""
    try:
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        repository = request.args.get('repository')
        
        query = CodeReview.query
        
        if repository:
            query = query.filter_by(repository=repository)
        
        query = query.order_by(CodeReview.created_at.desc())
        pagination = query.paginate(page=page, per_page=per_page, error_out=False)
        
        reviews = []
        for review in pagination.items:
            reviews.append({
                'id': review.id,
                'repository': review.repository,
                'file_path': review.file_path,
                'language': review.language,
                'scores': {
                    'overall': review.overall_score,
                    'complexity': review.complexity_score,
                    'maintainability': review.maintainability_score,
                    'security': review.security_score
                },
                'issue_count': len(review.issues),
                'created_at': review.created_at.isoformat()
            })
        
        return jsonify({
            'reviews': reviews,
            'total': pagination.total,
            'pages': pagination.pages,
            'current_page': page
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@api.route('/reviews/<int:review_id>', methods=['GET'])
def get_review_detail(review_id):
    """Get detailed review with issues"""
    try:
        review = CodeReview.query.get_or_404(review_id)
        
        issues = []
        for issue in review.issues:
            issues.append({
                'id': issue.id,
                'severity': issue.severity,
                'category': issue.category,
                'line_number': issue.line_number,
                'description': issue.description,
                'suggestion': issue.suggestion,
                'confidence': issue.confidence
            })
        
        return jsonify({
            'id': review.id,
            'repository': review.repository,
            'pull_request_id': review.pull_request_id,
            'file_path': review.file_path,
            'code_snippet': review.code_snippet,
            'language': review.language,
            'scores': {
                'overall': review.overall_score,
                'complexity': review.complexity_score,
                'maintainability': review.maintainability_score,
                'security': review.security_score
            },
            'issues': issues,
            'created_at': review.created_at.isoformat()
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@api.route('/repositories', methods=['POST'])
def register_repository():
    """Register a new repository for monitoring"""
    try:
        data = request.get_json()
        
        if not data or 'name' not in data:
            return jsonify({'error': 'Repository name is required'}), 400
        
        existing = Repository.query.filter_by(name=data['name']).first()
        if existing:
            return jsonify({'error': 'Repository already registered'}), 409
        
        repo = Repository(
            name=data['name'],
            github_url=data.get('github_url'),
            webhook_secret=data.get('webhook_secret')
        )
        
        db.session.add(repo)
        db.session.commit()
        
        return jsonify({
            'id': repo.id,
            'name': repo.name,
            'github_url': repo.github_url,
            'is_active': repo.is_active
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@api.route('/repositories', methods=['GET'])
def get_repositories():
    """Get all registered repositories"""
    try:
        repos = Repository.query.all()
        
        result = []
        for repo in repos:
            result.append({
                'id': repo.id,
                'name': repo.name,
                'github_url': repo.github_url,
                'is_active': repo.is_active,
                'created_at': repo.created_at.isoformat(),
                'last_analyzed': repo.last_analyzed.isoformat() if repo.last_analyzed else None
            })
        
        return jsonify({'repositories': result})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@api.route('/statistics', methods=['GET'])
def get_statistics():
    """Get overall statistics"""
    try:
        total_reviews = CodeReview.query.count()
        total_issues = Issue.query.count()
        
        avg_scores = db.session.query(
            db.func.avg(CodeReview.overall_score),
            db.func.avg(CodeReview.security_score),
            db.func.avg(CodeReview.complexity_score),
            db.func.avg(CodeReview.maintainability_score)
        ).first()
        
        issues_by_severity = db.session.query(
            Issue.severity, db.func.count(Issue.id)
        ).group_by(Issue.severity).all()
        
        return jsonify({
            'total_reviews': total_reviews,
            'total_issues': total_issues,
            'average_scores': {
                'overall': round(avg_scores[0] or 0, 2),
                'security': round(avg_scores[1] or 0, 2),
                'complexity': round(avg_scores[2] or 0, 2),
                'maintainability': round(avg_scores[3] or 0, 2)
            },
            'issues_by_severity': dict(issues_by_severity)
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500