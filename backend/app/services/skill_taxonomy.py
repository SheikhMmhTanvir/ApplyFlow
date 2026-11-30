"""Curated skill vocabulary and deterministic skill extraction.

Extraction is dictionary-based (no AI) so it is reproducible and never invents
skills: a skill is reported only if one of its aliases literally appears in the text.
Ambiguous short words (e.g. "Go", "R", "C") are deliberately excluded to avoid
false positives; use "golang" etc. or add them manually to the profile.
"""

from __future__ import annotations

import re
from functools import lru_cache

# canonical display name -> (category, aliases)
SKILL_TAXONOMY: dict[str, tuple[str, tuple[str, ...]]] = {
    "Python": ("language", ("python", "python3")),
    "JavaScript": ("language", ("javascript", "ecmascript")),
    "TypeScript": ("language", ("typescript",)),
    "Java": ("language", ("java",)),
    "C++": ("language", ("c++", "cpp")),
    "C#": ("language", ("c#", "csharp")),
    "Golang": ("language", ("golang",)),
    "Rust": ("language", ("rust",)),
    "PHP": ("language", ("php",)),
    "Ruby": ("language", ("ruby",)),
    "Kotlin": ("language", ("kotlin",)),
    "Scala": ("language", ("scala",)),
    "SQL": ("database", ("sql",)),
    "Bash": ("tool", ("bash", "shell scripting")),
    "FastAPI": ("framework", ("fastapi", "fast api")),
    "Django": ("framework", ("django",)),
    "Django REST Framework": ("framework", ("django rest framework", "drf")),
    "Flask": ("framework", ("flask",)),
    "Pydantic": ("library", ("pydantic",)),
    "SQLAlchemy": ("library", ("sqlalchemy",)),
    "Alembic": ("library", ("alembic",)),
    "Celery": ("library", ("celery",)),
    "asyncio": ("library", ("asyncio", "async python")),
    "Node.js": ("framework", ("node.js", "nodejs", "node js")),
    "Express": ("framework", ("express.js", "expressjs")),
    "React": ("framework", ("react", "react.js", "reactjs")),
    "Next.js": ("framework", ("next.js", "nextjs")),
    "Vue.js": ("framework", ("vue", "vue.js", "vuejs")),
    "Angular": ("framework", ("angular",)),
    "Spring Boot": ("framework", ("spring boot", "springboot")),
    ".NET": ("framework", (".net", "dotnet", "asp.net")),
    "HTML": ("frontend", ("html", "html5")),
    "CSS": ("frontend", ("css", "css3")),
    "Tailwind CSS": ("frontend", ("tailwind", "tailwindcss")),
    "PostgreSQL": ("database", ("postgresql", "postgres", "psql")),
    "MySQL": ("database", ("mysql", "mariadb")),
    "SQLite": ("database", ("sqlite",)),
    "MongoDB": ("database", ("mongodb", "mongo")),
    "Redis": ("database", ("redis",)),
    "Elasticsearch": ("database", ("elasticsearch", "opensearch")),
    "DynamoDB": ("database", ("dynamodb",)),
    "Kafka": ("infrastructure", ("kafka",)),
    "RabbitMQ": ("infrastructure", ("rabbitmq",)),
    "Docker": ("devops", ("docker", "dockerfile", "containerization")),
    "Kubernetes": ("devops", ("kubernetes", "k8s")),
    "Terraform": ("devops", ("terraform",)),
    "CI/CD": ("devops", ("ci/cd", "continuous integration", "github actions", "gitlab ci", "jenkins")),
    "Linux": ("devops", ("linux", "unix")),
    "Nginx": ("devops", ("nginx",)),
    "AWS": ("cloud", ("aws", "amazon web services", "ec2", "s3", "lambda")),
    "GCP": ("cloud", ("gcp", "google cloud")),
    "Azure": ("cloud", ("azure",)),
    "Git": ("tool", ("git", "version control")),
    "REST APIs": ("concept", ("rest api", "rest apis", "restful", "rest-based")),
    "GraphQL": ("concept", ("graphql",)),
    "gRPC": ("concept", ("grpc",)),
    "Microservices": ("concept", ("microservices", "microservice")),
    "System Design": ("concept", ("system design", "distributed systems")),
    "OOP": ("concept", ("oop", "object-oriented", "object oriented")),
    "Data Structures & Algorithms": ("concept", ("data structures", "algorithms", "dsa")),
    "Unit Testing": ("testing", ("unit testing", "unit tests", "tdd", "test-driven")),
    "pytest": ("testing", ("pytest",)),
    "Web Scraping": ("concept", ("web scraping", "beautifulsoup", "scrapy")),
    "Machine Learning": ("ml", ("machine learning", "ml models")),
    "Deep Learning": ("ml", ("deep learning", "neural networks", "neural network")),
    "NLP": ("ml", ("nlp", "natural language processing")),
    "Computer Vision": ("ml", ("computer vision", "opencv")),
    "LLMs": ("ml", ("llm", "llms", "large language models", "generative ai", "genai")),
    "PyTorch": ("ml", ("pytorch", "torch")),
    "TensorFlow": ("ml", ("tensorflow", "keras")),
    "scikit-learn": ("ml", ("scikit-learn", "sklearn", "scikit learn")),
    "Pandas": ("data", ("pandas",)),
    "NumPy": ("data", ("numpy",)),
    "Data Analysis": ("data", ("data analysis", "data analytics")),
    "Jupyter": ("data", ("jupyter",)),
    "Agile": ("process", ("agile", "scrum", "kanban")),
    "English Communication": ("soft", ("english communication", "fluent english", "written and verbal english")),
}

_SPECIAL_CHARS = re.compile(r"[+#./]")


def normalize_skill_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


@lru_cache
def _alias_index() -> dict[str, str]:
    index: dict[str, str] = {}
    for canonical, (_, aliases) in SKILL_TAXONOMY.items():
        index[normalize_skill_name(canonical)] = canonical
        for alias in aliases:
            index[normalize_skill_name(alias)] = canonical
    return index


@lru_cache
def _patterns() -> list[tuple[re.Pattern[str], str]]:
    pats: list[tuple[re.Pattern[str], str]] = []
    for alias, canonical in sorted(_alias_index().items(), key=lambda kv: -len(kv[0])):
        escaped = re.escape(alias).replace(r"\ ", r"[\s\-]+")
        # Custom boundaries so "c++", ".net", "node.js" work and "java" doesn't match "javascript".
        pats.append((re.compile(rf"(?<![a-z0-9]){escaped}(?![a-z0-9+#])", re.IGNORECASE), canonical))
    return pats


def canonicalize(name: str) -> str:
    """Map a user-provided skill to its canonical name; unknown skills keep the user's spelling."""
    cleaned = re.sub(r"\s+", " ", name.strip())
    return _alias_index().get(normalize_skill_name(cleaned), cleaned)


def skill_category(name: str) -> str:
    entry = SKILL_TAXONOMY.get(canonicalize(name))
    return entry[0] if entry else "other"


def extract_skills(text: str) -> list[str]:
    """Return canonical skills literally mentioned in *text*, in order of first appearance."""
    if not text:
        return []
    found: dict[str, int] = {}
    for pattern, canonical in _patterns():
        m = pattern.search(text)
        if m and (canonical not in found or m.start() < found[canonical]):
            found[canonical] = m.start()
    return [name for name, _ in sorted(found.items(), key=lambda kv: kv[1])]


def is_known_skill(name: str) -> bool:
    return canonicalize(name) in SKILL_TAXONOMY
