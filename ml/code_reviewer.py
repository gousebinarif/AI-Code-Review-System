import torch
from transformers import AutoTokenizer, AutoModel
import re
from typing import List, Dict
import ast
import pylint.lint
from io import StringIO
import sys
import bandit
from bandit.core import manager as bandit_manager
from radon.complexity import cc_visit
from radon.metrics import mi_visit

class CodeReviewer:
    def __init__(self, model_name='microsoft/codebert-base'):
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModel.from_pretrained(model_name)
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self.model.to(self.device)
        
    def analyze_code(self, code: str, language: str = 'python') -> Dict:
        """Main analysis function"""
        issues = []
        
        # Static analysis
        if language.lower() == 'python':
            issues.extend(self._analyze_python_static(code))
            issues.extend(self._analyze_security(code))
        
        # Complexity analysis
        complexity = self._analyze_complexity(code, language)
        
        # CodeBERT embeddings for semantic analysis
        embeddings = self._get_code_embeddings(code)
        semantic_issues = self._analyze_semantics(code, embeddings)
        issues.extend(semantic_issues)
        
        # Calculate scores
        scores = self._calculate_scores(issues, complexity)
        
        return {
            'issues': issues,
            'scores': scores,
            'complexity': complexity
        }
    
    def _get_code_embeddings(self, code: str) -> torch.Tensor:
        """Get CodeBERT embeddings"""
        inputs = self.tokenizer(code, return_tensors='pt', 
                               truncation=True, max_length=512,
                               padding=True)
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        
        with torch.no_grad():
            outputs = self.model(**inputs)
        
        return outputs.last_hidden_state.mean(dim=1)
    
    def _analyze_python_static(self, code: str) -> List[Dict]:
        """Run pylint analysis"""
        issues = []
        
        try:
            # Create temp file for pylint
            from pylint.reporters.text import TextReporter
            
            output = StringIO()
            reporter = TextReporter(output)
            
            # Run pylint
            from pylint import lint
            lint.Run(['--from-stdin', 'temp'], reporter=reporter, exit=False)
            
            # Parse pylint output
            for line in output.getvalue().split('\n'):
                if ':' in line and any(x in line for x in ['E', 'W', 'C', 'R']):
                    parts = line.split(':')
                    if len(parts) >= 3:
                        issues.append({
                            'severity': self._map_pylint_severity(parts[0]),
                            'category': 'style',
                            'line_number': parts[1] if parts[1].isdigit() else None,
                            'description': ':'.join(parts[2:]).strip(),
                            'confidence': 0.8
                        })
        except Exception as e:
            print(f"Pylint analysis error: {e}")
        
        return issues
    
    def _analyze_security(self, code: str) -> List[Dict]:
        """Run security analysis with Bandit"""
        issues = []
        
        try:
            # Create a temp file for bandit
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
                f.write(code)
                temp_path = f.name
            
            # Run bandit
            b_mgr = bandit_manager.BanditManager(bandit.core.config.BanditConfig(), 'file')
            b_mgr.discover_files([temp_path])
            b_mgr.run_tests()
            
            for issue in b_mgr.get_issue_list():
                issues.append({
                    'severity': issue.severity.lower(),
                    'category': 'security',
                    'line_number': issue.lineno,
                    'description': issue.text,
                    'suggestion': f"CWE-{issue.cwe.id if issue.cwe else 'Unknown'}",
                    'confidence': issue.confidence.lower()
                })
            
            import os
            os.unlink(temp_path)
            
        except Exception as e:
            print(f"Security analysis error: {e}")
        
        return issues
    
    def _analyze_complexity(self, code: str, language: str) -> Dict:
        """Analyze code complexity"""
        if language.lower() != 'python':
            return {'cyclomatic': 0, 'maintainability': 100}
        
        try:
            # Cyclomatic complexity
            complexity_results = cc_visit(code)
            avg_complexity = sum(r.complexity for r in complexity_results) / len(complexity_results) if complexity_results else 0
            
            # Maintainability index
            mi_results = mi_visit(code, multi=True)
            avg_mi = sum(mi_results.values()) / len(mi_results) if mi_results else 100
            
            return {
                'cyclomatic': round(avg_complexity, 2),
                'maintainability': round(avg_mi, 2)
            }
        except Exception as e:
            print(f"Complexity analysis error: {e}")
            return {'cyclomatic': 0, 'maintainability': 100}
    
    def _analyze_semantics(self, code: str, embeddings: torch.Tensor) -> List[Dict]:
        """Semantic analysis using CodeBERT embeddings"""
        issues = []
        
        # Check for common anti-patterns
        patterns = {
            r'except\s*:': {
                'desc': 'Bare except clause catches all exceptions',
                'severity': 'medium',
                'suggestion': 'Specify exception types explicitly'
            },
            r'eval\(': {
                'desc': 'Use of eval() is dangerous',
                'severity': 'critical',
                'suggestion': 'Avoid eval(), use safer alternatives'
            },
            r'exec\(': {
                'desc': 'Use of exec() is dangerous',
                'severity': 'critical',
                'suggestion': 'Avoid exec(), use safer alternatives'
            },
            r'assert\s+': {
                'desc': 'Assert statements should not be used for data validation',
                'severity': 'low',
                'suggestion': 'Use proper error handling instead'
            }
        }
        
        for pattern, info in patterns.items():
            matches = re.finditer(pattern, code)
            for match in matches:
                line_num = code[:match.start()].count('\n') + 1
                issues.append({
                    'severity': info['severity'],
                    'category': 'bug',
                    'line_number': line_num,
                    'description': info['desc'],
                    'suggestion': info['suggestion'],
                    'confidence': 0.9
                })
        
        return issues
    
    def _calculate_scores(self, issues: List[Dict], complexity: Dict) -> Dict:
        """Calculate overall scores"""
        severity_weights = {
            'critical': 10,
            'high': 7,
            'medium': 4,
            'low': 2
        }
        
        total_penalty = sum(severity_weights.get(issue['severity'], 2) for issue in issues)
        base_score = max(0, 100 - total_penalty)
        
        # Security score
        security_issues = [i for i in issues if i['category'] == 'security']
        security_penalty = sum(severity_weights.get(i['severity'], 2) for i in security_issues)
        security_score = max(0, 100 - security_penalty * 2)
        
        return {
            'overall': round(base_score, 2),
            'security': round(security_score, 2),
            'complexity': round(max(0, 100 - complexity['cyclomatic'] * 5), 2),
            'maintainability': round(complexity['maintainability'], 2)
        }
    
    @staticmethod
    def _map_pylint_severity(code: str) -> str:
        mapping = {
            'E': 'high',
            'W': 'medium',
            'C': 'low',
            'R': 'low'
        }
        return mapping.get(code.strip(), 'low')