from dataclasses import dataclass
from functools import lru_cache
import re


@dataclass(frozen=True, slots=True)
class SkillDefinition:
    canonical_name: str
    category: str
    aliases: tuple[str, ...] = ()
    slug: str | None = None
    include_canonical_alias: bool = True

    @property
    def all_aliases(self) -> tuple[str, ...]:
        canonical = (self.canonical_name,) if self.include_canonical_alias else ()
        return tuple(dict.fromkeys((*canonical, *self.aliases)))

    @property
    def canonical_slug(self) -> str:
        if self.slug:
            return self.slug
        value = self.canonical_name.casefold()
        special = {
            "c++": "cpp",
            "c#": "c-sharp",
            ".net": "dotnet",
            "ci/cd": "ci-cd",
            "node.js": "node-js",
        }
        if value in special:
            return special[value]
        return re.sub(r"[^a-z0-9]+", "-", value).strip("-")


SKILL_TAXONOMY: tuple[SkillDefinition, ...] = (
    SkillDefinition("Python", "Programming Languages", ("Python 3",)),
    SkillDefinition("JavaScript", "Programming Languages", ("JS", "Javascript")),
    SkillDefinition("TypeScript", "Programming Languages", ("TS",)),
    SkillDefinition("Java", "Programming Languages"),
    SkillDefinition("C++", "Programming Languages", ("CPP", "C plus plus"), "cpp"),
    SkillDefinition("C#", "Programming Languages", ("C sharp",), "c-sharp"),
    SkillDefinition(
        "Go",
        "Programming Languages",
        ("Golang", "Go language", "Go programming"),
        include_canonical_alias=False,
    ),
    SkillDefinition("Ruby", "Programming Languages"),
    SkillDefinition("Rust", "Programming Languages"),
    SkillDefinition("PHP", "Programming Languages"),
    SkillDefinition("Kotlin", "Programming Languages"),
    SkillDefinition("Swift", "Programming Languages"),
    SkillDefinition("Scala", "Programming Languages"),
    SkillDefinition("Bash", "Programming Languages", ("Shell scripting",)),
    SkillDefinition("Machine Learning", "AI and Machine Learning", ("ML", "machine-learning")),
    SkillDefinition("Natural Language Processing", "AI and Machine Learning", ("NLP",)),
    SkillDefinition("Deep Learning", "AI and Machine Learning"),
    SkillDefinition("Artificial Intelligence", "AI and Machine Learning", ("AI",)),
    SkillDefinition("Scikit-learn", "AI and Machine Learning", ("sklearn", "scikit learn", "scikit learn")),
    SkillDefinition("PyTorch", "AI and Machine Learning", ("torch",)),
    SkillDefinition("TensorFlow", "AI and Machine Learning"),
    SkillDefinition("Computer Vision", "AI and Machine Learning"),
    SkillDefinition("Generative AI", "Generative AI", ("GenAI", "gen ai")),
    SkillDefinition("Large Language Models", "Generative AI", ("LLM", "LLMs", "large language model", "large language models")),
    SkillDefinition("Prompt Engineering", "Generative AI"),
    SkillDefinition("Retrieval-Augmented Generation", "Generative AI", ("RAG", "retrieval augmented generation")),
    SkillDefinition("LangChain", "Generative AI"),
    SkillDefinition("FAISS", "Generative AI"),
    SkillDefinition("FastAPI", "Backend Development"),
    SkillDefinition("Django", "Backend Development"),
    SkillDefinition("Flask", "Backend Development"),
    SkillDefinition("Node.js", "Backend Development", ("NodeJS", "Node JS"), "node-js"),
    SkillDefinition("Express.js", "Backend Development", ("Express",), "express-js"),
    SkillDefinition("REST API", "Backend Development", ("RESTful API", "REST APIs")),
    SkillDefinition("GraphQL", "Backend Development"),
    SkillDefinition("Spring Boot", "Backend Development"),
    SkillDefinition(".NET", "Backend Development", ("dotnet", ".NET Core"), "dotnet"),
    SkillDefinition("React", "Frontend Development", ("React.js", "ReactJS")),
    SkillDefinition("Vue.js", "Frontend Development", ("Vue", "VueJS"), "vue-js"),
    SkillDefinition("Angular", "Frontend Development", ("Angular.js",)),
    SkillDefinition("HTML", "Frontend Development", ("HTML5",)),
    SkillDefinition("CSS", "Frontend Development", ("CSS3",)),
    SkillDefinition("Tailwind CSS", "Frontend Development", ("Tailwind",)),
    SkillDefinition("PostgreSQL", "Databases", ("Postgre", "Postgres", "Postgre SQL"), "postgresql"),
    SkillDefinition("MySQL", "Databases"),
    SkillDefinition("MongoDB", "Databases", ("Mongo DB",)),
    SkillDefinition("Redis", "Databases"),
    SkillDefinition("SQLite", "Databases", ("SQLite3",)),
    SkillDefinition("SQL", "Databases"),
    SkillDefinition("Elasticsearch", "Databases", ("Elastic Search",)),
    SkillDefinition("Amazon Web Services", "Cloud and DevOps", ("AWS",)),
    SkillDefinition("Microsoft Azure", "Cloud and DevOps", ("Azure",)),
    SkillDefinition("Google Cloud Platform", "Cloud and DevOps", ("GCP", "Google Cloud")),
    SkillDefinition("Docker", "Cloud and DevOps"),
    SkillDefinition("Kubernetes", "Cloud and DevOps", ("K8s",)),
    SkillDefinition("Terraform", "Cloud and DevOps"),
    SkillDefinition("CI/CD", "Cloud and DevOps", ("continuous integration", "continuous delivery"), "ci-cd"),
    SkillDefinition("Git", "Cloud and DevOps"),
    SkillDefinition("GitHub Actions", "Cloud and DevOps"),
    SkillDefinition("Linux", "Cloud and DevOps"),
    SkillDefinition("Pandas", "Data Analytics"),
    SkillDefinition("NumPy", "Data Analytics", ("Num Py",)),
    SkillDefinition("Tableau", "Data Analytics"),
    SkillDefinition("Power BI", "Data Analytics", ("PowerBI",)),
    SkillDefinition("Microsoft Excel", "Data Analytics", ("Excel",)),
    SkillDefinition("Data Analysis", "Data Analytics", ("Data Analytics",)),
    SkillDefinition("Data Visualization", "Data Analytics", ("Data Visualisation",)),
    SkillDefinition("Apache Spark", "Data Analytics", ("Spark",)),
    SkillDefinition("Cybersecurity", "Cybersecurity", ("Cyber Security", "Information Security")),
    SkillDefinition("Penetration Testing", "Cybersecurity", ("Pen Testing", "Pentesting")),
    SkillDefinition("Application Security", "Cybersecurity", ("AppSec",)),
    SkillDefinition("Network Security", "Cybersecurity"),
    SkillDefinition("Security Operations", "Cybersecurity", ("Security Operations Center",)),
    SkillDefinition("Identity and Access Management", "Cybersecurity", ("IAM",)),
    SkillDefinition("SIEM", "Cybersecurity"),
    SkillDefinition("MLOps", "AI and Machine Learning", ("ML Ops",)),
    SkillDefinition("LLM Fine-tuning", "Generative AI", ("LLM Fine Tuning", "Fine-tuning LLMs")),
    SkillDefinition("Communication", "Soft Skills", ("Communication Skills", "Communicates clearly", "Communicate clearly")),
    SkillDefinition("Leadership", "Soft Skills", ("Leadership skills",)),
    SkillDefinition("Collaboration", "Soft Skills", ("Collaborate", "Collaborates", "Collaborative", "Teamwork", "Team player")),
    SkillDefinition("Problem Solving", "Soft Skills", ("Problem-solving", "Problem solving skills")),
    SkillDefinition("Critical Thinking", "Soft Skills"),
    SkillDefinition("Mentoring", "Soft Skills", ("Mentor", "Mentors", "Mentorship")),
)

CATEGORY_NAMES = (
    "Programming Languages",
    "AI and Machine Learning",
    "Generative AI",
    "Backend Development",
    "Frontend Development",
    "Databases",
    "Cloud and DevOps",
    "Data Analytics",
    "Cybersecurity",
    "Soft Skills",
)


@lru_cache(maxsize=1)
def taxonomy_aliases() -> dict[str, SkillDefinition]:
    aliases: dict[str, SkillDefinition] = {}
    for definition in SKILL_TAXONOMY:
        for alias in definition.all_aliases:
            normalized = alias.casefold()
            existing = aliases.get(normalized)
            if existing is not None and existing.canonical_name != definition.canonical_name:
                raise ValueError(f"Skill alias {alias!r} maps to multiple canonical skills")
            aliases[normalized] = definition
    return aliases


def resolve_skill(name: str) -> SkillDefinition | None:
    key = name.strip().casefold()
    # Some ambiguous names (e.g. Go) are intentionally not phrase aliases.
    return taxonomy_aliases().get(key) or next(
        (item for item in SKILL_TAXONOMY if item.canonical_name.casefold() == key), None
    )
